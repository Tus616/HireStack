import unittest
import asyncio
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.main as main_module
from backend.dependencies import get_candidate_owner_id
from backend.main import app
from backend.models import CandidateProject, CandidateProjectAnalysis, ProjectLearningPath


OWNER = "firebase-owner"
PROJECT_ID = "project-1"


def project(status="ANALYZED"):
    return CandidateProject(
        id=PROJECT_ID,
        owner_session_id="",
        owner_uid=OWNER,
        name="Safe Test Project",
        source_type="zip",
        storage_key="safe-key",
        status=status,
        file_count=1,
        total_size_bytes=100,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def analysis(status="COMPLETED"):
    return CandidateProjectAnalysis(
        id="analysis-1",
        project_id=PROJECT_ID,
        owner_session_id="",
        owner_uid=OWNER,
        status=status,
        project_name="Safe Test Project",
        project_summary="Stored analysis summary.",
    )


def learning_path():
    return ProjectLearningPath(
        id="learning-1",
        project_id=PROJECT_ID,
        analysis_id="analysis-1",
        owner_session_id="",
        owner_uid=OWNER,
        title="Guided Learning",
        description="A generated path.",
        total_lessons=0,
    )


class FakeProjectStorage:
    def ensure_ready(self):
        return None


class FakeLearningService:
    def __init__(self):
        self.generate_count = 0

    def compatible(self, path, current_analysis):
        return True

    async def generate_learning_path(self, current_project, current_analysis, use_ai=True):
        self.generate_count += 1
        return learning_path()

    def initialize_progress(self, path):
        raise AssertionError("Existing compatible learning path should be reused.")


class FakeRunningProjectStorage:
    def ensure_ready(self):
        return None

    def get_project_root(self, storage_key):
        return "safe-root"


class FakeSuccessfulAnalyzer:
    def compute_current_fingerprint(self, root):
        return "fingerprint"

    async def analyze(self, current_project, project_root, use_ai=True):
        completed = analysis(status="COMPLETED_WITHOUT_AI")
        completed.id = None
        completed.owner_uid = ""
        completed.owner_session_id = ""
        return completed


class CandidateLifecycleContractTests(unittest.TestCase):
    def setUp(self):
        self.original_db_service = main_module.db_service
        self.original_project_storage = main_module.project_storage
        self.original_project_learning = main_module.project_learning
        app.dependency_overrides[get_candidate_owner_id] = lambda: OWNER

    def tearDown(self):
        main_module.db_service = self.original_db_service
        main_module.project_storage = self.original_project_storage
        main_module.project_learning = self.original_project_learning
        app.dependency_overrides.clear()

    def test_get_analysis_before_generation_returns_stable_code(self):
        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project()

            async def get_latest_project_analysis(self, owner_id, project_id):
                return None

            async def get_latest_learning_path(self, owner_id, project_id):
                return None

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeProjectStorage()

        response = TestClient(app).get(f"/api/v1/candidate/projects/{PROJECT_ID}/analysis")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "ANALYSIS_NOT_GENERATED")

    def test_learning_before_analysis_returns_stable_analysis_required_code(self):
        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project(status="READY_FOR_ANALYSIS")

            async def get_latest_project_analysis(self, owner_id, project_id):
                return None

            async def get_latest_learning_path(self, owner_id, project_id):
                return None

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeProjectStorage()

        response = TestClient(app).post(f"/api/v1/candidate/projects/{PROJECT_ID}/learning")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "ANALYSIS_REQUIRED")

    def test_duplicate_learning_generation_reuses_existing_path(self):
        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project()

            async def get_latest_project_analysis(self, owner_id, project_id):
                return analysis()

            async def get_latest_learning_path(self, owner_id, project_id):
                return learning_path()

        fake_learning = FakeLearningService()
        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeProjectStorage()
        main_module.project_learning = fake_learning

        response = TestClient(app).post(f"/api/v1/candidate/projects/{PROJECT_ID}/learning")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], "learning-1")
        self.assertEqual(fake_learning.generate_count, 0)

    def test_existing_learning_path_is_returned_even_when_analysis_is_missing(self):
        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project()

            async def get_latest_learning_path(self, owner_id, project_id):
                return learning_path()

            async def get_latest_project_analysis(self, owner_id, project_id):
                raise AssertionError("Existing learning path should be returned before analysis lookup.")

        fake_learning = FakeLearningService()
        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeProjectStorage()
        main_module.project_learning = fake_learning

        response = TestClient(app).post(f"/api/v1/candidate/projects/{PROJECT_ID}/learning")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], "learning-1")
        self.assertEqual(fake_learning.generate_count, 0)

    def test_repeated_analysis_start_returns_active_analysis(self):
        class FakeProjectStorageWithRoot:
            def ensure_ready(self):
                return None

            def get_project_root(self, storage_key):
                return "safe-root"

        class FakeAnalyzer:
            def compute_current_fingerprint(self, root):
                return "fingerprint"

            async def analyze(self, current_project, project_root, use_ai=True):
                return analysis(status="COMPLETED_WITHOUT_AI")

        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project(status="ANALYZING")

            async def get_latest_project_analysis(self, owner_id, project_id):
                return analysis(status="ANALYZING")

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeProjectStorageWithRoot()

        with patch.object(main_module, "project_analyzer", FakeAnalyzer()):
            response = TestClient(app).post(f"/api/v1/candidate/projects/{PROJECT_ID}/analyze")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["analysis_id"], "analysis-1")

    def test_analysis_start_creates_immediately_pollable_running_state(self):
        saved = {}

        class FakeProjectStorageWithRoot:
            def ensure_ready(self):
                return None

            def get_project_root(self, storage_key):
                return "safe-root"

        class FakeAnalyzer:
            def compute_current_fingerprint(self, root):
                return "fingerprint"

            async def analyze(self, current_project, project_root, use_ai=True):
                return analysis(status="COMPLETED_WITHOUT_AI")

        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project(status="READY_FOR_ANALYSIS")

            async def get_latest_project_analysis(self, owner_id, project_id):
                return None

            async def create_project_analysis(self, current_analysis):
                saved["analysis_status"] = current_analysis.status
                return "analysis-2"

            async def update_candidate_project(self, owner_id, current_project):
                saved["project_status"] = current_project.status
                return True

            async def get_project_analysis(self, owner_id, project_id, analysis_id):
                return None

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeProjectStorageWithRoot()

        with patch.object(main_module, "project_analyzer", FakeAnalyzer()):
            response = TestClient(app).post(f"/api/v1/candidate/projects/{PROJECT_ID}/analyze")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "ANALYZING")
        self.assertEqual(saved["analysis_status"], "ANALYZING")
        self.assertEqual(saved["project_status"], "ANALYZING")

    def test_background_analysis_success_completes_project_and_preserves_owner_uid(self):
        saved = {}

        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project(status="ANALYZING")

            async def get_project_analysis(self, owner_id, project_id, analysis_id):
                return analysis(status="ANALYZING")

            async def update_project_analysis(self, current_analysis):
                saved["analysis"] = current_analysis
                return True

            async def update_candidate_project(self, owner_id, current_project):
                saved["project"] = current_project
                return True

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeRunningProjectStorage()
        with patch.object(main_module, "project_analyzer", FakeSuccessfulAnalyzer()):
            asyncio.run(main_module._run_project_analysis_background("analysis-1", PROJECT_ID, OWNER))

        self.assertEqual(saved["analysis"].status, "COMPLETED_WITHOUT_AI")
        self.assertEqual(saved["analysis"].owner_uid, OWNER)
        self.assertEqual(saved["analysis"].owner_session_id, "")
        self.assertIsNotNone(saved["analysis"].completed_at)
        self.assertEqual(saved["project"].status, "ANALYZED")
        self.assertIsNone(saved["project"].error_message)

    def test_background_analysis_unexpected_exception_marks_failed(self):
        saved = {}

        class FailingAnalyzer:
            async def analyze(self, current_project, project_root, use_ai=True):
                raise RuntimeError("raw internal failure")

        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project(status="ANALYZING")

            async def get_project_analysis(self, owner_id, project_id, analysis_id):
                return analysis(status="ANALYZING")

            async def update_project_analysis(self, current_analysis):
                saved["analysis"] = current_analysis
                return True

            async def update_candidate_project(self, owner_id, current_project):
                saved["project"] = current_project
                return True

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeRunningProjectStorage()
        with patch.object(main_module, "project_analyzer", FailingAnalyzer()):
            asyncio.run(main_module._run_project_analysis_background("analysis-1", PROJECT_ID, OWNER))

        self.assertEqual(saved["analysis"].status, "FAILED")
        self.assertEqual(saved["project"].status, "ANALYSIS_FAILED")
        self.assertNotIn("raw internal failure", saved["analysis"].error_message)

    def test_background_analysis_timeout_marks_failed(self):
        saved = {}

        class SlowAnalyzer:
            async def analyze(self, current_project, project_root, use_ai=True):
                await asyncio.sleep(2)
                return analysis(status="COMPLETED_WITHOUT_AI")

        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project(status="ANALYZING")

            async def get_project_analysis(self, owner_id, project_id, analysis_id):
                return analysis(status="ANALYZING")

            async def update_project_analysis(self, current_analysis):
                saved["analysis"] = current_analysis
                return True

            async def update_candidate_project(self, owner_id, current_project):
                saved["project"] = current_project
                return True

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeRunningProjectStorage()
        with patch.object(main_module.settings, "PROJECT_ANALYSIS_JOB_TIMEOUT_SECONDS", 1):
            with patch.object(main_module, "project_analyzer", SlowAnalyzer()):
                asyncio.run(main_module._run_project_analysis_background("analysis-1", PROJECT_ID, OWNER))

        self.assertEqual(saved["analysis"].status, "FAILED")
        self.assertEqual(saved["project"].status, "ANALYSIS_FAILED")
        self.assertIn("timed out", saved["analysis"].error_message.lower())

    def test_stale_analyzing_record_is_marked_failed_and_retryable(self):
        stale = analysis(status="ANALYZING")
        stale.updated_at = datetime.now(timezone.utc) - timedelta(seconds=600)
        saved = {}

        class FakeAnalyzer:
            def compute_current_fingerprint(self, root):
                return "fingerprint"

            async def analyze(self, current_project, project_root, use_ai=True):
                return analysis(status="COMPLETED_WITHOUT_AI")

        class FakeDatabase:
            db = object()

            async def get_candidate_project(self, owner_id, project_id):
                return project(status=saved.get("project_status", "ANALYZING"))

            async def get_latest_project_analysis(self, owner_id, project_id):
                return saved.get("latest", stale)

            async def get_project_analysis(self, owner_id, project_id, analysis_id):
                return stale

            async def update_project_analysis(self, current_analysis):
                if current_analysis.status == "FAILED":
                    saved["failed_stale_status"] = current_analysis.status
                else:
                    saved["latest"] = current_analysis
                return True

            async def update_candidate_project(self, owner_id, current_project):
                saved["project_status"] = current_project.status
                return True

            async def create_project_analysis(self, current_analysis):
                saved["new_analysis"] = current_analysis
                return "analysis-retry"

        main_module.db_service = FakeDatabase()
        main_module.project_storage = FakeRunningProjectStorage()

        with patch.object(main_module, "project_analyzer", FakeAnalyzer()):
            response = TestClient(app).post(f"/api/v1/candidate/projects/{PROJECT_ID}/analyze")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "ANALYZING")
        self.assertEqual(saved["failed_stale_status"], "FAILED")
        self.assertEqual(saved["new_analysis"].status, "ANALYZING")


if __name__ == "__main__":
    unittest.main()
