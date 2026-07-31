import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient

import backend.main as main_module
from backend.dependencies import get_candidate_owner_id
from backend.main import app
from backend.models import (
    ArchitectureDiagram,
    ArchitectureDiagramSet,
    ArchitectureNode,
    CandidateProject,
    CandidateProjectAnalysis,
    CandidateProjectMetric,
    ResumeProjectOptimizationRequest,
)
from backend.services.resume_project_optimizer import ResumeProjectOptimizerService


OWNER = "firebase-resume-owner"


def make_project():
    return CandidateProject(
        id="project-r",
        owner_session_id="",
        owner_uid=OWNER,
        name="Resume Demo",
        source_type="zip",
        storage_key="safe",
        status="ANALYZED",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )


def make_analysis():
    return CandidateProjectAnalysis(
        id="analysis-r",
        project_id="project-r",
        owner_session_id="",
        owner_uid=OWNER,
        status="COMPLETED",
        project_name="Resume Demo",
        project_type="recruitment platform",
        project_summary="A recruitment platform with project upload, analysis, learning, and interview preparation.",
        technologies=[
            {"name": "React", "category": "Frontend", "confidence": "HIGH", "evidence_paths": ["frontend/src/App.jsx"], "reason": "React app detected."},
            {"name": "FastAPI", "category": "Backend", "confidence": "HIGH", "evidence_paths": ["backend/main.py"], "reason": "FastAPI backend detected."},
            {"name": "MongoDB", "category": "Database", "confidence": "HIGH", "evidence_paths": ["backend/services/database.py"], "reason": "MongoDB persistence detected."},
        ],
        architecture_components=[
            {"id": "api", "name": "Project API", "category": "Backend", "description": "Handles uploads and project analysis.", "detected_technologies": ["FastAPI"], "evidence_paths": ["backend/main.py"], "connects_to": ["Database"]},
        ],
        api_endpoints=[
            {"method": "POST", "route": "/api/v1/candidate/projects/upload", "source_file": "backend/main.py", "handler": "upload_project", "confidence": "HIGH"},
            {"method": "GET", "route": "/secret", "source_file": ".env", "handler": "secret", "confidence": "LOW"},
        ],
        important_files=[
            {"relative_path": "backend/main.py", "category": "Backend", "reason": "Defines backend routes."},
            {"relative_path": "secrets/token.txt", "category": "Secret", "reason": "Excluded."},
            {"relative_path": "C:/absolute/path.py", "category": "Unsafe", "reason": "Excluded."},
        ],
        entry_points=[{"relative_path": "backend/main.py", "component_type": "FastAPI", "explanation": "Backend entry point.", "confidence": "HIGH"}],
        database_technologies=["MongoDB"],
        external_services=["Firebase"],
        feature_flows=[{"name": "Upload Flow", "confidence": "HIGH", "steps": ["Upload", "Validate", "Analyze"]}],
    )


def make_architecture():
    return ArchitectureDiagramSet(
        id="architecture-r",
        project_id="project-r",
        owner_session_id="",
        owner_uid=OWNER,
        source_analysis_id="analysis-r",
        version="1",
        status="READY",
        generated_at=datetime.now(timezone.utc),
        diagrams=[
            ArchitectureDiagram(
                id="diagram-r",
                diagram_type="OVERALL_SYSTEM",
                title="Overall System",
                description="Project upload flow.",
                nodes=[ArchitectureNode(id="node-r", label="Upload API", node_type="api", description="Receives project uploads.", related_paths=["backend/main.py"])],
                edges=[],
                entry_points=["backend/main.py"],
                security_notes=[],
                interview_talking_points=[],
            )
        ],
    )


class ResumeProjectOptimizerServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_deterministic_generation_is_grounded_and_secret_safe(self):
        version = await ResumeProjectOptimizerService(use_ai=False).generate(
            make_project(),
            make_analysis(),
            make_architecture(),
            [],
            ResumeProjectOptimizationRequest(bullet_preset="THREE_BALANCED"),
        )

        self.assertEqual(len(version.draft.bullets), 3)
        self.assertIn("FastAPI", version.draft.tech_stack_line)
        all_paths = [item.relative_path for bullet in version.draft.bullets for item in bullet.evidence if item.relative_path]
        self.assertIn("backend/main.py", all_paths)
        self.assertFalse(any(".env" in path or "secret" in path.lower() or ":" in path[:3] for path in all_paths))
        self.assertNotIn("40%", version.model_dump_json())

    async def test_candidate_confirmed_metric_is_labelled(self):
        metric = CandidateProjectMetric(name="modules", value="6", unit="modules", explanation="Counted modules.", evidence_note="Candidate counted manually.", candidate_confirmed=True)
        version = await ResumeProjectOptimizerService(use_ai=False).generate(
            make_project(),
            make_analysis(),
            None,
            [metric],
            ResumeProjectOptimizationRequest(metric_ids=[metric.id]),
        )

        self.assertIn("candidate-provided metric", version.draft.bullets[0].text)
        self.assertEqual(version.metrics[0].id, metric.id)

    async def test_unsupported_metric_and_deployment_claims_are_softened(self):
        service = ResumeProjectOptimizerService(use_ai=False)
        version = await service.generate(make_project(), make_analysis(), None, [], ResumeProjectOptimizationRequest())
        version.draft.bullets[0].text = "Improved performance by 40% and served 10000 users in production."
        cleaned = service.validate_claims(version.draft, make_analysis(), [], [])

        text = cleaned.bullets[0].text.lower()
        self.assertNotIn("40%", text)
        self.assertNotIn("10000 users", text)
        self.assertTrue(cleaned.warnings)

    async def test_quality_score_bounds(self):
        service = ResumeProjectOptimizerService(use_ai=False)
        version = await service.generate(make_project(), make_analysis(), None, [], ResumeProjectOptimizationRequest())

        self.assertGreaterEqual(version.draft.quality.score, 0)
        self.assertLessEqual(version.draft.quality.score, 100)


class FakeResumeDatabase:
    def __init__(self, project=None, analysis=None, architecture=None):
        self.db = object()
        self.project = project
        self.analysis = analysis
        self.architecture = architecture
        self.versions = {}
        self.metrics = []
        self.saved_versions = 0

    async def get_candidate_project(self, owner_id, project_id):
        return self.project

    async def get_latest_project_analysis(self, owner_id, project_id):
        return self.analysis

    async def get_architecture_diagram_set(self, owner_id, project_id, source_analysis_id):
        return self.architecture

    async def list_project_metrics(self, owner_id, project_id):
        return self.metrics

    async def find_resume_optimization_by_config(self, owner_id, project_id, analysis_id, config_hash):
        return next((item for item in self.versions.values() if item.config_hash == config_hash), None)

    async def save_resume_optimization(self, version):
        self.saved_versions += 1
        version.id = version.id or f"resume-version-{len(self.versions) + 1}"
        self.versions[version.id] = version
        return version.id

    async def prune_resume_optimizations(self, owner_id, project_id, keep=10):
        return 0

    async def list_resume_optimizations(self, owner_id, project_id):
        return list(self.versions.values())

    async def get_resume_optimization(self, owner_id, project_id, version_id):
        return self.versions.get(version_id)

    async def delete_resume_optimization(self, owner_id, project_id, version_id):
        return self.versions.pop(version_id, None) is not None

    async def add_project_metric(self, owner_id, project_id, metric):
        self.metrics.append(metric)
        return metric.id

    async def delete_project_metric(self, owner_id, project_id, metric_id):
        before = len(self.metrics)
        self.metrics = [metric for metric in self.metrics if metric.id != metric_id]
        return len(self.metrics) != before


class ResumeProjectOptimizerEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db = main_module.db_service
        self.original_storage = main_module.project_storage
        self.original_service = main_module.resume_project_optimizer
        app.dependency_overrides[get_candidate_owner_id] = lambda: OWNER

        class ReadyStorage:
            def ensure_ready(self):
                return None

        main_module.project_storage = ReadyStorage()
        main_module.resume_project_optimizer = ResumeProjectOptimizerService(use_ai=False)

    def tearDown(self):
        main_module.db_service = self.original_db
        main_module.project_storage = self.original_storage
        main_module.resume_project_optimizer = self.original_service
        app.dependency_overrides.clear()

    def test_analysis_required_and_foreign_project_denied(self):
        client = TestClient(app)
        main_module.db_service = FakeResumeDatabase(project=make_project(), analysis=None)
        missing = client.post("/api/v1/candidate/projects/project-r/resume-optimizer/generate", json={})
        main_module.db_service = FakeResumeDatabase(project=None, analysis=make_analysis())
        foreign = client.post("/api/v1/candidate/projects/project-r/resume-optimizer/generate", json={})

        self.assertEqual(missing.status_code, 409)
        self.assertEqual(missing.json()["detail"]["code"], "ANALYSIS_REQUIRED")
        self.assertEqual(foreign.status_code, 404)

    def test_generation_idempotency_and_public_response_safety(self):
        fake = FakeResumeDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        main_module.db_service = fake
        client = TestClient(app)

        first = client.post("/api/v1/candidate/projects/project-r/resume-optimizer/generate", json={"bullet_preset": "THREE_BALANCED"})
        second = client.post("/api/v1/candidate/projects/project-r/resume-optimizer/generate", json={"bullet_preset": "THREE_BALANCED"})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(fake.saved_versions, 1)
        self.assertNotIn("owner_uid", first.text)
        self.assertNotIn("owner_session_id", first.text)
        self.assertNotIn(OWNER, first.text)

    def test_metric_update_export_and_delete_flow(self):
        fake = FakeResumeDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        main_module.db_service = fake
        client = TestClient(app)

        metric = client.post("/api/v1/candidate/projects/project-r/resume-optimizer/metrics", json={"name": "modules", "value": "6", "unit": "modules", "candidate_confirmed": True})
        generated = client.post("/api/v1/candidate/projects/project-r/resume-optimizer/generate", json={"metric_ids": [metric.json()["id"]]}).json()
        listed = client.get("/api/v1/candidate/projects/project-r/resume-optimizer")
        exported = client.post("/api/v1/candidate/projects/project-r/resume-optimizer/export", json={"version_id": generated["id"], "export_format": "MARKDOWN"})
        updated = client.put(f"/api/v1/candidate/projects/project-r/resume-optimizer/{generated['id']}", json={"title": "Edited", "draft": generated["draft"]})
        deleted = client.delete(f"/api/v1/candidate/projects/project-r/resume-optimizer/{generated['id']}")

        self.assertEqual(metric.status_code, 200)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(exported.status_code, 200)
        self.assertIn("Resume Bullets", exported.json()["content"])
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(deleted.status_code, 200)

    def test_metric_requires_confirmation(self):
        main_module.db_service = FakeResumeDatabase(project=make_project(), analysis=make_analysis())

        response = TestClient(app).post("/api/v1/candidate/projects/project-r/resume-optimizer/metrics", json={"name": "users", "value": "1000", "candidate_confirmed": False})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "METRIC_CONFIRMATION_REQUIRED")


if __name__ == "__main__":
    unittest.main()
