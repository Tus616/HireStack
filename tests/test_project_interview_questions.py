import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient

import backend.main as main_module
import backend.services.project_interview_questions as questions_module
from backend.dependencies import get_candidate_owner_id
from backend.main import app
from backend.models import ArchitectureDiagram, ArchitectureDiagramSet, ArchitectureNode, CandidateProject, CandidateProjectAnalysis, ProjectQuestionGenerationRequest
from backend.services.project_interview_questions import ProjectInterviewQuestionService


OWNER = "firebase-question-owner"


def make_project():
    return CandidateProject(
        id="project-q",
        owner_session_id="",
        owner_uid=OWNER,
        name="Question Demo",
        source_type="zip",
        storage_key="safe",
        status="ANALYZED",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )


def make_analysis(status="COMPLETED"):
    return CandidateProjectAnalysis(
        id="analysis-q",
        project_id="project-q",
        owner_session_id="",
        owner_uid=OWNER,
        status=status,
        project_name="Question Demo",
        project_type="web app",
        project_summary="A recruitment portal with uploads, authentication, MongoDB persistence, and project analysis.",
        technologies=[
            {"name": "React", "category": "Frontend", "confidence": "HIGH", "evidence_paths": ["frontend/src/App.jsx"], "reason": "React routing detected."},
            {"name": "FastAPI", "category": "Backend", "confidence": "HIGH", "evidence_paths": ["backend/main.py"], "reason": "FastAPI endpoints detected."},
            {"name": "MongoDB", "category": "Database", "confidence": "HIGH", "evidence_paths": ["backend/services/database.py"], "reason": "MongoDB persistence detected."},
        ],
        architecture_components=[
            {"id": "auth", "name": "Firebase Auth", "category": "Security", "description": "Verifies authenticated candidate requests.", "detected_technologies": ["Firebase"], "evidence_paths": ["backend/services/firebase_auth.py"], "connects_to": ["API"]},
            {"id": "api", "name": "Project API", "category": "Backend", "description": "Handles uploads and analysis.", "detected_technologies": ["FastAPI"], "evidence_paths": ["backend/main.py"], "connects_to": ["Database"]},
        ],
        api_endpoints=[
            {"method": "POST", "route": "/api/v1/candidate/projects/upload", "source_file": "backend/main.py", "handler": "upload_project", "confidence": "HIGH"},
            {"method": "GET", "route": "/api/v1/secret", "source_file": ".env", "handler": "secret", "confidence": "LOW"},
        ],
        important_files=[
            {"relative_path": "backend/main.py", "category": "Backend", "reason": "Defines project endpoints."},
            {"relative_path": "frontend/src/App.jsx", "category": "Frontend", "reason": "Defines frontend routes."},
            {"relative_path": "secrets/token.txt", "category": "Secret", "reason": "Excluded."},
            {"relative_path": "C:/absolute/path.py", "category": "Unsafe", "reason": "Excluded."},
        ],
        entry_points=[
            {"relative_path": "backend/main.py", "component_type": "FastAPI", "explanation": "Backend entry point.", "confidence": "HIGH"},
        ],
        database_technologies=["MongoDB"],
        external_services=["Firebase"],
        feature_flows=[
            {"name": "Upload Flow", "confidence": "HIGH", "steps": ["Upload ZIP", "Validate archive", "Scan project", "Persist metadata"]},
        ],
    )


def make_architecture():
    diagram = ArchitectureDiagram(
        id="diagram-q",
        diagram_type="OVERALL_SYSTEM",
        title="System Context",
        description="Candidate portal to backend API.",
        nodes=[
            ArchitectureNode(
                id="node-upload",
                label="Upload API",
                node_type="api",
                description="Receives project ZIP uploads.",
                related_paths=["backend/main.py"],
            )
        ],
        edges=[],
        entry_points=["backend/main.py"],
        security_notes=[],
        interview_talking_points=[],
    )
    return ArchitectureDiagramSet(
        id="architecture-q",
        project_id="project-q",
        owner_session_id="",
        owner_uid=OWNER,
        source_analysis_id="analysis-q",
        version="1",
        status="READY",
        generated_at=datetime.now(timezone.utc),
        diagrams=[diagram],
    )


class ProjectInterviewQuestionServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_deterministic_generation_is_grounded_and_filters_secrets(self):
        service = ProjectInterviewQuestionService(use_ai=False)
        question_set = await service.generate(
            make_project(),
            make_analysis(),
            make_architecture(),
            ProjectQuestionGenerationRequest(preset="QUICK_PROJECT_REVISION", question_count=5),
        )

        self.assertEqual(len(question_set.questions), 5)
        self.assertTrue(all(question.evidence for question in question_set.questions))
        all_paths = [item.relative_path for question in question_set.questions for item in question.evidence if item.relative_path]
        self.assertIn("backend/main.py", all_paths)
        self.assertFalse(any(".env" in path or "secret" in path.lower() for path in all_paths))
        self.assertFalse(any(":" in path[:3] for path in all_paths))

    async def test_category_and_difficulty_filtering(self):
        service = ProjectInterviewQuestionService(use_ai=False)
        question_set = await service.generate(
            make_project(),
            make_analysis(),
            None,
            ProjectQuestionGenerationRequest(categories=["DATABASE"], difficulty="HARD", question_count=5, interview_style="DATABASE_SPECIFIC"),
        )

        self.assertTrue(question_set.questions)
        self.assertTrue(all(question.category == "DATABASE" for question in question_set.questions))
        self.assertTrue(all(question.difficulty == "HARD" for question in question_set.questions))

    async def test_ai_success_and_failure_fallback_are_safe(self):
        original_generate = questions_module.LLMService.generate_structured

        async def fake_generate(_prompt, response_model, system_instruction=None):
            return response_model(questions=[{"id": "missing", "question_text": "Invented question"}])

        try:
            questions_module.LLMService.generate_structured = fake_generate
            service = ProjectInterviewQuestionService(use_ai=True, ai_available=True, provider_label="gemini", ai_timeout_seconds=1)
            question_set = await service.generate(make_project(), make_analysis(), make_architecture(), ProjectQuestionGenerationRequest(question_count=5))
        finally:
            questions_module.LLMService.generate_structured = original_generate

        self.assertEqual(question_set.provider_used, "deterministic")
        self.assertTrue(question_set.fallback_used)

    async def test_evaluation_returns_score_bounds_and_model_answer_after_submit(self):
        service = ProjectInterviewQuestionService(use_ai=False)
        question_set = await service.generate(make_project(), make_analysis(), make_architecture(), ProjectQuestionGenerationRequest(question_count=5))
        question = question_set.questions[0]

        evaluation = service.evaluate(question_set, question.id, f"This answer mentions {question.expected_concepts[0]} and backend/main.py with project evidence.")

        self.assertGreaterEqual(evaluation.score, 0)
        self.assertLessEqual(evaluation.score, 100)
        self.assertTrue(evaluation.model_answer)
        self.assertTrue(question.answered)


class FakeQuestionDatabase:
    def __init__(self, project=None, analysis=None, architecture=None):
        self.db = object()
        self.project = project
        self.analysis = analysis
        self.architecture = architecture
        self.question_sets = {}
        self.attempts = []
        self.saved_sets = 0

    async def get_candidate_project(self, owner_id, project_id):
        self.owner_id = owner_id
        return self.project

    async def get_latest_project_analysis(self, owner_id, project_id):
        return self.analysis

    async def get_architecture_diagram_set(self, owner_id, project_id, source_analysis_id):
        return self.architecture

    async def find_question_set_by_config(self, owner_id, project_id, analysis_id, config_hash):
        return next((item for item in self.question_sets.values() if item.config_hash == config_hash), None)

    async def save_question_set(self, question_set):
        self.saved_sets += 1
        question_set.id = question_set.id or f"question-set-{len(self.question_sets) + 1}"
        self.question_sets[question_set.id] = question_set
        return question_set.id

    async def prune_question_sets(self, owner_id, project_id, keep=10):
        return 0

    async def list_question_sets(self, owner_id, project_id):
        return list(self.question_sets.values())

    async def get_question_set(self, owner_id, project_id, question_set_id):
        return self.question_sets.get(question_set_id)

    async def delete_question_set(self, owner_id, project_id, question_set_id):
        return self.question_sets.pop(question_set_id, None) is not None

    async def save_question_attempt(self, attempt):
        attempt.id = f"attempt-{len(self.attempts) + 1}"
        self.attempts.append(attempt)
        return attempt.id


class ProjectInterviewQuestionEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db = main_module.db_service
        self.original_storage = main_module.project_storage
        self.original_service = main_module.project_interview_questions
        app.dependency_overrides[get_candidate_owner_id] = lambda: OWNER

        class ReadyStorage:
            def ensure_ready(self):
                return None

        main_module.project_storage = ReadyStorage()
        main_module.project_interview_questions = ProjectInterviewQuestionService(use_ai=False)

    def tearDown(self):
        main_module.db_service = self.original_db
        main_module.project_storage = self.original_storage
        main_module.project_interview_questions = self.original_service
        app.dependency_overrides.clear()

    def test_analysis_required_and_foreign_project_denied(self):
        client = TestClient(app)
        main_module.db_service = FakeQuestionDatabase(project=make_project(), analysis=None)
        missing = client.post("/api/v1/candidate/projects/project-q/interview-questions", json={"question_count": 5})
        main_module.db_service = FakeQuestionDatabase(project=None, analysis=make_analysis())
        foreign = client.post("/api/v1/candidate/projects/project-q/interview-questions", json={"question_count": 5})

        self.assertEqual(missing.status_code, 409)
        self.assertEqual(missing.json()["detail"]["code"], "ANALYSIS_REQUIRED")
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(foreign.json()["detail"]["code"], "PROJECT_NOT_FOUND")

    def test_generation_idempotency_and_hidden_fields_excluded(self):
        fake = FakeQuestionDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        main_module.db_service = fake
        client = TestClient(app)

        first = client.post("/api/v1/candidate/projects/project-q/interview-questions", json={"preset": "QUICK_PROJECT_REVISION", "question_count": 5})
        second = client.post("/api/v1/candidate/projects/project-q/interview-questions", json={"preset": "QUICK_PROJECT_REVISION", "question_count": 5})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(fake.saved_sets, 1)
        self.assertNotIn("expected_concepts", first.text)
        self.assertNotIn("model_answer", first.text)
        self.assertNotIn(OWNER, first.text)

    def test_answer_submission_reveals_model_answer_and_bounds_score(self):
        fake = FakeQuestionDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        main_module.db_service = fake
        client = TestClient(app)
        generated = client.post("/api/v1/candidate/projects/project-q/interview-questions", json={"question_count": 5}).json()
        question_id = generated["questions"][0]["id"]

        response = client.post(
            f"/api/v1/candidate/projects/project-q/interview-questions/{generated['id']}/answer",
            json={"question_id": question_id, "answer": "I would explain backend/main.py and the upload route with project evidence."},
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(data["evaluation"]["score"], 0)
        self.assertLessEqual(data["evaluation"]["score"], 100)
        self.assertIn("model_answer", data["evaluation"])
        self.assertNotIn("owner_uid", response.text)
        self.assertEqual(len(fake.attempts), 1)

    def test_list_detail_bookmark_and_delete(self):
        fake = FakeQuestionDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        main_module.db_service = fake
        client = TestClient(app)
        generated = client.post("/api/v1/candidate/projects/project-q/interview-questions", json={"question_count": 5}).json()
        question_id = generated["questions"][0]["id"]

        listed = client.get("/api/v1/candidate/projects/project-q/interview-questions")
        detail = client.get(f"/api/v1/candidate/projects/project-q/interview-questions/{generated['id']}")
        bookmark = client.post(f"/api/v1/candidate/projects/project-q/interview-questions/{generated['id']}/bookmark", json={"question_id": question_id, "bookmarked": True})
        deleted = client.delete(f"/api/v1/candidate/projects/project-q/interview-questions/{generated['id']}")

        self.assertEqual(listed.status_code, 200)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(bookmark.status_code, 200)
        self.assertTrue(bookmark.json()["questions"][0]["bookmarked"])
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["deleted"], True)


if __name__ == "__main__":
    unittest.main()
