import unittest

from fastapi.testclient import TestClient

import backend.main as main_module
from backend.dependencies import get_candidate_owner_id
from backend.main import app
from backend.models import ArchitectureDiagramSet, CandidateProject, CandidateProjectAnalysis
from backend.services.architecture_diagram import ArchitectureDiagramService, DIAGRAM_TYPES


OWNER = "firebase-owner-1"


def make_project():
    return CandidateProject(
        id="project-1",
        owner_session_id="",
        owner_uid=OWNER,
        name="Demo",
        source_type="zip",
        storage_key="safe",
        status="ANALYZED",
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )


def make_analysis():
    return CandidateProjectAnalysis(
        id="analysis-1",
        project_id="project-1",
        owner_session_id="",
        owner_uid=OWNER,
        status="COMPLETED",
        project_name="Demo",
        project_type="web",
        technologies=[
            {"name": "React", "category": "Frontend", "confidence": "HIGH", "evidence_paths": ["frontend/src/App.jsx"], "reason": "React files detected."},
            {"name": "FastAPI", "category": "Backend", "confidence": "HIGH", "evidence_paths": ["backend/main.py"], "reason": "FastAPI app detected."},
        ],
        architecture_components=[
            {"id": "frontend", "name": "Frontend", "category": "Frontend", "description": "React client.", "detected_technologies": ["React"], "evidence_paths": ["frontend/src/App.jsx"], "connects_to": ["Backend"]},
            {"id": "backend", "name": "Backend", "category": "Backend", "description": "FastAPI backend.", "detected_technologies": ["FastAPI"], "evidence_paths": ["backend/main.py"], "connects_to": []},
        ],
        api_endpoints=[
            {"method": "GET", "route": "/api/items", "source_file": "backend/main.py", "handler": "list_items", "confidence": "HIGH"},
            {"method": "POST", "route": "/api/secret", "source_file": ".env", "handler": "secret", "confidence": "LOW"},
        ],
        important_files=[
            {"relative_path": "backend/models.py", "category": "Data Model", "reason": "Contains model definitions."},
            {"relative_path": "backend/auth.py", "category": "Authentication/Security", "reason": "Authentication helper."},
            {"relative_path": "secrets/token.txt", "category": "Secret", "reason": "Should be excluded."},
        ],
        entry_points=[
            {"relative_path": "backend/main.py", "component_type": "API", "explanation": "Backend entry point.", "confidence": "HIGH"},
        ],
        database_technologies=["MongoDB"],
        external_services=["Firebase"],
        feature_flows=[{"name": "Login", "confidence": "MEDIUM", "steps": ["Open login page", "Submit credentials"]}],
    )


class ArchitectureDiagramServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_deterministic_generation_covers_all_supported_types(self):
        diagram_set = await ArchitectureDiagramService().generate(make_analysis())

        self.assertEqual([diagram.diagram_type for diagram in diagram_set.diagrams], DIAGRAM_TYPES)
        self.assertEqual(diagram_set.source_analysis_id, "analysis-1")
        self.assertTrue(any(diagram.nodes for diagram in diagram_set.diagrams))

    async def test_generation_uses_relative_safe_paths_only(self):
        diagram_set = await ArchitectureDiagramService().generate(make_analysis())
        all_paths = [
            path
            for diagram in diagram_set.diagrams
            for node in diagram.nodes
            for path in node.related_paths
        ]

        self.assertIn("backend/main.py", all_paths)
        self.assertNotIn(".env", all_paths)
        self.assertFalse(any("secret" in path.lower() for path in all_paths))
        self.assertFalse(any(":" in path[:3] for path in all_paths))

    async def test_ai_failure_or_malformed_output_falls_back_to_deterministic(self):
        async def failing(_diagram_set):
            raise RuntimeError("ai failed")

        async def malformed(_diagram_set):
            broken = ArchitectureDiagramSet(
                project_id="project-1",
                owner_session_id="",
                owner_uid=OWNER,
                source_analysis_id="analysis-1",
                diagrams=[],
            )
            return broken

        failed = await ArchitectureDiagramService(enhancer=failing).generate(make_analysis())
        malformed_result = await ArchitectureDiagramService(enhancer=malformed).generate(make_analysis())

        self.assertEqual(len(failed.diagrams), len(DIAGRAM_TYPES))
        self.assertEqual(len(malformed_result.diagrams), len(DIAGRAM_TYPES))


class FakeArchitectureDatabase:
    def __init__(self, project=None, analysis=None):
        self.db = object()
        self.project = project
        self.analysis = analysis
        self.diagram_set = None
        self.upserts = 0

    async def get_candidate_project(self, owner_id, project_id):
        self.owner_id = owner_id
        return self.project

    async def get_latest_project_analysis(self, owner_id, project_id):
        return self.analysis

    async def get_architecture_diagram_set(self, owner_id, project_id, source_analysis_id):
        return self.diagram_set

    async def upsert_architecture_diagram_set(self, diagram_set):
        self.upserts += 1
        diagram_set.id = "diagram-set-1"
        self.diagram_set = diagram_set
        return diagram_set.id


class ArchitectureDiagramEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db = main_module.db_service
        self.original_storage = main_module.project_storage
        app.dependency_overrides[get_candidate_owner_id] = lambda: OWNER

        class ReadyStorage:
            def ensure_ready(self):
                return None

        main_module.project_storage = ReadyStorage()

    def tearDown(self):
        main_module.db_service = self.original_db
        main_module.project_storage = self.original_storage
        app.dependency_overrides.clear()

    def test_analysis_required_when_missing(self):
        main_module.db_service = FakeArchitectureDatabase(project=make_project(), analysis=None)

        response = TestClient(app).post("/api/v1/candidate/projects/project-1/architecture")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "ANALYSIS_REQUIRED")

    def test_foreign_project_returns_404(self):
        main_module.db_service = FakeArchitectureDatabase(project=None, analysis=make_analysis())

        response = TestClient(app).post("/api/v1/candidate/projects/project-1/architecture")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "PROJECT_NOT_FOUND")

    def test_generation_is_idempotent_and_existing_diagrams_reused(self):
        fake = FakeArchitectureDatabase(project=make_project(), analysis=make_analysis())
        main_module.db_service = fake
        client = TestClient(app)

        first = client.post("/api/v1/candidate/projects/project-1/architecture")
        second = client.post("/api/v1/candidate/projects/project-1/architecture")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(fake.upserts, 1)
        self.assertEqual(len(second.json()["diagrams"]), len(DIAGRAM_TYPES))
        self.assertNotIn(OWNER, second.text)

    def test_get_diagram_type_response_contract(self):
        fake = FakeArchitectureDatabase(project=make_project(), analysis=make_analysis())
        main_module.db_service = fake
        client = TestClient(app)
        client.post("/api/v1/candidate/projects/project-1/architecture")

        response = client.get("/api/v1/candidate/projects/project-1/architecture/API_REQUEST_FLOW")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["diagram_type"], "API_REQUEST_FLOW")
        self.assertIn("nodes", data)
        self.assertIn("edges", data)


if __name__ == "__main__":
    unittest.main()
