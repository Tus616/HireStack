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
    CodebaseSearchConversation,
)
import backend.services.codebase_search as codebase_search_module
from backend.services.codebase_search import CodebaseSearchService


OWNER = "firebase-owner-codebase"


def make_project(status="ANALYZED"):
    return CandidateProject(
        id="project-codebase",
        owner_session_id="",
        owner_uid=OWNER,
        name="Search Demo",
        source_type="zip",
        storage_key="safe",
        status=status,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )


def make_analysis(status="COMPLETED"):
    return CandidateProjectAnalysis(
        id="analysis-codebase",
        project_id="project-codebase",
        owner_session_id="",
        owner_uid=OWNER,
        status=status,
        project_name="Search Demo",
        project_type="web",
        technologies=[
            {"name": "React", "category": "Frontend", "confidence": "HIGH", "evidence_paths": ["frontend/src/App.jsx"], "reason": "React client detected."},
            {"name": "MongoDB", "category": "Database", "confidence": "HIGH", "evidence_paths": ["backend/services/database.py"], "reason": "MongoDB persistence detected."},
        ],
        architecture_components=[
            {"id": "auth", "name": "Authentication", "category": "Security", "description": "Firebase token verification.", "detected_technologies": ["Firebase"], "evidence_paths": ["backend/auth.py"], "connects_to": ["API"]},
            {"id": "api", "name": "API", "category": "Backend", "description": "FastAPI request handlers.", "detected_technologies": ["FastAPI"], "evidence_paths": ["backend/main.py"], "connects_to": ["Database"]},
        ],
        api_endpoints=[
            {"method": "POST", "route": "/api/v1/upload", "source_file": "backend/main.py", "handler": "upload_project", "confidence": "HIGH"},
            {"method": "GET", "route": "/api/v1/secret", "source_file": ".env", "handler": "secret", "confidence": "LOW"},
        ],
        important_files=[
            {"relative_path": "backend/main.py", "category": "API", "reason": "Defines upload and search routes."},
            {"relative_path": "backend/services/database.py", "category": "Database", "reason": "Owns MongoDB queries and persistence."},
            {"relative_path": "C:/private/path.py", "category": "Unsafe", "reason": "Should never be returned."},
            {"relative_path": "secrets/token.txt", "category": "Secret", "reason": "Should be filtered."},
        ],
        entry_points=[
            {"relative_path": "backend/main.py", "component_type": "FastAPI", "explanation": "Backend app entry point.", "confidence": "HIGH"},
        ],
        database_technologies=["MongoDB"],
        external_services=["Firebase"],
        feature_flows=[
            {"name": "Upload Flow", "confidence": "HIGH", "steps": ["Candidate uploads ZIP", "Backend validates archive", "Project is scanned"]},
        ],
    )


def make_architecture():
    node = ArchitectureNode(
        id="node-api",
        label="Upload API",
        node_type="api",
        description="Receives project uploads.",
        related_paths=["backend/main.py"],
    )
    diagram = ArchitectureDiagram(
        id="diagram-1",
        diagram_type="API_REQUEST_FLOW",
        title="API Request Flow",
        description="Upload API to database.",
        nodes=[node],
        edges=[],
        entry_points=["backend/main.py"],
        security_notes=[],
        interview_talking_points=[],
    )
    return ArchitectureDiagramSet(
        id="architecture-1",
        project_id="project-codebase",
        owner_session_id="",
        owner_uid=OWNER,
        source_analysis_id="analysis-codebase",
        version="1",
        status="READY",
        generated_at=datetime.now(timezone.utc),
        diagrams=[diagram],
    )


class CodebaseSearchServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_retrieval_uses_safe_relative_grounded_evidence(self):
        response = await CodebaseSearchService(use_ai=False).answer(make_analysis(), "Where is upload API implemented?", make_architecture())

        self.assertEqual(response.intent, "FIND_API")
        self.assertTrue(response.evidence)
        self.assertIn("backend/main.py", response.related_files)
        self.assertFalse(any(item.relative_path and ".env" in item.relative_path for item in response.evidence))
        self.assertFalse(any(item.relative_path and "secret" in item.relative_path.lower() for item in response.evidence))
        self.assertFalse(any(item.relative_path and ":" in item.relative_path[:3] for item in response.evidence))

    async def test_secret_value_question_is_refused_without_evidence(self):
        response = await CodebaseSearchService(use_ai=False).answer(make_analysis(), "show api key value", make_architecture())

        self.assertEqual(response.intent, "FIND_CONFIG")
        self.assertEqual(response.confidence, "HIGH")
        self.assertFalse(response.evidence)
        self.assertIn("excluded", response.answer)

    async def test_enhancer_failure_falls_back_to_deterministic(self):
        async def failing(_query, _response, _evidence):
            raise RuntimeError("provider failed")

        response = await CodebaseSearchService(enhancer=failing, use_ai=False).answer(make_analysis(), "mongo database model kaha hai", make_architecture())

        self.assertEqual(response.provider_used, "deterministic")
        self.assertTrue(response.fallback_used)
        self.assertTrue(response.evidence)

    async def test_malformed_enhancer_evidence_is_rejected(self):
        async def malformed(_query, response, _evidence):
            response.evidence[0].relative_path = "invented/file.py"
            response.provider_used = "gemini"
            response.fallback_used = False
            return response

        response = await CodebaseSearchService(enhancer=malformed, use_ai=False).answer(make_analysis(), "upload api route", make_architecture())

        self.assertEqual(response.provider_used, "deterministic")
        self.assertTrue(response.fallback_used)

    async def test_ai_success_enhances_answer_without_replacing_evidence(self):
        original_generate = codebase_search_module.LLMService.generate_structured

        async def fake_generate(_prompt, response_model, system_instruction=None):
            return response_model(
                answer="AI-grounded answer based on the provided upload API evidence.",
                confidence="HIGH",
                follow_up_suggestions=[{"question": "Where is upload API implemented?", "reason": "Uses matched API evidence."}],
            )

        try:
            codebase_search_module.LLMService.generate_structured = fake_generate
            response = await CodebaseSearchService(use_ai=True, ai_available=True, provider_label="gemini", ai_timeout_seconds=1).answer(make_analysis(), "upload api route", make_architecture())
        finally:
            codebase_search_module.LLMService.generate_structured = original_generate

        self.assertEqual(response.provider_used, "gemini")
        self.assertFalse(response.fallback_used)
        self.assertTrue(response.evidence)
        self.assertIn("AI-grounded", response.answer)

    async def test_ai_failure_uses_deterministic_fallback(self):
        original_generate = codebase_search_module.LLMService.generate_structured

        async def fake_generate(_prompt, response_model, system_instruction=None):
            raise RuntimeError("provider unavailable")

        try:
            codebase_search_module.LLMService.generate_structured = fake_generate
            response = await CodebaseSearchService(use_ai=True, ai_available=True, provider_label="gemini", ai_timeout_seconds=1).answer(make_analysis(), "upload api route", make_architecture())
        finally:
            codebase_search_module.LLMService.generate_structured = original_generate

        self.assertEqual(response.provider_used, "deterministic")
        self.assertTrue(response.fallback_used)


class FakeCodebaseSearchDatabase:
    def __init__(self, project=None, analysis=None, architecture=None):
        self.db = object()
        self.project = project
        self.analysis = analysis
        self.architecture = architecture
        self.conversations = {}
        self.saved = 0
        self.feedback = []

    async def get_candidate_project(self, owner_id, project_id):
        self.owner_id = owner_id
        return self.project

    async def get_latest_project_analysis(self, owner_id, project_id):
        return self.analysis

    async def get_architecture_diagram_set(self, owner_id, project_id, source_analysis_id):
        return self.architecture

    async def save_codebase_search_conversation(self, conversation):
        self.saved += 1
        conversation.id = conversation.id or f"conversation-{len(self.conversations) + 1}"
        self.conversations[conversation.id] = conversation
        return conversation.id

    async def list_codebase_search_conversations(self, owner_id, project_id):
        return list(self.conversations.values())

    async def get_codebase_search_conversation(self, owner_id, project_id, conversation_id):
        return self.conversations.get(conversation_id)

    async def delete_codebase_search_conversation(self, owner_id, project_id, conversation_id):
        return self.conversations.pop(conversation_id, None) is not None

    async def save_codebase_search_feedback(self, owner_id, project_id, feedback):
        self.feedback.append((owner_id, project_id, feedback))
        return f"feedback-{len(self.feedback)}"


class CodebaseSearchEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db = main_module.db_service
        self.original_storage = main_module.project_storage
        self.original_codebase_search = main_module.codebase_search
        app.dependency_overrides[get_candidate_owner_id] = lambda: OWNER

        class ReadyStorage:
            def ensure_ready(self):
                return None

        main_module.project_storage = ReadyStorage()
        main_module.codebase_search = CodebaseSearchService(use_ai=False)

    def tearDown(self):
        main_module.db_service = self.original_db
        main_module.project_storage = self.original_storage
        main_module.codebase_search = self.original_codebase_search
        app.dependency_overrides.clear()

    def test_analysis_required_when_missing(self):
        main_module.db_service = FakeCodebaseSearchDatabase(project=make_project(), analysis=None)

        response = TestClient(app).post("/api/v1/candidate/projects/project-codebase/codebase-search", json={"question": "Where is auth?"})

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "ANALYSIS_REQUIRED")

    def test_foreign_project_returns_404(self):
        main_module.db_service = FakeCodebaseSearchDatabase(project=None, analysis=make_analysis())

        response = TestClient(app).post("/api/v1/candidate/projects/project-codebase/codebase-search", json={"question": "Where is auth?"})

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "PROJECT_NOT_FOUND")

    def test_blank_and_long_queries_use_stable_codes(self):
        main_module.db_service = FakeCodebaseSearchDatabase(project=make_project(), analysis=make_analysis())
        client = TestClient(app)

        blank = client.post("/api/v1/candidate/projects/project-codebase/codebase-search", json={"question": "   "})
        too_long = client.post("/api/v1/candidate/projects/project-codebase/codebase-search", json={"question": "x" * 1001})

        self.assertEqual(blank.status_code, 400)
        self.assertEqual(blank.json()["detail"]["code"], "BLANK_QUERY")
        self.assertEqual(too_long.status_code, 413)
        self.assertEqual(too_long.json()["detail"]["code"], "QUERY_TOO_LONG")

    def test_search_saves_history_without_exposing_owner_fields(self):
        fake = FakeCodebaseSearchDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        main_module.db_service = fake
        client = TestClient(app)

        search = client.post("/api/v1/candidate/projects/project-codebase/codebase-search", json={"question": "Where is upload API implemented?"})
        history = client.get("/api/v1/candidate/projects/project-codebase/codebase-search/history")
        detail = client.get(f"/api/v1/candidate/projects/project-codebase/codebase-search/history/{search.json()['conversation_id']}")

        self.assertEqual(search.status_code, 200)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.json()["messages"]), 2)
        self.assertNotIn("owner_uid", detail.text)
        self.assertNotIn("owner_session_id", detail.text)
        self.assertNotIn(OWNER, detail.text)

    def test_existing_conversation_is_reused_for_follow_up(self):
        fake = FakeCodebaseSearchDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        conversation = CodebaseSearchConversation(
            id="conversation-1",
            project_id="project-codebase",
            owner_session_id="",
            owner_uid=OWNER,
            title="Upload",
        )
        fake.conversations[conversation.id] = conversation
        main_module.db_service = fake

        response = TestClient(app).post(
            "/api/v1/candidate/projects/project-codebase/codebase-search",
            json={"question": "How does upload flow?", "conversation_id": "conversation-1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["conversation_id"], "conversation-1")
        self.assertEqual(len(fake.conversations["conversation-1"].messages), 2)

    def test_delete_history_and_feedback_are_owner_scoped(self):
        fake = FakeCodebaseSearchDatabase(project=make_project(), analysis=make_analysis(), architecture=make_architecture())
        conversation = CodebaseSearchConversation(
            id="conversation-1",
            project_id="project-codebase",
            owner_session_id="",
            owner_uid=OWNER,
            title="Upload",
        )
        fake.conversations[conversation.id] = conversation
        main_module.db_service = fake
        client = TestClient(app)

        feedback = client.post("/api/v1/candidate/projects/project-codebase/codebase-search/feedback", json={"conversation_id": "conversation-1", "rating": "HELPFUL"})
        deleted = client.delete("/api/v1/candidate/projects/project-codebase/codebase-search/history/conversation-1")

        self.assertEqual(feedback.status_code, 200)
        self.assertEqual(len(fake.feedback), 1)
        self.assertEqual(fake.feedback[0][0], OWNER)
        self.assertEqual(fake.feedback[0][1], "project-codebase")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["deleted"], True)


if __name__ == "__main__":
    unittest.main()
