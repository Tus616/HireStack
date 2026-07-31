import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from pydantic import BaseModel, Field

from backend.models import (
    ArchitectureComponent,
    CandidateProject,
    CandidateProjectAnalysis,
    LessonAttempt,
    LessonAnswerSubmission,
    LessonKnowledgeCheck,
    LessonProgress,
    LessonQuestion,
    LessonQuestionResult,
    LessonSection,
    ProjectFeatureFlow,
    ProjectLearningModule,
    ProjectLearningPath,
    ProjectLearningProgress,
    ProjectLesson,
)
from backend.services.llm import LLMService

logger = logging.getLogger(__name__)

LEARNING_VERSION = "project-learning-v1"
MAX_LESSONS = 20


class LessonAIUpdate(BaseModel):
    lesson_id: str
    objective: Optional[str] = None
    simple_explanation: Optional[str] = None
    analogy: Optional[str] = None
    interview_takeaways: List[str] = Field(default_factory=list)
    recap: List[str] = Field(default_factory=list)


class LearningAIEnhancement(BaseModel):
    updates: List[LessonAIUpdate] = Field(default_factory=list)


class ProjectLearningService:
    async def generate_learning_path(
        self,
        project: CandidateProject,
        analysis: CandidateProjectAnalysis,
        use_ai: bool = True,
    ) -> ProjectLearningPath:
        path = self.generate_deterministic_path(project, analysis)
        if use_ai:
            enhanced = await self._try_ai_enhancement(path, analysis)
            if enhanced:
                path = enhanced
                path.generated_with_ai = True
            else:
                path.generated_with_ai = False
        return path

    def generate_deterministic_path(
        self,
        project: CandidateProject,
        analysis: CandidateProjectAnalysis,
    ) -> ProjectLearningPath:
        modules: List[ProjectLearningModule] = []
        module_order = 1
        lesson_order = 1

        def add_module(title: str, description: str, lesson_specs: List[Tuple[str, str, str, List[str], List[str], List[str]]]):
            nonlocal module_order, lesson_order
            if not lesson_specs:
                return
            module_id = self._slug(title)
            lessons: List[ProjectLesson] = []
            for title_text, objective, focus, files, techs, flows in lesson_specs:
                if len([lesson for module in modules for lesson in module.lessons]) + len(lessons) >= MAX_LESSONS:
                    break
                lesson_id = f"{module_id}-{len(lessons) + 1}"
                lessons.append(self._build_lesson(
                    lesson_id=lesson_id,
                    module_id=module_id,
                    order=lesson_order,
                    title=title_text,
                    objective=objective,
                    focus=focus,
                    analysis=analysis,
                    important_files=files,
                    technologies=techs,
                    feature_flows=flows,
                ))
                lesson_order += 1
            if lessons:
                modules.append(ProjectLearningModule(
                    id=module_id,
                    order=module_order,
                    title=title,
                    description=description,
                    lessons=lessons,
                ))
                module_order += 1

        frontend_techs = self._tech_names(analysis, "Frontend")
        backend_techs = self._tech_names(analysis, "Backend")
        database_techs = list(analysis.database_technologies)
        ai_services = list(analysis.external_services)
        has_frontend = bool(frontend_techs or self._components(analysis, {"Client"}))
        has_backend = bool(backend_techs or analysis.api_endpoints or self._components(analysis, {"API"}))
        has_database = bool(database_techs or self._components(analysis, {"Data"}))
        has_auth = any(item.get("category") == "Authentication/Security" for item in analysis.important_files) or bool(self._components(analysis, {"Security"}))

        entry_files = [entry.relative_path for entry in analysis.entry_points[:6]]
        important_files = [item["relative_path"] for item in analysis.important_files[:10]]
        foundation_files = self._unique(entry_files + important_files[:4])

        add_module("Project Foundation", "Start with the purpose, shape, stack, and files that orient the project.", [
            ("What This Project Does", "Explain the project purpose using the analysed evidence.", "purpose", foundation_files[:5], self._all_tech_names(analysis)[:8], []),
            ("Technology Stack and Folder Structure", "Recognize the main technologies and where they appear.", "stack", foundation_files[:8], self._all_tech_names(analysis)[:10], []),
        ])

        architecture_lessons = [
            ("High-Level Architecture", "Describe the main components and how the project is organized.", "architecture", self._component_files(analysis.architecture_components), self._all_tech_names(analysis)[:10], []),
        ]
        if len(analysis.architecture_components) > 1 or analysis.feature_flows:
            architecture_lessons.append(("How Components Communicate", "Follow how information moves between detected components.", "communication", self._component_files(analysis.architecture_components), self._all_tech_names(analysis)[:10], [flow.name for flow in analysis.feature_flows[:3]]))
        if ai_services:
            architecture_lessons.append(("External Services and Infrastructure", "Understand the detected external or AI services.", "external-services", important_files[:6], ai_services, []))
        add_module("Architecture", "Build a mental model of the system boundaries and communication paths.", architecture_lessons)

        if has_frontend:
            frontend_files = self._files_by_categories(analysis, {"Application Entry Point", "Dependency Manifest"}) + [path for path in important_files if any(word in path.lower() for word in ["frontend", "src", "component", "page", "route"])]
            frontend_lessons = [
                ("Frontend Entry Point and Routing", "Understand where the user interface starts and how navigation appears.", "frontend-entry", self._unique(frontend_files)[:8], frontend_techs, []),
                ("Frontend API Communication", "Connect the frontend layer to the detected API/request flow.", "frontend-api", self._unique(frontend_files)[:8], frontend_techs, [flow.name for flow in analysis.feature_flows if "frontend" in flow.name.lower()][:2]),
            ]
            add_module("Frontend", "Study the detected client-side layer without reading full source files.", frontend_lessons)

        if has_backend:
            backend_files = self._files_by_categories(analysis, {"Application Entry Point", "API Routes", "Service Layer"}) + [path for path in important_files if any(word in path.lower() for word in ["backend", "server", "api", "route", "controller", "service"])]
            backend_lessons = [
                ("Backend Entry Point", "Identify where the server-side application starts.", "backend-entry", self._unique(backend_files)[:8], backend_techs, []),
            ]
            if analysis.api_endpoints:
                backend_lessons.append(("Routes and Controllers", "Explain the detected API endpoints and their role.", "api-routes", self._unique(backend_files)[:8], backend_techs, []))
            if any(item.get("category") == "Service Layer" for item in analysis.important_files):
                backend_lessons.append(("Service Layer and Business Logic", "Understand where business or data access logic appears.", "service-layer", self._unique(backend_files)[:8], backend_techs, []))
            add_module("Backend", "Study server entry points, routes, and service boundaries.", backend_lessons)

        data_lessons = []
        if has_database:
            data_lessons.append(("Database and Data Lifecycle", "Explain how persistence appears in this project.", "database", self._files_by_categories(analysis, {"Model/Schema", "Service Layer", "Dependency Manifest"})[:8], database_techs, [flow.name for flow in analysis.feature_flows if "persist" in flow.name.lower()][:2]))
        if has_auth:
            data_lessons.append(("Authentication and Authorization", "Understand the detected authentication or security-related files.", "auth", self._files_by_categories(analysis, {"Authentication/Security"})[:8], [], []))
        add_module("Data and Authentication", "Learn persistence and security only where evidence exists.", data_lessons)

        flow_lessons = []
        for flow in analysis.feature_flows[:5]:
            flow_lessons.append((flow.name, f"Trace the detected {flow.name.lower()} step by step.", "feature-flow", important_files[:8], self._all_tech_names(analysis)[:8], [flow.name]))
        add_module("Core Features", "Follow the main request and feature flows detected in the analysis.", flow_lessons)

        add_module("Interview Readiness", "Turn project understanding into concise interview explanations.", [
            ("Explain the Project in 60 Seconds", "Prepare a clear, evidence-grounded project explanation.", "interview-summary", foundation_files[:6], self._all_tech_names(analysis)[:8], [flow.name for flow in analysis.feature_flows[:3]]),
            ("Challenges, Limitations, and Improvements", "Discuss limitations and improvement ideas without inventing facts.", "limitations", important_files[:6], self._all_tech_names(analysis)[:8], []),
        ])

        total_lessons = sum(len(module.lessons) for module in modules)
        if total_lessons < 5:
            modules = self._ensure_minimum_lessons(modules, analysis)
            total_lessons = sum(len(module.lessons) for module in modules)

        return ProjectLearningPath(
            project_id=project.id or "",
            analysis_id=analysis.id or "",
            owner_session_id=project.owner_session_id,
            learning_version=LEARNING_VERSION,
            analysis_version=analysis.analysis_version,
            source_fingerprint=analysis.source_fingerprint,
            title=f"Guided Learning for {analysis.project_name}",
            description=f"A step-by-step path grounded in the stored analysis for this {analysis.project_type}.",
            modules=modules,
            total_lessons=min(total_lessons, MAX_LESSONS),
            generated_with_ai=False,
        )

    def initialize_progress(self, path: ProjectLearningPath) -> ProjectLearningProgress:
        first_lesson = self._lesson_ids(path)[0] if path.total_lessons else None
        return ProjectLearningProgress(
            project_id=path.project_id,
            learning_path_id=path.id or "",
            owner_session_id=path.owner_session_id,
            current_lesson_id=first_lesson,
            lesson_progress={
                lesson.id: LessonProgress(lesson_id=lesson.id, status="AVAILABLE")
                for module in path.modules
                for lesson in module.lessons
            },
            module_progress={module.id: 0.0 for module in path.modules},
        )

    async def evaluate_lesson(
        self,
        path: ProjectLearningPath,
        lesson: ProjectLesson,
        progress: ProjectLearningProgress,
        answers: List[LessonAnswerSubmission],
        use_ai: bool = True,
    ) -> Tuple[LessonAttempt, ProjectLearningProgress]:
        questions = {question.id: question for question in lesson.knowledge_check.questions}
        seen: Set[str] = set()
        results: List[LessonQuestionResult] = []
        for answer in answers:
            if answer.question_id in seen:
                continue
            seen.add(answer.question_id)
            question = questions.get(answer.question_id)
            if not question:
                raise ValueError(f"Unknown question id: {answer.question_id}")
            results.append(await self._evaluate_question(question, answer, use_ai=use_ai))
        missing = set(questions) - seen
        if missing:
            raise ValueError(f"Missing answer for question id: {sorted(missing)[0]}")

        score = round(sum(result.score for result in results) / len(results), 2) if results else 100.0
        attempt = LessonAttempt(
            project_id=path.project_id,
            learning_path_id=path.id or "",
            lesson_id=lesson.id,
            owner_session_id=path.owner_session_id,
            submitted_answers=answers,
            question_results=results,
            score=score,
            feedback="Lesson completed. Review any items marked for another pass." if score < 100 else "Great work. This lesson is complete.",
        )
        self.mark_lesson_complete(path, progress, lesson.id, score)
        return attempt, progress

    def mark_lesson_complete(
        self,
        path: ProjectLearningPath,
        progress: ProjectLearningProgress,
        lesson_id: str,
        score: Optional[float] = None,
    ) -> ProjectLearningProgress:
        lesson_ids = self._lesson_ids(path)
        if lesson_id not in lesson_ids:
            raise ValueError("Lesson not found in learning path.")
        now = datetime.now(timezone.utc)
        if lesson_id not in progress.completed_lesson_ids:
            progress.completed_lesson_ids.append(lesson_id)
        if score is not None:
            previous = progress.lesson_scores.get(lesson_id)
            progress.lesson_scores[lesson_id] = max(previous, score) if previous is not None else score
        lesson_progress = progress.lesson_progress.get(lesson_id) or LessonProgress(lesson_id=lesson_id)
        lesson_progress.status = "COMPLETED"
        lesson_progress.completed_at = lesson_progress.completed_at or now
        lesson_progress.best_score = progress.lesson_scores.get(lesson_id)
        lesson_progress.attempts += 1 if score is not None else 0
        progress.lesson_progress[lesson_id] = lesson_progress
        next_lesson = next((item for item in lesson_ids if item not in progress.completed_lesson_ids), lesson_id)
        progress.current_lesson_id = next_lesson
        progress.last_activity_at = now
        progress.started_at = progress.started_at or now
        self.recalculate_progress(path, progress)
        return progress

    def recalculate_progress(self, path: ProjectLearningPath, progress: ProjectLearningProgress) -> ProjectLearningProgress:
        completed = set(progress.completed_lesson_ids)
        progress.module_progress = {}
        for module in path.modules:
            lesson_ids = [lesson.id for lesson in module.lessons]
            count = sum(1 for lesson_id in lesson_ids if lesson_id in completed)
            progress.module_progress[module.id] = round((count / len(lesson_ids)) * 100, 2) if lesson_ids else 0.0
        progress.overall_progress_percent = round((len(completed) / path.total_lessons) * 100, 2) if path.total_lessons else 0.0
        if progress.overall_progress_percent >= 100:
            progress.status = "COMPLETED"
            progress.completed_at = progress.completed_at or datetime.now(timezone.utc)
        elif completed:
            progress.status = "IN_PROGRESS"
        else:
            progress.status = "NOT_STARTED"
        return progress

    def find_lesson(self, path: ProjectLearningPath, lesson_id: str) -> Optional[ProjectLesson]:
        for module in path.modules:
            for lesson in module.lessons:
                if lesson.id == lesson_id:
                    return lesson
        return None

    def compatible(self, path: ProjectLearningPath, analysis: CandidateProjectAnalysis) -> bool:
        return (
            path.learning_version == LEARNING_VERSION
            and path.analysis_id == (analysis.id or "")
            and path.analysis_version == analysis.analysis_version
            and path.source_fingerprint == analysis.source_fingerprint
        )

    async def _evaluate_question(self, question: LessonQuestion, answer: LessonAnswerSubmission, use_ai: bool) -> LessonQuestionResult:
        if question.question_type in {"single-choice", "true/false"}:
            submitted = self._norm(str(answer.answer))
            correct = {self._norm(item) for item in question.correct_answers}
            ok = submitted in correct
            return LessonQuestionResult(question_id=question.id, correct=ok, score=100.0 if ok else 0.0, feedback=question.explanation, review_section=question.review_section)
        if question.question_type == "multiple-choice":
            submitted_items = answer.answer if isinstance(answer.answer, list) else [answer.answer]
            submitted = {self._norm(str(item)) for item in submitted_items}
            correct = {self._norm(item) for item in question.correct_answers}
            ok = submitted == correct
            partial = len(submitted & correct) / len(correct) if correct else 0
            return LessonQuestionResult(question_id=question.id, correct=ok, score=100.0 if ok else round(partial * 70, 2), feedback=question.explanation, review_section=question.review_section)

        text = self._norm(str(answer.answer))
        matched = [keyword for keyword in question.expected_keywords if self._norm(keyword) in text]
        required = max(1, min(2, len(question.expected_keywords)))
        ok = len(matched) >= required
        score = 100.0 if ok else round((len(matched) / required) * 70, 2)
        feedback = question.explanation
        if not ok and use_ai:
            ai_feedback = await self._try_short_answer_feedback(question, str(answer.answer))
            if ai_feedback:
                feedback = ai_feedback
        return LessonQuestionResult(question_id=question.id, correct=ok, score=score, feedback=feedback, review_section=question.review_section)

    async def _try_ai_enhancement(self, path: ProjectLearningPath, analysis: CandidateProjectAnalysis) -> Optional[ProjectLearningPath]:
        packet = {
            "project_type": analysis.project_type,
            "summary": analysis.project_summary,
            "technologies": [tech.model_dump() for tech in analysis.technologies[:30]],
            "components": [component.model_dump() for component in analysis.architecture_components[:12]],
            "flows": [flow.model_dump() for flow in analysis.feature_flows[:10]],
            "lessons": [
                {"id": lesson.id, "title": lesson.title, "objective": lesson.objective}
                for module in path.modules
                for lesson in module.lessons
            ],
        }
        prompt = (
            "Improve concise guided-learning lesson text using only this analysis evidence. "
            "Do not add technologies, APIs, files, features, secrets, source code, IDs, paths outside relative evidence, or unsupported claims. "
            f"Evidence:\n{json.dumps(packet, ensure_ascii=True)[:40000]}"
        )
        try:
            enhancement = await LLMService.generate_structured(prompt, response_model=LearningAIEnhancement)
        except Exception as exc:
            logger.warning("AI learning enhancement unavailable: %s", exc)
            return None

        updates = {update.lesson_id: update for update in enhancement.updates}
        for module in path.modules:
            for lesson in module.lessons:
                update = updates.get(lesson.id)
                if not update:
                    continue
                if update.objective:
                    lesson.objective = update.objective[:500]
                for section in lesson.sections:
                    if section.title == "Simple Explanation" and update.simple_explanation:
                        section.body = update.simple_explanation[:1600]
                    if section.title == "Real-World Analogy" and update.analogy:
                        section.body = update.analogy[:1000]
                    if section.title == "Quick Recap" and update.recap:
                        section.takeaways = update.recap[:5]
                if update.interview_takeaways:
                    lesson.interview_takeaways = update.interview_takeaways[:5]
        return path

    async def _try_short_answer_feedback(self, question: LessonQuestion, answer: str) -> Optional[str]:
        prompt = (
            "Give one constructive sentence of feedback for this short-answer knowledge check. "
            "Use only the expected concepts and do not reveal hidden project details.\n"
            f"Question: {question.prompt}\nExpected concepts: {question.expected_keywords}\nAnswer: {answer[:800]}"
        )
        try:
            return (await LLMService.generate(prompt))[:500]
        except Exception as exc:
            logger.warning("AI short-answer feedback unavailable: %s", exc)
            return None

    def _build_lesson(self, lesson_id: str, module_id: str, order: int, title: str, objective: str, focus: str, analysis: CandidateProjectAnalysis, important_files: List[str], technologies: List[str], feature_flows: List[str]) -> ProjectLesson:
        files = [item for item in analysis.important_files if item.get("relative_path") in set(important_files)][:8]
        flow_steps = self._flow_steps(analysis, feature_flows, focus)
        summary = analysis.ai_narrative.overview if analysis.ai_narrative else analysis.project_summary
        sections = [
            LessonSection(title="Why This Matters", body=self._why_it_matters(title, analysis), takeaways=[]),
            LessonSection(title="Simple Explanation", body=self._simple_explanation(title, focus, analysis, technologies, feature_flows, summary)),
            LessonSection(title="Visual Flow", body="Follow this evidence-supported flow for the lesson concept.", flow_steps=flow_steps),
            LessonSection(title="Important Files", body="These relative paths appear important for this lesson. Full source code is intentionally not shown."),
            LessonSection(title="Real-World Analogy", body=self._analogy(focus)),
            LessonSection(title="Interview View", body=self._interview_view(title, analysis), takeaways=self._interview_takeaways(analysis, technologies, feature_flows)),
            LessonSection(title="Quick Recap", body="Keep these points ready before moving on.", takeaways=self._recap(title, analysis, technologies, feature_flows)),
        ]
        return ProjectLesson(
            id=lesson_id,
            module_id=module_id,
            order=order,
            title=title,
            objective=objective,
            estimated_minutes=8 if focus != "interview-summary" else 10,
            difficulty="Beginner" if order <= 4 else "Intermediate",
            sections=sections,
            important_files=files,
            technologies=technologies,
            feature_flows=feature_flows,
            interview_takeaways=self._interview_takeaways(analysis, technologies, feature_flows),
            knowledge_check=self._knowledge_check(lesson_id, title, analysis, technologies, feature_flows),
            fallback_content_used=True,
        )

    def _knowledge_check(self, lesson_id: str, title: str, analysis: CandidateProjectAnalysis, technologies: List[str], feature_flows: List[str]) -> LessonKnowledgeCheck:
        questions = [
            LessonQuestion(
                id=f"{lesson_id}-q1",
                question_type="single-choice",
                prompt="Which statement best matches this lesson's purpose?",
                options=[
                    "It explains evidence found in this project analysis.",
                    "It installs and runs the uploaded project.",
                    "It replaces the project's architecture.",
                ],
                correct_answers=["It explains evidence found in this project analysis."],
                explanation="Guided learning is based on stored analysis evidence and does not execute or modify the uploaded project.",
                review_section="Why This Matters",
            )
        ]
        if feature_flows:
            questions.append(LessonQuestion(
                id=f"{lesson_id}-q2",
                question_type="true/false",
                prompt="This lesson is based on a feature flow detected in the stored analysis.",
                options=["True", "False"],
                correct_answers=["True"],
                explanation="Feature-flow lessons are created only from detected analysis flows.",
                review_section="Visual Flow",
            ))
        elif technologies:
            questions.append(LessonQuestion(
                id=f"{lesson_id}-q2",
                question_type="multiple-choice",
                prompt="Which technologies are directly relevant to this lesson?",
                options=self._unique(technologies[:3] + ["Unsupported technology"]),
                correct_answers=technologies[:3],
                explanation="Only technologies detected in the stored project analysis are treated as relevant.",
                review_section="Simple Explanation",
            ))
        else:
            questions.append(LessonQuestion(
                id=f"{lesson_id}-q2",
                question_type="short-answer",
                prompt=f"In one or two sentences, explain why '{title}' matters in this project.",
                expected_keywords=["project", "evidence"],
                explanation="A good answer connects the lesson topic back to the analysed project evidence.",
                review_section="Quick Recap",
            ))
        return LessonKnowledgeCheck(questions=questions[:5])

    def _ensure_minimum_lessons(self, modules: List[ProjectLearningModule], analysis: CandidateProjectAnalysis) -> List[ProjectLearningModule]:
        if not modules:
            modules.append(ProjectLearningModule(id="project-foundation", order=1, title="Project Foundation", description="Core orientation lessons.", lessons=[]))
        while sum(len(module.lessons) for module in modules) < 5 and len(modules[0].lessons) < 5:
            index = len(modules[0].lessons) + 1
            lesson_id = f"{modules[0].id}-{index}"
            modules[0].lessons.append(self._build_lesson(
                lesson_id=lesson_id,
                module_id=modules[0].id,
                order=sum(len(module.lessons) for module in modules) + 1,
                title=f"Project Evidence Lesson {index}",
                objective="Review another part of the available analysis evidence.",
                focus="foundation",
                analysis=analysis,
                important_files=[item["relative_path"] for item in analysis.important_files[:5]],
                technologies=self._all_tech_names(analysis)[:5],
                feature_flows=[],
            ))
        return modules

    def _flow_steps(self, analysis: CandidateProjectAnalysis, flow_names: List[str], focus: str) -> List[str]:
        for flow in analysis.feature_flows:
            if flow.name in flow_names:
                return flow.steps[:8]
        if focus in {"api-routes", "frontend-api"} and analysis.api_endpoints:
            return ["User or client initiates a request", "Frontend/client sends HTTP request", "Backend route handles the request", "Application returns a response"]
        if analysis.entry_points:
            return ["Runtime starts from a detected entry point", "Application initializes detected components", "User or system interacts with the project"]
        return ["Read the project summary", "Review detected files and technologies", "Connect the evidence to an interview explanation"]

    def _why_it_matters(self, title: str, analysis: CandidateProjectAnalysis) -> str:
        return f"{title} matters because {analysis.project_name} was analysed as a {analysis.project_type}. Understanding this part helps you explain the project using evidence instead of guesses."

    def _simple_explanation(self, title: str, focus: str, analysis: CandidateProjectAnalysis, technologies: List[str], flows: List[str], summary: str) -> str:
        tech_text = ", ".join(technologies) if technologies else "the detected project structure"
        flow_text = ", ".join(flows) if flows else "the available analysis evidence"
        return f"In this project, {title.lower()} is connected to {tech_text}. The stored analysis says: {summary} This lesson focuses on {flow_text} and avoids unsupported details."

    def _analogy(self, focus: str) -> str:
        analogies = {
            "api-routes": "Think of API routes as a front desk: each route receives a specific request and directs it to the right work.",
            "database": "Think of the database layer as the filing system where durable project information is saved and retrieved.",
            "frontend-api": "Think of frontend API communication as a service counter: the interface asks for something, and the backend returns the result.",
            "architecture": "Think of architecture as a building map: it shows the main rooms and how people move between them.",
            "auth": "Think of authentication as an access checkpoint that decides who is allowed to continue.",
        }
        return analogies.get(focus, "Think of this lesson as a guided map: it points to the project evidence that helps you explain what is happening.")

    def _interview_view(self, title: str, analysis: CandidateProjectAnalysis) -> str:
        return f"An interviewer may ask how {title.lower()} fits into the project. Mention the detected project type, relevant technologies, important relative files, and any uncertainty shown by the analysis."

    def _interview_takeaways(self, analysis: CandidateProjectAnalysis, technologies: List[str], flows: List[str]) -> List[str]:
        takeaways = []
        if technologies:
            takeaways.append(f"Mention detected technologies: {', '.join(technologies[:5])}.")
        if flows:
            takeaways.append(f"Use the detected flow as your explanation backbone: {flows[0]}.")
        if analysis.api_endpoints:
            takeaways.append(f"The analysis found {len(analysis.api_endpoints)} API endpoint(s); describe their role without reading full source.")
        takeaways.append("Use phrases like 'the analysis suggests' when confidence is not absolute.")
        return takeaways[:5]

    def _recap(self, title: str, analysis: CandidateProjectAnalysis, technologies: List[str], flows: List[str]) -> List[str]:
        recap = [f"{title} is grounded in this project's stored analysis.", f"Project type: {analysis.project_type}."]
        if technologies:
            recap.append(f"Relevant technologies: {', '.join(technologies[:4])}.")
        if flows:
            recap.append(f"Relevant flow: {flows[0]}.")
        recap.append("No full source code or secret values are required to learn this lesson.")
        return recap[:5]

    def _files_by_categories(self, analysis: CandidateProjectAnalysis, categories: Set[str]) -> List[str]:
        return [item["relative_path"] for item in analysis.important_files if item.get("category") in categories]

    def _component_files(self, components: List[ArchitectureComponent]) -> List[str]:
        return self._unique([path for component in components for path in component.evidence_paths])[:10]

    def _components(self, analysis: CandidateProjectAnalysis, categories: Set[str]) -> List[ArchitectureComponent]:
        return [component for component in analysis.architecture_components if component.category in categories]

    def _tech_names(self, analysis: CandidateProjectAnalysis, category: str) -> List[str]:
        return self._unique([tech.name for tech in analysis.technologies if tech.category == category])

    def _all_tech_names(self, analysis: CandidateProjectAnalysis) -> List[str]:
        return self._unique([tech.name for tech in analysis.technologies])

    def _lesson_ids(self, path: ProjectLearningPath) -> List[str]:
        return [lesson.id for module in path.modules for lesson in module.lessons]

    def _unique(self, items: List[str]) -> List[str]:
        seen = set()
        result = []
        for item in items:
            if item and item not in seen:
                seen.add(item)
                result.append(item)
        return result

    def _slug(self, value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "module"

    def _norm(self, value: str) -> str:
        return re.sub(r"\s+", " ", value.strip().lower())
