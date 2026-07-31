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
    LessonAnswerSubmission,
    ProjectFeatureFlow,
)
from backend.services.database import DatabaseService
from backend.services.project_learning import LearningAIEnhancement, ProjectLearningService


OWNER = "550e8400-e29b-41d4-a716-446655440000"
OTHER = "550e8400-e29b-41d4-a716-446655440001"


def make_project(owner=OWNER, project_id="project-1"):
    return CandidateProject(
        id=project_id,
        owner_session_id=owner,
        name="Learning Fixture",
        source_type="zip",
        storage_key="a" * 32,
        status="ANALYZED",
    )


def make_analysis(project_id="project-1", owner=OWNER, frontend=True, backend=True, database=True, flows=True, status="COMPLETED_WITHOUT_AI", fingerprint="fp1"):
    techs = []
    components = []
    important_files = [
        {"relative_path": "README.md", "category": "README", "reason": "Explains the project."},
        {"relative_path": "package.json", "category": "Dependency Manifest", "reason": "Defines dependencies."},
    ]
    if frontend:
        techs.extend([
            DetectedTechnology(name="React", category="Frontend", confidence="HIGH", evidence_paths=["package.json"], reason="Detected dependency."),
            DetectedTechnology(name="Vite", category="Frontend", confidence="HIGH", evidence_paths=["package.json"], reason="Detected dependency."),
        ])
        components.append(ArchitectureComponent(id="frontend", name="Frontend", category="Client", description="Client UI.", evidence_paths=["src/main.jsx"]))
        important_files.append({"relative_path": "src/main.jsx", "category": "Application Entry Point", "reason": "Frontend entry."})
    if backend:
        techs.append(DetectedTechnology(name="FastAPI", category="Backend", confidence="HIGH", evidence_paths=["backend/main.py"], reason="Detected FastAPI."))
        components.append(ArchitectureComponent(id="backend", name="Backend/API", category="API", description="API layer.", evidence_paths=["backend/main.py"]))
        important_files.append({"relative_path": "backend/main.py", "category": "API Routes", "reason": "API routes."})
    if database:
        techs.append(DetectedTechnology(name="MongoDB", category="Database", confidence="MEDIUM", evidence_paths=["backend/database.py"], reason="Detected MongoDB."))
        components.append(ArchitectureComponent(id="database", name="Database", category="Data", description="Persistence.", evidence_paths=["backend/database.py"]))
        important_files.append({"relative_path": "backend/database.py", "category": "Service Layer", "reason": "Data access."})

    feature_flows = [ProjectFeatureFlow(name="Frontend to API request flow", confidence="MEDIUM", steps=["User clicks", "Frontend calls API", "Backend returns data"])] if flows else []
    return CandidateProjectAnalysis(
        id="analysis-1",
        project_id=project_id,
        owner_session_id=owner,
        status=status,
        source_fingerprint=fingerprint,
        project_name="Learning Fixture",
        project_type="full-stack application" if frontend and backend else "backend API" if backend else "library/package",
        project_summary="Stored analysis summary.",
        technologies=techs,
        important_files=important_files,
        api_endpoints=[DetectedApiEndpoint(method="GET", route="/health", source_file="backend/main.py")] if backend else [],
        database_technologies=["MongoDB"] if database else [],
        architecture_components=components,
        feature_flows=feature_flows,
        completed_at=datetime.now(timezone.utc),
    )


class LearningGenerationTests(unittest.IsolatedAsyncioTestCase):
    async def test_deterministic_path_generation_without_ai(self):
        service = ProjectLearningService()
        path = await service.generate_learning_path(make_project(), make_analysis(), use_ai=False)
        self.assertFalse(path.generated_with_ai)
        self.assertGreaterEqual(path.total_lessons, 5)
        self.assertLessEqual(path.total_lessons, 20)
        titles = [module.title for module in path.modules]
        self.assertIn("Frontend", titles)
        self.assertIn("Backend", titles)
        self.assertIn("Data and Authentication", titles)

    async def test_frontend_module_omitted_without_frontend_evidence(self):
        path = await ProjectLearningService().generate_learning_path(make_project(), make_analysis(frontend=False), use_ai=False)
        self.assertNotIn("Frontend", [module.title for module in path.modules])

    async def test_database_module_omitted_without_database_evidence(self):
        path = await ProjectLearningService().generate_learning_path(make_project(), make_analysis(database=False), use_ai=False)
        self.assertNotIn("Data and Authentication", [module.title for module in path.modules])

    async def test_feature_flow_lessons_created_from_detected_flows(self):
        path = await ProjectLearningService().generate_learning_path(make_project(), make_analysis(flows=True), use_ai=False)
        lesson_titles = [lesson.title for module in path.modules for lesson in module.lessons]
        self.assertIn("Frontend to API request flow", lesson_titles)

    async def test_unsupported_evidence_is_not_invented(self):
        path = await ProjectLearningService().generate_learning_path(make_project(), make_analysis(frontend=False, database=False, flows=False), use_ai=False)
        lesson_text = " ".join(lesson.title for module in path.modules for lesson in module.lessons)
        self.assertNotIn("Payment", lesson_text)
        self.assertNotIn("Notification", lesson_text)

    async def test_ai_failure_preserves_deterministic_path(self):
        with patch("backend.services.project_learning.LLMService.generate_structured", side_effect=Exception("no ai")):
            path = await ProjectLearningService().generate_learning_path(make_project(), make_analysis(), use_ai=True)
        self.assertFalse(path.generated_with_ai)
        self.assertGreaterEqual(path.total_lessons, 5)

    async def test_malformed_structured_ai_output_falls_back_safely(self):
        with patch("backend.services.project_learning.LLMService.generate_structured", side_effect=Exception("bad json")):
            path = await ProjectLearningService().generate_learning_path(make_project(), make_analysis(), use_ai=True)
        self.assertFalse(path.generated_with_ai)

    async def test_successful_ai_enhancement_marks_path(self):
        update = LearningAIEnhancement(updates=[])
        with patch("backend.services.project_learning.LLMService.generate_structured", return_value=update):
            path = await ProjectLearningService().generate_learning_path(make_project(), make_analysis(), use_ai=True)
        self.assertTrue(path.generated_with_ai)

    def test_compatibility_detects_fingerprint_change(self):
        service = ProjectLearningService()
        path = service.generate_deterministic_path(make_project(), make_analysis(fingerprint="fp1"))
        self.assertTrue(service.compatible(path, make_analysis(fingerprint="fp1")))
        self.assertFalse(service.compatible(path, make_analysis(fingerprint="fp2")))


class KnowledgeCheckAndProgressTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service = ProjectLearningService()
        self.path = await self.service.generate_learning_path(make_project(), make_analysis(), use_ai=False)
        self.path.id = "learning-1"
        self.lesson = self.path.modules[0].lessons[0]
        self.progress = self.service.initialize_progress(self.path)

    async def test_initial_progress_is_zero(self):
        self.assertEqual(self.progress.overall_progress_percent, 0.0)

    async def test_single_choice_submission_updates_completion(self):
        question = self.lesson.knowledge_check.questions[0]
        attempt, progress = await self.service.evaluate_lesson(
            self.path,
            self.lesson,
            self.progress,
            [LessonAnswerSubmission(question_id=question.id, answer=question.correct_answers[0])] + [
                LessonAnswerSubmission(question_id=item.id, answer=item.correct_answers if item.question_type == "multiple-choice" else (item.correct_answers[0] if item.correct_answers else "project"))
                for item in self.lesson.knowledge_check.questions[1:]
            ],
            use_ai=False,
        )
        self.assertIn(self.lesson.id, progress.completed_lesson_ids)
        self.assertEqual(attempt.score, 100.0)

    async def test_multiple_choice_partial_and_retry_best_score(self):
        lesson = next(lesson for module in self.path.modules for lesson in module.lessons if any(q.question_type == "multiple-choice" for q in lesson.knowledge_check.questions))
        question = next(q for q in lesson.knowledge_check.questions if q.question_type == "multiple-choice")
        wrong_answers = []
        for item in lesson.knowledge_check.questions:
            if item.id == question.id:
                wrong_answers.append(LessonAnswerSubmission(question_id=item.id, answer=[question.correct_answers[0]]))
            else:
                wrong_answers.append(LessonAnswerSubmission(question_id=item.id, answer=item.correct_answers[0]))
        attempt, progress = await self.service.evaluate_lesson(self.path, lesson, self.progress, wrong_answers, use_ai=False)
        self.assertLess(attempt.score, 100)
        right_answers = [LessonAnswerSubmission(question_id=item.id, answer=item.correct_answers if item.question_type == "multiple-choice" else item.correct_answers[0]) for item in lesson.knowledge_check.questions]
        attempt2, progress = await self.service.evaluate_lesson(self.path, lesson, progress, right_answers, use_ai=False)
        self.assertEqual(progress.lesson_scores[lesson.id], max(attempt.score, attempt2.score))

    async def test_true_false_evaluation(self):
        analysis = make_analysis(frontend=False, database=False, flows=True)
        path = await self.service.generate_learning_path(make_project(), analysis, use_ai=False)
        lesson = next(lesson for module in path.modules for lesson in module.lessons if any(q.question_type == "true/false" for q in lesson.knowledge_check.questions))
        progress = self.service.initialize_progress(path)
        answers = [LessonAnswerSubmission(question_id=item.id, answer=item.correct_answers[0]) for item in lesson.knowledge_check.questions]
        attempt, _ = await self.service.evaluate_lesson(path, lesson, progress, answers, use_ai=False)
        self.assertEqual(attempt.score, 100.0)

    async def test_short_answer_deterministic_fallback(self):
        analysis = make_analysis(frontend=False, backend=False, database=False, flows=False)
        path = await self.service.generate_learning_path(make_project(), analysis, use_ai=False)
        lesson = path.modules[0].lessons[0]
        question = next(q for q in lesson.knowledge_check.questions if q.question_type == "short-answer")
        progress = self.service.initialize_progress(path)
        answers = [LessonAnswerSubmission(question_id=item.id, answer=item.correct_answers[0] if item.correct_answers else "This project matters because it explains the project evidence.") for item in lesson.knowledge_check.questions]
        attempt, _ = await self.service.evaluate_lesson(path, lesson, progress, answers, use_ai=False)
        self.assertGreaterEqual(attempt.score, 80)
        self.assertTrue(any(result.question_id == question.id for result in attempt.question_results))

    async def test_invalid_question_ids_rejected(self):
        with self.assertRaises(ValueError):
            await self.service.evaluate_lesson(self.path, self.lesson, self.progress, [LessonAnswerSubmission(question_id="bad", answer="x")], use_ai=False)

    async def test_duplicate_answer_payload_is_handled_safely(self):
        question = self.lesson.knowledge_check.questions[0]
        with self.assertRaises(ValueError):
            await self.service.evaluate_lesson(
                self.path,
                self.lesson,
                self.progress,
                [
                    LessonAnswerSubmission(question_id=question.id, answer=question.correct_answers[0]),
                    LessonAnswerSubmission(question_id=question.id, answer="wrong"),
                ],
                use_ai=False,
            )

    async def test_module_and_overall_progress_complete(self):
        progress = self.progress
        for module in self.path.modules:
            for lesson in module.lessons:
                progress = self.service.mark_lesson_complete(self.path, progress, lesson.id)
        self.assertEqual(progress.overall_progress_percent, 100.0)
        self.assertEqual(progress.status, "COMPLETED")
        self.assertTrue(all(value == 100.0 for value in progress.module_progress.values()))


class FakeCollection:
    def __init__(self, docs=None):
        self.docs = docs or []
        self.next_id = 1

    async def find_one(self, query, sort=None):
        matches = [doc for doc in self.docs if all(doc.get(key) == value for key, value in query.items())]
        if sort:
            key, direction = sort[0]
            matches.sort(key=lambda item: item.get(key), reverse=direction < 0)
        return dict(matches[0]) if matches else None

    async def insert_one(self, doc):
        stored = dict(doc)
        stored["_id"] = f"id-{self.next_id}"
        self.next_id += 1
        self.docs.append(stored)
        return SimpleNamespace(inserted_id=stored["_id"])

    async def update_one(self, query, update, upsert=False):
        for doc in self.docs:
            if all(doc.get(key) == value for key, value in query.items()):
                doc.update(update.get("$set", {}))
                return SimpleNamespace(upserted_id=None)
        if upsert:
            stored = dict(query)
            stored.update(update.get("$set", {}))
            stored["_id"] = f"id-{self.next_id}"
            self.next_id += 1
            self.docs.append(stored)
            return SimpleNamespace(upserted_id=stored["_id"])
        return SimpleNamespace(upserted_id=None)

    async def replace_one(self, query, doc, upsert=False):
        for index, current in enumerate(self.docs):
            if all(current.get(key) == value for key, value in query.items()):
                stored = dict(doc)
                stored["_id"] = current["_id"]
                self.docs[index] = stored
                return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)

    async def delete_many(self, query):
        before = len(self.docs)
        self.docs[:] = [doc for doc in self.docs if not all(doc.get(key) == value for key, value in query.items())]
        return SimpleNamespace(deleted_count=before - len(self.docs))


class LearningOwnershipTests(unittest.TestCase):
    def test_foreign_session_cannot_read_learning_path(self):
        service = DatabaseService()
        path = ProjectLearningService().generate_deterministic_path(make_project(), make_analysis())
        doc = path.model_dump(exclude={"id"})
        doc["_id"] = "learning-1"
        service.db = SimpleNamespace(candidate_project_learning_paths=FakeCollection([doc]))
        self.assertIsNotNone(asyncio.run(service.get_learning_path(OWNER, "project-1", "learning-1")))
        self.assertIsNone(asyncio.run(service.get_learning_path(OTHER, "project-1", "learning-1")))

    def test_foreign_session_cannot_read_progress(self):
        path = ProjectLearningService().generate_deterministic_path(make_project(), make_analysis())
        path.id = "learning-1"
        progress = ProjectLearningService().initialize_progress(path)
        doc = progress.model_dump(exclude={"id"})
        doc["_id"] = "progress-1"
        service = DatabaseService()
        service.db = SimpleNamespace(candidate_project_learning_progress=FakeCollection([doc]))
        self.assertIsNotNone(asyncio.run(service.get_learning_progress(OWNER, "project-1", "learning-1")))
        self.assertIsNone(asyncio.run(service.get_learning_progress(OTHER, "project-1", "learning-1")))

    def test_project_deletion_cleans_learning_records(self):
        service = DatabaseService()
        service.db = SimpleNamespace(
            candidate_project_learning_paths=FakeCollection([{"_id": "p", "owner_session_id": OWNER, "project_id": "project-1"}]),
            candidate_project_learning_progress=FakeCollection([{"_id": "g", "owner_session_id": OWNER, "project_id": "project-1"}]),
            candidate_project_lesson_attempts=FakeCollection([{"_id": "a", "owner_session_id": OWNER, "project_id": "project-1"}]),
        )
        deleted = asyncio.run(service.delete_project_learning_for_project(OWNER, "project-1"))
        self.assertEqual(deleted, 3)


if __name__ == "__main__":
    unittest.main()
