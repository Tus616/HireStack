import json
import logging
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean
from typing import Dict, List, Optional

from pydantic import BaseModel

from backend.config import settings
from backend.models import (
    CandidateProject,
    CandidateProjectAnalysis,
    GeneralInterviewSession,
    InterviewPerformanceActivity,
    InterviewPerformanceAiSummary,
    InterviewPerformanceCategory,
    InterviewPerformanceComparison,
    InterviewPerformanceDashboard,
    InterviewPerformanceFilter,
    InterviewPerformanceLearningConnection,
    InterviewPerformanceOverview,
    InterviewPerformanceProject,
    InterviewPerformanceReadiness,
    InterviewPerformanceRecentSession,
    InterviewPerformanceRecommendation,
    InterviewPerformanceRecurringMistake,
    InterviewPerformanceStrength,
    InterviewPerformanceTrendPoint,
    InterviewPerformanceWeakArea,
    ProjectInterviewSession,
    ProjectLearningPath,
    ProjectLearningProgress,
)
from backend.services.llm import LLMService

logger = logging.getLogger(__name__)

PERFORMANCE_AI_RULES = (
    "Summarize interview-practice analytics using only supplied aggregate metrics. "
    "Do not invent scores, sessions, strengths, weaknesses, hiring outcomes, or probabilities. "
    "Do not request, reveal, or infer secrets, raw answers, resume private data, prompts, or rubrics."
)

MISTAKE_PATTERNS = [
    ("Missing trade-off explanation", ["trade-off", "tradeoff", "trade off", "because", "why"]),
    ("Generic answers without project evidence", ["project-specific", "file", "route", "evidence"]),
    ("Incomplete STAR result", ["result", "impact", "outcome"]),
    ("Weak failure-handling discussion", ["failure", "error", "edge", "handling"]),
    ("Unclear communication", ["clarity", "clear", "specific", "concise"]),
    ("Weak resume contribution explanation", ["contribution", "personal", "specific"]),
    ("Weak API or data-flow explanation", ["api", "data", "flow", "request", "response"]),
    ("Weak database reasoning", ["database", "dbms", "index", "query", "transaction"]),
]

LESSON_KEYWORDS = {
    "PROJECT_KNOWLEDGE": ["overview", "architecture", "project"],
    "ARCHITECTURE": ["architecture", "component", "flow"],
    "API_AND_DATA_FLOW": ["api", "flow", "route", "feature"],
    "DATABASE": ["database", "data", "mongo", "db"],
    "AUTHENTICATION": ["auth", "authentication", "authorization", "security"],
    "SECURITY": ["security", "auth"],
    "SCALABILITY": ["scale", "performance"],
    "DEPLOYMENT": ["deploy", "infrastructure"],
    "TRADE_OFF_REASONING": ["trade", "decision"],
}


class AiPerformanceSummary(BaseModel):
    summary: str = ""


class NormalizedSession:
    def __init__(self, session_id, session_type, interview_type, status, date, difficulty, score=None, project_id=None, project_name=None, role=None, categories=None, topics=None, strengths=None, weak_areas=None, mistakes=None, route=""):
        self.session_id = session_id
        self.session_type = session_type
        self.interview_type = interview_type
        self.status = status
        self.date = date
        self.difficulty = difficulty
        self.score = score
        self.project_id = project_id
        self.project_name = project_name
        self.role = role
        self.categories = categories or {}
        self.topics = topics or {}
        self.strengths = strengths or []
        self.weak_areas = weak_areas or []
        self.mistakes = mistakes or []
        self.route = route


class InterviewPerformanceService:
    def build_dashboard(
        self,
        owner_session_id: str,
        project_sessions: List[ProjectInterviewSession],
        general_sessions: List[GeneralInterviewSession],
        projects: List[CandidateProject],
        learning_paths: List[ProjectLearningPath],
        learning_progress: List[ProjectLearningProgress],
        analyses: List[CandidateProjectAnalysis],
        range_value: str = "ALL_TIME",
    ) -> InterviewPerformanceDashboard:
        filters = self._filter(range_value)
        project_lookup = {project.id: project for project in projects if project.id}
        normalized = self._normalize_project_sessions(project_sessions, project_lookup) + self._normalize_general_sessions(general_sessions)
        in_range = [item for item in normalized if self._in_range(item.date, filters)]
        completed = [item for item in in_range if item.status == "COMPLETED" and item.score is not None]
        active = [item for item in in_range if item.status == "IN_PROGRESS"]
        abandoned = [item for item in in_range if item.status == "ABANDONED"]
        failed = [item for item in in_range if item.status == "FAILED"]

        overview = self._overview(in_range, completed, active, abandoned, failed)
        trend = self._trend(completed)
        categories = self._category_breakdown(completed, "categories")
        topics = self._category_breakdown(completed, "topics")
        type_breakdown = self._breakdown(completed, lambda item: item.interview_type)
        difficulty_breakdown = self._breakdown(completed, lambda item: item.difficulty)
        strengths = self._strengths(categories, completed)
        learning_connections = self._learning_connections(completed, projects, learning_paths, learning_progress)
        weak_areas = self._weak_areas(categories, completed, learning_connections)
        mistakes = self._recurring_mistakes(completed)
        comparison = self._comparison(completed)
        project_perf = self._project_performance(completed, projects, learning_progress)
        recommendations = self._recommendations(completed, active, weak_areas, learning_connections, overview)
        readiness = self._readiness(completed, categories)
        recent = self._recent(in_range)
        activity = self._activity(completed, active, abandoned)
        summary = self._deterministic_summary(overview, readiness, weak_areas, recommendations)

        return InterviewPerformanceDashboard(
            filters=filters,
            overview=overview,
            readiness=readiness,
            score_trend=trend,
            category_breakdown=categories,
            topic_breakdown=topics,
            interview_type_breakdown=type_breakdown,
            difficulty_breakdown=difficulty_breakdown,
            strengths=strengths,
            weak_areas=weak_areas,
            recurring_mistakes=mistakes,
            recommended_actions=recommendations,
            recent_sessions=recent,
            project_vs_general_comparison=comparison,
            project_performance=project_perf,
            learning_connections=learning_connections,
            activity=activity,
            ai_summary=summary,
        )

    async def add_ai_summary(self, dashboard: InterviewPerformanceDashboard) -> InterviewPerformanceDashboard:
        packet = {
            "completed_sessions": dashboard.overview.completed_sessions,
            "average_score": dashboard.overview.average_score,
            "readiness": dashboard.readiness.model_dump(),
            "strengths": [item.model_dump() for item in dashboard.strengths[:5]],
            "weak_areas": [item.model_dump(exclude={"related_lessons"}) for item in dashboard.weak_areas[:5]],
            "recurring_mistakes": [item.model_dump() for item in dashboard.recurring_mistakes[:5]],
            "recommendations": [item.model_dump() for item in dashboard.recommended_actions[:5]],
        }
        try:
            ai = await LLMService.generate_structured(
                f"{PERFORMANCE_AI_RULES}\n{json.dumps(packet, ensure_ascii=True)[:10000]}",
                response_model=AiPerformanceSummary,
            )
            dashboard.ai_summary = InterviewPerformanceAiSummary(
                summary=ai.summary[:1000] or dashboard.ai_summary.summary,
                generated_with_ai=True,
                provider=self._provider_label(),
            )
        except Exception as exc:
            logger.warning("AI interview performance summary unavailable; deterministic summary used: %s", exc.__class__.__name__)
        return dashboard

    def _normalize_project_sessions(self, sessions, project_lookup):
        normalized = []
        for session in sessions:
            score = session.final_report.overall_score if session.final_report else None
            breakdown = session.final_report.score_breakdown if session.final_report else session.score_breakdown
            categories = {}
            if breakdown:
                # Project interview mapping: keep only dimensions that actually exist in stored report data.
                categories = self._scores({
                    "OVERALL": breakdown.overall_score,
                    "TECHNICAL_CORRECTNESS": breakdown.technical_correctness,
                    "PROJECT_KNOWLEDGE": breakdown.project_specific_grounding,
                    "ARCHITECTURE": breakdown.architecture_flow_understanding,
                    "TRADE_OFF_REASONING": breakdown.tradeoff_reasoning,
                    "COMMUNICATION": breakdown.communication_clarity,
                    "CLARITY": breakdown.communication_clarity,
                    "COMPLETENESS": breakdown.completeness,
                })
            topics = Counter()
            for turn in session.turns:
                if turn.evaluation:
                    topics[turn.question.question_type] += turn.evaluation.overall_score
            topic_scores = self._turn_topic_scores(session.turns, lambda turn: turn.question.question_type)
            project = project_lookup.get(session.project_id)
            normalized.append(NormalizedSession(
                session_id=session.id or "",
                session_type="PROJECT",
                interview_type="Project-Based",
                status=session.status,
                date=session.completed_at or session.updated_at or session.created_at,
                difficulty=session.config.difficulty,
                score=score,
                project_id=session.project_id,
                project_name=project.name if project else "Deleted Project",
                categories=categories,
                topics=topic_scores,
                strengths=session.final_report.strongest_areas if session.final_report else [],
                weak_areas=session.final_report.weak_areas + session.final_report.missed_concepts if session.final_report else [],
                mistakes=session.final_report.recurring_inaccuracies if session.final_report else [],
                route=f"/candidate/projects/{session.project_id}/interviews/{session.id}",
            ))
        return normalized

    def _normalize_general_sessions(self, sessions):
        normalized = []
        for session in sessions:
            score = session.final_report.overall_score if session.final_report else None
            breakdown = session.final_report.score_breakdown if session.final_report else session.score_breakdown
            categories = {}
            if breakdown:
                # General interview mapping: unavailable dimensions are ignored, never treated as zero.
                categories = self._scores({
                    "OVERALL": breakdown.overall_score,
                    "TECHNICAL_CORRECTNESS": breakdown.technical_score,
                    "COMMUNICATION": breakdown.communication_score,
                    "CLARITY": breakdown.clarity_score,
                    "PRACTICAL_UNDERSTANDING": breakdown.practical_understanding_score,
                    "BEHAVIOURAL_STAR": breakdown.behavioural_star_score,
                    "HR_RESPONSE_QUALITY": breakdown.hr_response_quality_score,
                    "RESUME_EXPLANATION": breakdown.resume_explanation_score,
                    "ROLE_SPECIFIC": breakdown.interview_type_score if session.config.interview_type == "ROLE_SPECIFIC" else None,
                    "CORE_CS": breakdown.interview_type_score if session.config.interview_type == "CORE_CS" else None,
                })
            normalized.append(NormalizedSession(
                session_id=session.id or "",
                session_type="GENERAL",
                interview_type=session.config.interview_type,
                status=session.status,
                date=session.completed_at or session.updated_at or session.created_at,
                difficulty=session.config.difficulty,
                score=score,
                role=session.config.role,
                categories=categories,
                topics=self._turn_topic_scores(session.turns, lambda turn: turn.question.topic or turn.question.category),
                strengths=session.final_report.strongest_areas if session.final_report else [],
                weak_areas=session.final_report.weak_areas + session.final_report.missed_concepts if session.final_report else [],
                mistakes=session.final_report.recurring_mistakes if session.final_report else [],
                route=f"/candidate/interviews/mock/{session.id}",
            ))
        return normalized

    def _filter(self, range_value):
        if range_value not in {"ALL_TIME", "LAST_7_DAYS", "LAST_30_DAYS", "LAST_90_DAYS"}:
            raise ValueError("Invalid performance range.")
        days = {"LAST_7_DAYS": 7, "LAST_30_DAYS": 30, "LAST_90_DAYS": 90}.get(range_value)
        return InterviewPerformanceFilter(
            range=range_value,
            started_at=datetime.now(timezone.utc) - timedelta(days=days) if days else None,
            ended_at=datetime.now(timezone.utc),
        )

    def _in_range(self, value, filters):
        if not filters.started_at:
            return True
        return value and value >= filters.started_at

    def _overview(self, sessions, completed, active, abandoned, failed):
        scores = [item.score for item in completed if item.score is not None]
        ordered = sorted(completed, key=lambda item: item.date)
        latest = ordered[-1].score if ordered else None
        prev = ordered[-2].score if len(ordered) >= 2 else None
        return InterviewPerformanceOverview(
            total_sessions=len(sessions),
            completed_sessions=len(completed),
            active_sessions=len(active),
            abandoned_sessions=len(abandoned),
            failed_sessions=len(failed),
            project_interview_count=len([item for item in completed if item.session_type == "PROJECT"]),
            general_interview_count=len([item for item in completed if item.session_type == "GENERAL"]),
            average_score=self._avg(scores),
            latest_score=self._round(latest),
            best_score=self._round(max(scores)) if scores else None,
            lowest_score=self._round(min(scores)) if scores else None,
            score_change=self._round(latest - prev) if latest is not None and prev is not None else None,
        )

    def _trend(self, completed):
        return [
            InterviewPerformanceTrendPoint(
                session_id=item.session_id,
                date=item.date,
                session_type=item.session_type,
                interview_type=item.interview_type,
                project_id=item.project_id,
                project_name=item.project_name,
                role=item.role,
                difficulty=item.difficulty,
                score=self._round(item.score),
            )
            for item in sorted(completed, key=lambda item: item.date)
        ]

    def _category_breakdown(self, completed, attr):
        buckets = defaultdict(list)
        for item in completed:
            for name, score in getattr(item, attr).items():
                if score is not None:
                    buckets[str(name)].append(score)
        rows = [
            InterviewPerformanceCategory(
                name=name,
                average_score=self._avg(scores),
                contributing_sessions=len(scores),
                confidence=self._confidence(len(scores)),
            )
            for name, scores in buckets.items()
        ]
        return sorted(rows, key=lambda row: row.average_score)

    def _breakdown(self, completed, key_fn):
        buckets = defaultdict(list)
        for item in completed:
            if item.score is not None:
                buckets[key_fn(item)].append(item.score)
        return sorted([
            InterviewPerformanceCategory(
                name=str(name),
                average_score=self._avg(scores),
                contributing_sessions=len(scores),
                confidence=self._confidence(len(scores)),
            )
            for name, scores in buckets.items()
        ], key=lambda row: row.name)

    def _strengths(self, categories, completed):
        result = []
        for category in sorted(categories, key=lambda item: item.average_score, reverse=True):
            if category.average_score >= 78:
                result.append(InterviewPerformanceStrength(
                    name=category.name,
                    score=category.average_score,
                    supporting_session_count=category.contributing_sessions,
                    evidence_summary=f"Supported by {category.contributing_sessions} completed session(s).",
                    confidence=category.confidence,
                    reason="Average score is strong across available completed practice data.",
                ))
            if len(result) >= 5:
                break
        if not result and completed:
            best = max(completed, key=lambda item: item.score or 0)
            result.append(InterviewPerformanceStrength(
                name=best.interview_type,
                score=self._round(best.score),
                supporting_session_count=1,
                evidence_summary="Based on the best completed interview in the selected range.",
                confidence="LOW",
                reason="Single-session signal only; complete more sessions for confidence.",
            ))
        return result

    def _weak_areas(self, categories, completed, learning_connections):
        lesson_by_reason = defaultdict(list)
        for connection in learning_connections:
            lesson_by_reason[connection.reason].append(connection.model_dump())
        weak = []
        for category in categories:
            if category.average_score < 68:
                weak.append(InterviewPerformanceWeakArea(
                    topic=category.name,
                    average_score=category.average_score,
                    occurrence_count=category.contributing_sessions,
                    supporting_sessions=category.contributing_sessions,
                    recurring_issue_summary=f"{category.name} averaged {category.average_score}% across completed practice data.",
                    confidence=category.confidence,
                    recommended_action=self._recommended_action_for(category.name),
                    related_lessons=lesson_by_reason.get(category.name, [])[:3],
                    suggested_mentor_question=self._mentor_question_for(category.name, completed),
                    mentor_project_id=self._mentor_project_for(completed),
                    suggested_interview_type=self._interview_type_for(category.name),
                ))
            if len(weak) >= 5:
                break
        return weak

    def _recurring_mistakes(self, completed):
        counter = Counter()
        for item in completed:
            for text in item.mistakes + item.weak_areas:
                counter[self._normalize_mistake(text)] += 1
        return [
            InterviewPerformanceRecurringMistake(
                label=label,
                occurrence_count=count,
                explanation=f"This theme appeared {count} time(s) in completed interview feedback.",
                recommended_practice_action=self._mistake_action(label),
            )
            for label, count in counter.most_common(8)
        ]

    def _comparison(self, completed):
        project = [item for item in completed if item.session_type == "PROJECT"]
        general = [item for item in completed if item.session_type == "GENERAL"]
        return InterviewPerformanceComparison(
            project_completed_count=len(project),
            project_average_score=self._avg([item.score for item in project if item.score is not None]),
            project_latest_score=self._latest(project),
            project_strongest_area=self._best_area(project),
            project_weakest_area=self._weak_area(project),
            general_completed_count=len(general),
            general_average_score=self._avg([item.score for item in general if item.score is not None]),
            general_latest_score=self._latest(general),
            general_strongest_area=self._best_area(general),
            general_weakest_area=self._weak_area(general),
        )

    def _project_performance(self, completed, projects, progress_items):
        project_lookup = {project.id: project for project in projects if project.id}
        progress_lookup = {item.project_id: item for item in progress_items}
        buckets = defaultdict(list)
        for item in completed:
            if item.session_type == "PROJECT" and item.project_id:
                buckets[item.project_id].append(item)
        result = []
        for project_id, items in buckets.items():
            project = project_lookup.get(project_id)
            progress = progress_lookup.get(project_id)
            result.append(InterviewPerformanceProject(
                project_id=project_id,
                project_name=project.name if project else "Deleted Project",
                completed_interview_count=len(items),
                average_score=self._avg([item.score for item in items if item.score is not None]),
                latest_score=self._latest(items),
                strongest_area=self._best_area(items),
                weak_area=self._weak_area(items),
                learning_progress_percent=self._round(progress.overall_progress_percent) if progress else None,
                actions={
                    "open_project": f"/candidate/projects/{project_id}",
                    "continue_learning": f"/candidate/projects/{project_id}/learn",
                    "ask_mentor": f"/candidate/projects/{project_id}/mentor",
                    "start_project_interview": f"/candidate/projects/{project_id}/interview",
                    "view_project_interviews": f"/candidate/projects/{project_id}/interviews",
                },
            ))
        return sorted(result, key=lambda item: item.average_score or 0, reverse=True)

    def _learning_connections(self, completed, projects, learning_paths, progress_items):
        project_names = {project.id: project.name for project in projects if project.id}
        progress_lookup = {item.learning_path_id: item for item in progress_items}
        weak_categories = {category for item in completed if item.session_type == "PROJECT" for category, score in item.categories.items() if score < 70}
        result = []
        for path in learning_paths:
            progress = progress_lookup.get(path.id or "")
            for module in path.modules:
                for lesson in module.lessons:
                    lesson_text = f"{lesson.title} {lesson.objective}".lower()
                    for category in weak_categories:
                        if any(keyword in lesson_text for keyword in LESSON_KEYWORDS.get(category, [])):
                            result.append(InterviewPerformanceLearningConnection(
                                project_id=path.project_id,
                                project_name=project_names.get(path.project_id, "Deleted Project"),
                                lesson_id=lesson.id,
                                lesson_title=lesson.title,
                                completion_state="COMPLETED" if progress and lesson.id in progress.completed_lesson_ids else "AVAILABLE",
                                score=progress.lesson_scores.get(lesson.id) if progress else None,
                                reason=category,
                                route=f"/candidate/projects/{path.project_id}/learn/{lesson.id}",
                            ))
                            break
        return result[:8]

    def _recommendations(self, completed, active, weak_areas, learning_connections, overview):
        recs = []
        if not completed:
            recs.extend([
                InterviewPerformanceRecommendation(title="Start a General Mock Interview", reason="Complete an interview to unlock performance insights.", priority="HIGH", action_type="START_GENERAL_INTERVIEW", route="/candidate/interviews/mock", expected_benefit="Creates your first real performance data point."),
                InterviewPerformanceRecommendation(title="Open My Projects", reason="Project interviews become available after project analysis.", priority="MEDIUM", action_type="START_PROJECT_INTERVIEW", route="/candidate/projects", expected_benefit="Practise explaining your own project evidence."),
            ])
            return recs
        for connection in learning_connections[:3]:
            recs.append(InterviewPerformanceRecommendation(title=f"Review {connection.lesson_title}", reason=connection.reason, priority="HIGH", action_type="REVIEW_LESSON", route=connection.route, metadata={"project_id": connection.project_id, "lesson_id": connection.lesson_id}, expected_benefit="Connects interview weak areas to existing guided learning."))
        for weak in weak_areas[:3]:
            recs.append(InterviewPerformanceRecommendation(title=f"Practise {weak.topic}", reason=weak.recurring_issue_summary, priority="HIGH" if (weak.average_score or 100) < 60 else "MEDIUM", action_type="START_GENERAL_INTERVIEW", route="/candidate/interviews/mock", metadata={"interview_type": weak.suggested_interview_type}, expected_benefit="Targets a recurring preparation gap."))
            if weak.suggested_mentor_question and weak.mentor_project_id:
                recs.append(InterviewPerformanceRecommendation(title="Ask AI Project Mentor", reason=f"Use mentor support for {weak.topic}.", priority="MEDIUM", action_type="ASK_MENTOR", route=f"/candidate/projects/{weak.mentor_project_id}/mentor", metadata={"question": weak.suggested_mentor_question}, expected_benefit="Grounds project weaknesses in analysed project evidence."))
        if overview.score_change is not None and overview.score_change > 8:
            recs.append(InterviewPerformanceRecommendation(title="Try a harder interview only if the next one also goes well", reason="Recent score improved, but difficulty should increase gradually.", priority="LOW", action_type="START_GENERAL_INTERVIEW", route="/candidate/interviews/mock", expected_benefit="Builds confidence without overreacting to one score."))
        for item in active[:2]:
            recs.append(InterviewPerformanceRecommendation(title=f"Continue {item.interview_type} interview", reason="Active sessions do not count toward readiness until completed.", priority="MEDIUM", action_type="CONTINUE_INTERVIEW", route=item.route, expected_benefit="Completes an existing practice attempt."))
        return recs[:8]

    def _readiness(self, completed, categories):
        if not completed:
            return InterviewPerformanceReadiness()
        scores = [item.score for item in completed if item.score is not None]
        avg_score = self._avg(scores) or 0
        consistency = self._consistency(scores)
        communication = self._category_score(categories, "COMMUNICATION") or self._category_score(categories, "CLARITY") or avg_score
        technical = self._category_score(categories, "TECHNICAL_CORRECTNESS") or self._category_score(categories, "PROJECT_KNOWLEDGE") or avg_score
        weak_coverage = max(0, min(100, 100 - len([cat for cat in categories if cat.average_score < 60]) * 12))
        recent = 100 if completed and max(item.date for item in completed) >= datetime.now(timezone.utc) - timedelta(days=30) else 60
        # Readiness formula: 40% overall, 15% consistency, 15% communication/clarity,
        # 15% technical/project grounding, 10% weak-area coverage, 5% recent practice.
        readiness = avg_score * 0.40 + (consistency or avg_score) * 0.15 + communication * 0.15 + technical * 0.15 + weak_coverage * 0.10 + recent * 0.05
        readiness = max(0, min(100, self._round(readiness)))
        level = "FOUNDATION" if readiness < 50 else "DEVELOPING" if readiness < 65 else "INTERVIEW_READY" if readiness < 80 else "STRONG"
        confidence = "LOW" if len(completed) == 1 else "MEDIUM" if len(completed) < 4 else "HIGH"
        return InterviewPerformanceReadiness(
            score=readiness,
            level=level,
            confidence=confidence,
            explanation=f"Based on {len(completed)} completed practice interview(s).",
            consistency_score=self._round(consistency) if consistency is not None else None,
        )

    def _recent(self, sessions):
        ordered = sorted(sessions, key=lambda item: item.date, reverse=True)[:10]
        return [
            InterviewPerformanceRecentSession(
                session_id=item.session_id,
                session_type=item.session_type,
                interview_type=item.interview_type,
                title=item.project_name or item.role or item.interview_type,
                difficulty=item.difficulty,
                status=item.status,
                score=self._round(item.score) if item.score is not None else None,
                date=item.date,
                route=item.route,
                action_label="Continue" if item.status == "IN_PROGRESS" else "Review",
            )
            for item in ordered
        ]

    def _activity(self, completed, active, abandoned):
        dates = sorted([item.date for item in completed])
        return InterviewPerformanceActivity(
            completed_in_range=len(completed),
            active_in_range=len(active),
            abandoned_in_range=len(abandoned),
            first_completed_at=dates[0] if dates else None,
            latest_completed_at=dates[-1] if dates else None,
        )

    def _deterministic_summary(self, overview, readiness, weak_areas, recommendations):
        if overview.completed_sessions == 0:
            text = "Complete an interview to unlock score trends, readiness guidance, strengths, and weak-area recommendations."
        else:
            weak = weak_areas[0].topic if weak_areas else "consistent practice"
            text = f"Your dashboard is based on {overview.completed_sessions} completed practice interview(s). Focus next on {weak}."
        return InterviewPerformanceAiSummary(summary=text, generated_with_ai=False, provider="deterministic")

    def _turn_topic_scores(self, turns, topic_fn):
        buckets = defaultdict(list)
        for turn in turns:
            if turn.evaluation:
                key = topic_fn(turn)
                if key:
                    buckets[str(key)].append(turn.evaluation.overall_score)
        return {key: self._avg(values) for key, values in buckets.items()}

    def _scores(self, values):
        return {key: self._round(value) for key, value in values.items() if value is not None}

    def _normalize_mistake(self, text):
        lower = (text or "").lower()
        for label, words in MISTAKE_PATTERNS:
            if any(word in lower for word in words):
                return label
        return (text or "General answer improvement").strip()[:80]

    def _mistake_action(self, label):
        if "STAR" in label:
            return "Practise behavioural answers with clear situation, action, and result."
        if "project" in label.lower():
            return "Review project learning and ask the mentor for evidence-grounded explanations."
        if "database" in label.lower():
            return "Practise DBMS and database-design questions."
        return "Answer with a direct point, specific example, and concise reasoning."

    def _recommended_action_for(self, category):
        if category in {"PROJECT_KNOWLEDGE", "ARCHITECTURE", "API_AND_DATA_FLOW", "DATABASE", "SECURITY"}:
            return "Review related project lessons and ask the mentor for an evidence-grounded explanation."
        if category in {"BEHAVIOURAL_STAR"}:
            return "Practise behavioural interviews with STAR-style answers."
        if category in {"HR_RESPONSE_QUALITY"}:
            return "Practise HR interviews with concise, authentic examples."
        if category in {"CORE_CS"}:
            return "Practise a Core CS interview focused on attempted weak topics."
        return "Practise another targeted mock interview and focus on concrete examples."

    def _mentor_question_for(self, category, completed):
        project = next((item for item in completed if item.session_type == "PROJECT" and item.project_id), None)
        if not project:
            return None
        return f"Explain {category.lower().replace('_', ' ')} in this project with evidence."

    def _mentor_project_for(self, completed):
        project = next((item for item in completed if item.session_type == "PROJECT" and item.project_id), None)
        return project.project_id if project else None

    def _interview_type_for(self, category):
        if category in {"BEHAVIOURAL_STAR"}:
            return "BEHAVIOURAL"
        if category in {"HR_RESPONSE_QUALITY"}:
            return "HR"
        if category in {"CORE_CS", "DBMS"}:
            return "CORE_CS"
        if category in {"RESUME_EXPLANATION"}:
            return "RESUME_BASED"
        return "TECHNICAL"

    def _best_area(self, items):
        buckets = defaultdict(list)
        for item in items:
            for key, value in item.categories.items():
                buckets[key].append(value)
        if not buckets:
            return None
        return max(buckets.items(), key=lambda pair: mean(pair[1]))[0]

    def _weak_area(self, items):
        buckets = defaultdict(list)
        for item in items:
            for key, value in item.categories.items():
                buckets[key].append(value)
        if not buckets:
            return None
        return min(buckets.items(), key=lambda pair: mean(pair[1]))[0]

    def _latest(self, items):
        if not items:
            return None
        ordered = sorted(items, key=lambda item: item.date)
        return self._round(ordered[-1].score)

    def _category_score(self, categories, name):
        match = next((item.average_score for item in categories if item.name == name), None)
        return match

    def _consistency(self, scores):
        if len(scores) < 3:
            return None
        avg = mean(scores)
        deviation = mean(abs(score - avg) for score in scores)
        return max(0, min(100, 100 - deviation * 2))

    def _confidence(self, count):
        if count <= 0:
            return "NONE"
        if count == 1:
            return "LOW"
        if count <= 3:
            return "MEDIUM"
        return "HIGH"

    def _avg(self, values):
        values = [value for value in values if value is not None]
        return self._round(sum(values) / len(values)) if values else None

    def _round(self, value):
        return round(float(value), 2) if value is not None else None

    def _provider_label(self):
        if settings.gemini_keys:
            return "gemini"
        if settings.GROQ_API_KEY:
            return "groq"
        return "deterministic"
