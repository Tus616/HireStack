import asyncio
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.dependencies import get_candidate_owner_id
from backend.main import app, db_service
from backend.models import (
    CandidateProject,
    GeneralInterviewConfig,
    GeneralInterviewReport,
    GeneralInterviewScoreBreakdown,
    GeneralInterviewSession,
    InterviewPerformanceCategory,
    ProjectInterviewConfig,
    ProjectInterviewReport,
    ProjectInterviewScoreBreakdown,
    ProjectInterviewSession,
    ProjectLearningModule,
    ProjectLearningPath,
    ProjectLearningProgress,
    ProjectLesson,
)
from backend.services.interview_performance import AiPerformanceSummary, InterviewPerformanceService


OWNER = "550e8400-e29b-41d4-a716-446655440000"
OTHER = "550e8400-e29b-41d4-a716-446655440001"
NOW = datetime.now(timezone.utc)


def project_session(score=80, status="COMPLETED", days=0, project_id="project-1", session_id="pi-1"):
    report = ProjectInterviewReport(
        overall_score=score,
        score_breakdown=ProjectInterviewScoreBreakdown(
            overall_score=score,
            technical_correctness=score,
            project_specific_grounding=score - 5,
            completeness=score,
            architecture_flow_understanding=score - 10,
            tradeoff_reasoning=55,
            communication_clarity=score,
            applicable_dimensions=["technical_correctness", "project_specific_grounding"],
        ),
        strongest_areas=["Architecture"] if score >= 75 else [],
        weak_areas=["trade-off explanation"] if score < 70 else ["trade-off explanation"],
        missed_concepts=["API flow"] if score < 70 else [],
        recurring_inaccuracies=["Does not mention failure handling"] if score < 70 else [],
    ) if status == "COMPLETED" else None
    return ProjectInterviewSession(
        id=session_id,
        project_id=project_id,
        analysis_id="analysis-1",
        owner_session_id=OWNER,
        status=status,
        config=ProjectInterviewConfig(difficulty="INTERMEDIATE", question_count=5),
        question_count=5,
        completed_primary_count=5 if status == "COMPLETED" else 1,
        final_report=report,
        score_breakdown=report.score_breakdown if report else None,
        created_at=NOW - timedelta(days=days),
        updated_at=NOW - timedelta(days=days),
        completed_at=NOW - timedelta(days=days) if status == "COMPLETED" else None,
    )


def general_session(score=70, status="COMPLETED", days=0, interview_type="TECHNICAL", session_id="gi-1"):
    report = GeneralInterviewReport(
        overall_score=score,
        score_breakdown=GeneralInterviewScoreBreakdown(
            overall_score=score,
            interview_type_score=score,
            technical_score=score if interview_type in {"TECHNICAL", "CORE_CS"} else None,
            communication_score=score - 5,
            clarity_score=score,
            practical_understanding_score=score - 10 if interview_type == "TECHNICAL" else None,
            behavioural_star_score=score if interview_type == "BEHAVIOURAL" else None,
            hr_response_quality_score=score if interview_type == "HR" else None,
            resume_explanation_score=score if interview_type == "RESUME_BASED" else None,
            applicable_dimensions=["overall"],
        ),
        strongest_areas=["Communication"] if score >= 75 else [],
        weak_areas=["DBMS"] if score < 70 else [],
        recurring_mistakes=["Missing STAR result"] if interview_type == "BEHAVIOURAL" and score < 70 else [],
        missed_concepts=["index"] if score < 70 else [],
    ) if status == "COMPLETED" else None
    return GeneralInterviewSession(
        id=session_id,
        owner_session_id=OWNER,
        status=status,
        config=GeneralInterviewConfig(interview_type=interview_type, role="BACKEND_DEVELOPER", difficulty="INTERMEDIATE", question_count=5, topics=["DBMS"] if interview_type == "CORE_CS" else []),
        primary_question_count=5,
        answered_primary_questions=5 if status == "COMPLETED" else 1,
        final_report=report,
        score_breakdown=report.score_breakdown if report else None,
        created_at=NOW - timedelta(days=days),
        updated_at=NOW - timedelta(days=days),
        completed_at=NOW - timedelta(days=days) if status == "COMPLETED" else None,
    )


def project():
    return CandidateProject(id="project-1", owner_session_id=OWNER, name="Recruitment App", source_type="zip", storage_key="x" * 32, status="ANALYZED")


def learning_path():
    lesson = ProjectLesson(id="lesson-api", module_id="m1", order=1, title="API Flow", objective="Understand API and feature flow.")
    module = ProjectLearningModule(id="m1", order=1, title="Architecture", description="Project architecture.", lessons=[lesson])
    return ProjectLearningPath(id="path-1", project_id="project-1", analysis_id="analysis-1", owner_session_id=OWNER, title="Path", description="Path", modules=[module], total_lessons=1)


def learning_progress():
    return ProjectLearningProgress(project_id="project-1", learning_path_id="path-1", owner_session_id=OWNER, overall_progress_percent=40, lesson_scores={"lesson-api": 50})


class PerformanceServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = InterviewPerformanceService()

    def dashboard(self, project_sessions=None, general_sessions=None, range_value="ALL_TIME"):
        return self.service.build_dashboard(
            OWNER,
            project_sessions or [],
            general_sessions or [],
            [project()],
            [learning_path()],
            [learning_progress()],
            [],
            range_value,
        )

    def test_empty_dashboard_has_no_fake_scores(self):
        dashboard = self.dashboard()
        self.assertEqual(dashboard.overview.completed_sessions, 0)
        self.assertIsNone(dashboard.overview.average_score)
        self.assertEqual(dashboard.readiness.level, "NOT_ENOUGH_DATA")
        self.assertEqual(dashboard.strengths, [])
        self.assertEqual(dashboard.weak_areas, [])
        self.assertTrue(dashboard.recommended_actions)

    def test_inclusion_rules_use_completed_only_for_average(self):
        dashboard = self.dashboard(
            [project_session(90), project_session(status="IN_PROGRESS", session_id="active"), project_session(status="ABANDONED", session_id="abandoned")],
            [general_session(50)],
        )
        self.assertEqual(dashboard.overview.completed_sessions, 2)
        self.assertEqual(dashboard.overview.active_sessions, 1)
        self.assertEqual(dashboard.overview.abandoned_sessions, 1)
        self.assertEqual(dashboard.overview.average_score, 70)

    def test_time_filters_and_score_change(self):
        dashboard = self.dashboard([project_session(60, days=20), project_session(75, days=2, session_id="pi-2")], [], "LAST_7_DAYS")
        self.assertEqual(dashboard.overview.completed_sessions, 1)
        self.assertIsNone(dashboard.overview.score_change)
        all_time = self.dashboard([project_session(60, days=20), project_session(75, days=2, session_id="pi-2")])
        self.assertEqual(all_time.overview.score_change, 15)

    def test_invalid_range_rejected(self):
        with self.assertRaises(ValueError):
            self.dashboard([project_session()], [], "BAD")

    def test_normalization_ignores_missing_dimensions(self):
        dashboard = self.dashboard([], [general_session(80, interview_type="HR")])
        names = {item.name for item in dashboard.category_breakdown}
        self.assertIn("HR_RESPONSE_QUALITY", names)
        self.assertNotIn("TECHNICAL_CORRECTNESS", names)

    def test_readiness_confidence_and_bounds(self):
        one = self.dashboard([], [general_session(80)])
        self.assertEqual(one.readiness.confidence, "LOW")
        many = self.dashboard([project_session(90), project_session(70, session_id="pi-2"), project_session(50, session_id="pi-3")], [general_session(80)])
        self.assertGreaterEqual(many.readiness.score, 0)
        self.assertLessEqual(many.readiness.score, 100)
        self.assertEqual(many.readiness.confidence, "HIGH")
        self.assertNotIn("hiring", many.readiness.explanation.lower())

    def test_strengths_weak_areas_learning_and_mentor_links(self):
        dashboard = self.dashboard([project_session(55)], [])
        self.assertTrue(dashboard.weak_areas)
        self.assertTrue(dashboard.learning_connections)
        self.assertTrue(any(item.suggested_mentor_question for item in dashboard.weak_areas))
        self.assertTrue(any(action.action_type in {"REVIEW_LESSON", "ASK_MENTOR", "START_GENERAL_INTERVIEW"} for action in dashboard.recommended_actions))

    def test_recurring_mistakes_are_normalized_without_raw_answers(self):
        dashboard = self.dashboard([project_session(55)], [general_session(60, interview_type="BEHAVIOURAL")])
        labels = [item.label for item in dashboard.recurring_mistakes]
        self.assertIn("Weak failure-handling discussion", labels)
        self.assertTrue(all("candidate answer" not in item.explanation.lower() for item in dashboard.recurring_mistakes))

    def test_core_cs_topic_performance_groups_attempted_topics(self):
        dashboard = self.dashboard([], [general_session(72, interview_type="CORE_CS")])
        self.assertTrue(any(item.name == "CORE_CS" for item in dashboard.category_breakdown))
        self.assertTrue(dashboard.interview_type_breakdown)

    def test_ai_summary_success_and_failure_do_not_change_numbers(self):
        dashboard = self.dashboard([], [general_session(80)])
        before = dashboard.overview.average_score
        with patch("backend.services.interview_performance.LLMService.generate_structured", return_value=AiPerformanceSummary(summary="Aggregate-only summary.")):
            updated = asyncio.run(self.service.add_ai_summary(dashboard))
        self.assertEqual(updated.overview.average_score, before)
        self.assertTrue(updated.ai_summary.generated_with_ai)
        with patch("backend.services.interview_performance.LLMService.generate_structured", side_effect=Exception("down")):
            fallback = asyncio.run(self.service.add_ai_summary(updated))
        self.assertEqual(fallback.overview.average_score, before)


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

    def find(self, query):
        return FakeCursor([doc for doc in self.docs if self._matches(doc, query)])

    def _matches(self, doc, query):
        for key, value in query.items():
            if key == "$and":
                if not all(self._matches(doc, item) for item in value):
                    return False
            elif key == "$or":
                if not any(self._matches(doc, item) for item in value):
                    return False
            elif doc.get(key) != value:
                return False
        return True


class PerformanceEndpointOwnershipTests(unittest.TestCase):
    def setUp(self):
        app.dependency_overrides[get_candidate_owner_id] = lambda: OWNER
        ps = project_session(90)
        ps_doc = ps.model_dump(exclude={"id"})
        ps_doc["_id"] = "project-interview"
        gs = general_session(40)
        gs_doc = gs.model_dump(exclude={"id"})
        gs_doc["_id"] = "general-interview"
        foreign = general_session(100)
        foreign.owner_session_id = OTHER
        foreign_doc = foreign.model_dump(exclude={"id"})
        foreign_doc["_id"] = "foreign"
        project_doc = project().model_dump(exclude={"id"})
        project_doc["_id"] = "project-1"
        path_doc = learning_path().model_dump(exclude={"id"})
        path_doc["_id"] = "path-1"
        progress_doc = learning_progress().model_dump(exclude={"id"})
        progress_doc["_id"] = "progress-1"
        db_service.db = SimpleNamespace(
            candidate_project_interview_sessions=FakeCollection([ps_doc]),
            candidate_general_interview_sessions=FakeCollection([gs_doc, foreign_doc]),
            candidate_projects=FakeCollection([project_doc]),
            candidate_project_learning_paths=FakeCollection([path_doc]),
            candidate_project_learning_progress=FakeCollection([progress_doc]),
            candidate_project_analyses=FakeCollection([]),
        )

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_endpoint_uses_only_authenticated_owner(self):
        client = TestClient(app)
        response = client.get("/api/v1/candidate/interviews/performance")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["overview"]["completed_sessions"], 2)
        self.assertEqual(data["overview"]["best_score"], 90)
        self.assertNotIn(OTHER, response.text)

    def test_missing_authentication_rejected(self):
        app.dependency_overrides.clear()
        client = TestClient(app)
        response = client.get("/api/v1/candidate/interviews/performance")
        self.assertEqual(response.status_code, 401)

    def test_invalid_range_returns_422_or_400(self):
        client = TestClient(app)
        response = client.get("/api/v1/candidate/interviews/performance?range=BAD")
        self.assertIn(response.status_code, {400, 422})


if __name__ == "__main__":
    unittest.main()
