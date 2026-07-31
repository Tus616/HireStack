import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from backend.models import (
    ArchitectureComponent,
    CandidateProject,
    CandidateProjectAnalysis,
    DetectedApiEndpoint,
    DetectedTechnology,
    ProjectFeatureFlow,
    ProjectInterviewConfig,
)
from backend.services.database import DatabaseService
from backend.services.project_interview import AIInterviewEvaluation, ProjectInterviewService


OWNER = "550e8400-e29b-41d4-a716-446655440000"
OTHER = "550e8400-e29b-41d4-a716-446655440001"


def make_project(owner=OWNER, project_id="project-1"):
    return CandidateProject(
        id=project_id,
        owner_session_id=owner,
        name="Interview Fixture",
        source_type="zip",
        storage_key="c" * 32,
        status="ANALYZED",
    )


def make_analysis(owner=OWNER, project_id="project-1", frontend=True, backend=True, database=True):
    techs = []
    important_files = [{"relative_path": "README.md", "category": "README", "reason": "Explains the project."}]
    components = []
    if frontend:
        techs.append(DetectedTechnology(name="React", category="Frontend", confidence="HIGH", evidence_paths=["package.json"], reason="Detected React."))
        important_files.append({"relative_path": "frontend/src/App.jsx", "category": "Application Entry Point", "reason": "Frontend routing."})
        components.append(ArchitectureComponent(id="frontend", name="Frontend", category="Client", description="Client UI.", evidence_paths=["frontend/src/App.jsx"]))
    if backend:
        techs.append(DetectedTechnology(name="FastAPI", category="Backend", confidence="HIGH", evidence_paths=["backend/main.py"], reason="Detected FastAPI."))
        important_files.append({"relative_path": "backend/main.py", "category": "API Routes", "reason": "Backend routes."})
        components.append(ArchitectureComponent(id="backend", name="Backend/API", category="API", description="API layer.", evidence_paths=["backend/main.py"]))
    if database:
        techs.append(DetectedTechnology(name="MongoDB", category="Database", confidence="MEDIUM", evidence_paths=["backend/database.py"], reason="Detected MongoDB."))
        important_files.append({"relative_path": "backend/database.py", "category": "Service Layer", "reason": "Persistence."})
    return CandidateProjectAnalysis(
        id="analysis-1",
        project_id=project_id,
        owner_session_id=owner,
        status="COMPLETED",
        source_fingerprint="fingerprint",
        project_name="Interview Fixture",
        project_type="full-stack application",
        project_summary="React frontend, FastAPI backend, and MongoDB persistence.",
        technologies=techs,
        important_files=important_files,
        api_endpoints=[DetectedApiEndpoint(method="GET", route="/health", source_file="backend/main.py", handler="health")] if backend else [],
        database_technologies=["MongoDB"] if database else [],
        architecture_components=components,
        feature_flows=[ProjectFeatureFlow(name="Frontend to API flow", confidence="MEDIUM", steps=["User opens UI", "React calls FastAPI", "FastAPI reads MongoDB"])],
        completed_at=datetime.now(timezone.utc),
    )


class ProjectInterviewServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_session_plan_is_project_grounded_and_hides_rubric_publicly(self):
        service = ProjectInterviewService()
        session = service.create_session(make_project(), make_analysis(), None, None, None, ProjectInterviewConfig(question_count=5))
        self.assertEqual(session.status, "IN_PROGRESS")
        self.assertEqual(session.question_count, 5)
        self.assertTrue(session.current_question.expected_concepts)
        public_question = service.public_question(session.current_question)
        self.assertFalse(hasattr(public_question, "expected_concepts"))
        self.assertTrue(any(ref.relative_path for ref in public_question.evidence_references))

    async def test_unsupported_focus_area_is_rejected(self):
        service = ProjectInterviewService()
        config = ProjectInterviewConfig(question_count=5, focus_area="DATABASE")
        with self.assertRaises(ValueError):
            service.create_session(make_project(), make_analysis(database=False), None, None, None, config)

    async def test_deterministic_answer_advances_without_ai(self):
        service = ProjectInterviewService()
        session = service.create_session(make_project(), make_analysis(), None, None, None, ProjectInterviewConfig(question_count=5))
        question_id = session.current_question.id
        answer = "This React and FastAPI project flows from frontend components to API routes and MongoDB persistence with clear tradeoffs because the backend owns data access."
        session, evaluation = await service.submit_answer(session, answer, question_id, make_analysis(), None, use_ai=False)
        self.assertEqual(evaluation.provider, "deterministic")
        self.assertEqual(session.answered_count, 1)
        self.assertEqual(len([turn for turn in session.turns if turn.answer]), 1)
        self.assertIsNotNone(session.current_question)

    async def test_ai_failure_uses_deterministic_fallback(self):
        service = ProjectInterviewService()
        session = service.create_session(make_project(), make_analysis(), None, None, None, ProjectInterviewConfig(question_count=5))
        with patch("backend.services.project_interview.LLMService.generate_structured", side_effect=Exception("down")):
            session, evaluation = await service.submit_answer(session, "React FastAPI MongoDB API flow because architecture tradeoff", session.current_question.id, make_analysis(), None, use_ai=True)
        self.assertTrue(evaluation.fallback_used)
        self.assertEqual(evaluation.provider, "deterministic")

    async def test_successful_ai_evaluation_records_provider(self):
        service = ProjectInterviewService()
        session = service.create_session(make_project(), make_analysis(), None, None, None, ProjectInterviewConfig(question_count=5))
        ai = AIInterviewEvaluation(
            overall_score=88,
            technical_correctness=90,
            project_grounding=90,
            completeness=85,
            architecture_flow=85,
            tradeoff_reasoning=80,
            communication_clarity=90,
            strengths=["Grounded answer."],
            missing_points=[],
            inaccuracies=[],
            improvement_feedback="Strong answer.",
            follow_up_required=False,
        )
        with patch("backend.services.project_interview.LLMService.generate_structured", return_value=ai):
            session, evaluation = await service.submit_answer(session, "React FastAPI MongoDB API flow because architecture tradeoff", session.current_question.id, make_analysis(), None, use_ai=True)
        self.assertFalse(evaluation.fallback_used)
        self.assertIn(evaluation.provider, {"gemini", "groq", "deterministic"})

    async def test_completion_generates_report(self):
        service = ProjectInterviewService()
        session = service.create_session(make_project(), make_analysis(), None, None, None, ProjectInterviewConfig(question_count=5))
        for _ in range(20):
            if session.status == "COMPLETED":
                break
            text = "React FastAPI MongoDB API route architecture component flow security limitation scale because tradeoff persistence frontend backend."
            session, _ = await service.submit_answer(session, text, session.current_question.id, make_analysis(), None, use_ai=False)
        self.assertEqual(session.status, "COMPLETED")
        self.assertIsNotNone(session.final_report)
        self.assertLessEqual(session.completed_primary_count, 5)


class FakeCursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction):
        self.docs.sort(key=lambda item: item.get(key), reverse=direction < 0)
        return self

    def __aiter__(self):
        self.index = 0
        return self

    async def __anext__(self):
        if self.index >= len(self.docs):
            raise StopAsyncIteration
        item = dict(self.docs[self.index])
        self.index += 1
        return item


class FakeCollection:
    def __init__(self, docs=None):
        self.docs = docs or []
        self.next_id = 1

    def find(self, query):
        return FakeCursor([doc for doc in self.docs if all(doc.get(key) == value for key, value in query.items())])

    async def find_one(self, query):
        matches = [doc for doc in self.docs if all(doc.get(key) == value for key, value in query.items())]
        return dict(matches[0]) if matches else None

    async def insert_one(self, doc):
        stored = dict(doc)
        stored["_id"] = f"interview-{self.next_id}"
        self.next_id += 1
        self.docs.append(stored)
        return SimpleNamespace(inserted_id=stored["_id"])

    async def replace_one(self, query, doc, upsert=False):
        for index, current in enumerate(self.docs):
            if all(current.get(key) == value for key, value in query.items()):
                stored = dict(doc)
                stored["_id"] = current["_id"]
                self.docs[index] = stored
                return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)

    async def delete_one(self, query):
        before = len(self.docs)
        self.docs[:] = [doc for doc in self.docs if not all(doc.get(key) == value for key, value in query.items())]
        return SimpleNamespace(deleted_count=before - len(self.docs))

    async def delete_many(self, query):
        before = len(self.docs)
        self.docs[:] = [doc for doc in self.docs if not all(doc.get(key) == value for key, value in query.items())]
        return SimpleNamespace(deleted_count=before - len(self.docs))


class ProjectInterviewOwnershipTests(unittest.TestCase):
    def test_foreign_session_cannot_read_or_delete_interview(self):
        session = ProjectInterviewService().create_session(make_project(), make_analysis(), None, None, None, ProjectInterviewConfig(question_count=5))
        doc = session.model_dump(exclude={"id"})
        doc["_id"] = "interview-1"
        service = DatabaseService()
        service.db = SimpleNamespace(candidate_project_interview_sessions=FakeCollection([doc]))
        self.assertIsNotNone(asyncio.run(service.get_project_interview_session(OWNER, "project-1", "interview-1")))
        self.assertIsNone(asyncio.run(service.get_project_interview_session(OTHER, "project-1", "interview-1")))
        self.assertFalse(asyncio.run(service.delete_project_interview_session(OTHER, "project-1", "interview-1")))
        self.assertTrue(asyncio.run(service.delete_project_interview_session(OWNER, "project-1", "interview-1")))

    def test_project_deletion_removes_interviews(self):
        service = DatabaseService()
        service.db = SimpleNamespace(candidate_project_interview_sessions=FakeCollection([
            {"_id": "interview-1", "owner_session_id": OWNER, "project_id": "project-1"},
            {"_id": "interview-2", "owner_session_id": OWNER, "project_id": "project-2"},
        ]))
        deleted = asyncio.run(service.delete_project_interviews_for_project(OWNER, "project-1"))
        self.assertEqual(deleted, 1)


if __name__ == "__main__":
    unittest.main()
