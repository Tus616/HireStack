import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from backend.config import settings
from backend.models import (
    ArchitectureDiagramSet,
    CandidateProject,
    CandidateProjectAnalysis,
    ProjectInterviewPracticeQuestion,
    ProjectQuestionCategory,
    ProjectQuestionDifficulty,
    ProjectQuestionEvaluation,
    ProjectQuestionEvidence,
    ProjectQuestionGenerationRequest,
    ProjectQuestionSet,
    ProjectQuestionStyle,
)
from backend.services.llm import LLMService

logger = logging.getLogger(__name__)

SECRET_TERMS = {"secret", "token", "password", "credential", "private key", "service-account", ".env", "api key"}
QUESTION_VERSION = "code-to-interview-v1"

CATEGORY_LABELS = {
    "PROJECT_OVERVIEW": "Project Overview",
    "ARCHITECTURE": "Architecture",
    "FRONTEND": "Frontend",
    "BACKEND": "Backend",
    "APIS": "APIs",
    "DATABASE": "Database",
    "AUTHENTICATION_SECURITY": "Authentication and Security",
    "FEATURE_FLOWS": "Feature Flows",
    "ERROR_HANDLING": "Error Handling",
    "SCALABILITY": "Scalability",
    "TESTING": "Testing",
    "DEBUGGING": "Debugging",
    "DESIGN_DECISIONS": "Design Decisions",
    "DEPLOYMENT_READINESS": "Deployment Readiness",
    "PROJECT_IMPROVEMENTS": "Project Improvements",
}

PRESET_CONFIG = {
    "QUICK_PROJECT_REVISION": {
        "title": "Quick Project Revision",
        "categories": ["PROJECT_OVERVIEW", "ARCHITECTURE", "APIS", "FEATURE_FLOWS", "PROJECT_IMPROVEMENTS"],
        "difficulty": "MEDIUM",
        "style": "CONCEPTUAL",
    },
    "ARCHITECTURE_ROUND": {
        "title": "Architecture Round",
        "categories": ["ARCHITECTURE", "FEATURE_FLOWS", "SCALABILITY", "DESIGN_DECISIONS"],
        "difficulty": "MEDIUM",
        "style": "EXPLAIN_THE_FLOW",
    },
    "BACKEND_DEEP_DIVE": {
        "title": "Backend Deep Dive",
        "categories": ["BACKEND", "APIS", "DATABASE", "ERROR_HANDLING", "DEBUGGING"],
        "difficulty": "HARD",
        "style": "FILE_MODULE_SPECIFIC",
    },
    "SECURITY_AND_AUTHENTICATION": {
        "title": "Security and Authentication",
        "categories": ["AUTHENTICATION_SECURITY", "APIS", "DATABASE", "ERROR_HANDLING"],
        "difficulty": "MEDIUM",
        "style": "SECURITY_QUESTION",
    },
    "FULL_TECHNICAL_ROUND": {
        "title": "Full Technical Round",
        "categories": list(CATEGORY_LABELS.keys()),
        "difficulty": "MEDIUM",
        "style": "CONCEPTUAL",
    },
    "HARD_FOLLOW_UP_ROUND": {
        "title": "Hard Follow-Up Round",
        "categories": ["ARCHITECTURE", "BACKEND", "APIS", "DATABASE", "SCALABILITY", "DEBUGGING"],
        "difficulty": "FOLLOW_UP",
        "style": "TRADE_OFF_QUESTION",
    },
}

QUESTION_TEMPLATES = {
    "PROJECT_OVERVIEW": "How would you explain the purpose and core responsibilities of {area} in this project?",
    "ARCHITECTURE": "Walk me through how {area} fits into the overall architecture.",
    "FRONTEND": "Which frontend files or components support {area}, and what responsibility do they appear to have?",
    "BACKEND": "Where is the backend logic for {area}, and how would you explain its role?",
    "APIS": "Explain the request flow for {area} and the file that defines it.",
    "DATABASE": "How is persistence or data modeling handled around {area}?",
    "AUTHENTICATION_SECURITY": "What security or authentication behavior is supported by {area}, and what evidence shows it?",
    "FEATURE_FLOWS": "Explain the feature flow for {area} from start to finish.",
    "ERROR_HANDLING": "What failure or error-handling scenario should you discuss for {area}?",
    "SCALABILITY": "What scalability trade-off or bottleneck might appear around {area}?",
    "TESTING": "How would you test the behavior represented by {area} using the detected project evidence?",
    "DEBUGGING": "If {area} stopped working, where would you start debugging and why?",
    "DESIGN_DECISIONS": "What design decision can you infer from {area}, and what trade-off would you mention?",
    "DEPLOYMENT_READINESS": "What deployment-readiness concern should you discuss for {area}?",
    "PROJECT_IMPROVEMENTS": "What improvement would you propose for {area} based only on the analyzed evidence?",
}


class AIQuestionPatch(BaseModel):
    id: str
    question_text: str
    difficulty: Optional[str] = None
    style: Optional[str] = None


class AIQuestionPatchSet(BaseModel):
    questions: List[AIQuestionPatch] = Field(default_factory=list)


class AIEvaluation(BaseModel):
    score: float = Field(ge=0, le=100)
    strengths: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)
    clarity_feedback: str = ""
    technical_grounding: str = ""
    better_answer_structure: str = ""


def _safe_path(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    normalized = path.replace("\\", "/").lstrip("/")
    lowered = normalized.lower()
    if re.match(r"^[a-zA-Z]:/", normalized) or ".." in normalized.split("/"):
        return None
    if any(term in lowered for term in SECRET_TERMS):
        return None
    return normalized


def _bounded(text: str, limit: int = 500) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:limit]


class ProjectInterviewQuestionService:
    def __init__(self, use_ai: bool = True, ai_available: Optional[bool] = None, provider_label: Optional[str] = None, ai_timeout_seconds: float = 12.0):
        self.use_ai = use_ai
        self.ai_available = ai_available
        self.provider_label = provider_label
        self.ai_timeout_seconds = ai_timeout_seconds

    def config_hash(self, payload: ProjectQuestionGenerationRequest, analysis_id: str) -> str:
        normalized = self.normalize_request(payload)
        packet = normalized.model_dump()
        packet["analysis_id"] = analysis_id
        packet["version"] = QUESTION_VERSION
        return hashlib.sha256(json.dumps(packet, sort_keys=True, default=str).encode("utf-8")).hexdigest()

    def normalize_request(self, payload: ProjectQuestionGenerationRequest) -> ProjectQuestionGenerationRequest:
        if payload.question_count not in {5, 10, 15, 20}:
            raise ValueError("Question count must be 5, 10, 15, or 20.")
        data = payload.model_dump()
        preset = data.get("preset") or "CUSTOM"
        preset_data = PRESET_CONFIG.get(preset)
        if preset_data:
            data["categories"] = data.get("categories") or preset_data["categories"]
            data["difficulty"] = preset_data["difficulty"]
            data["interview_style"] = preset_data["style"]
        data["categories"] = list(dict.fromkeys(data.get("categories") or list(CATEGORY_LABELS.keys())))
        return ProjectQuestionGenerationRequest(**data)

    async def generate(
        self,
        project: CandidateProject,
        analysis: CandidateProjectAnalysis,
        architecture: Optional[ArchitectureDiagramSet],
        payload: ProjectQuestionGenerationRequest,
    ) -> ProjectQuestionSet:
        config = self.normalize_request(payload)
        evidence_by_category = self._collect_evidence(analysis, architecture)
        selected_categories = [category for category in config.categories if evidence_by_category.get(category)]
        if not selected_categories:
            selected_categories = [category for category, evidence in evidence_by_category.items() if evidence]
        questions = self._deterministic_questions(selected_categories, evidence_by_category, config)
        if self.use_ai and questions and self._ai_configured():
            questions = await self._try_ai_polish(analysis, questions)
        questions = questions[: config.question_count]
        now = datetime.now(timezone.utc)
        title = PRESET_CONFIG.get(config.preset, {}).get("title") or self._title(config)
        return ProjectQuestionSet(
            project_id=project.id or "",
            analysis_id=analysis.id or "",
            owner_session_id=project.owner_session_id,
            owner_uid=project.owner_uid,
            title=title,
            config_hash=self.config_hash(config, analysis.id or ""),
            preset=config.preset,
            categories=selected_categories,
            difficulty=config.difficulty,
            question_count=len(questions),
            include_followups=config.include_followups,
            focus_area=config.focus_area,
            interview_style=config.interview_style,
            questions=questions,
            provider_used=self._provider_label() if self.use_ai and self._ai_configured() and any(q.question_text for q in questions) and any("AI polished" in (q.related_area_label or "") for q in questions) else "deterministic",
            fallback_used=not any("AI polished" in (q.related_area_label or "") for q in questions),
            created_at=now,
            updated_at=now,
        )

    def evaluate(self, question_set: ProjectQuestionSet, question_id: str, answer: str) -> ProjectQuestionEvaluation:
        question = next((item for item in question_set.questions if item.id == question_id), None)
        if not question:
            raise KeyError("Question not found.")
        answer_text = _bounded(answer, 8000)
        norm = answer_text.lower()
        concept_hits = [concept for concept in question.expected_concepts if concept.lower() in norm]
        evidence_hits = [
            evidence for evidence in question.evidence
            if (evidence.relative_path and evidence.relative_path.lower() in norm)
            or (evidence.symbol and evidence.symbol.lower() in norm)
            or (evidence.api_route and evidence.api_route.lower() in norm)
        ]
        length_score = min(35, len(answer_text.split()) * 1.4)
        concept_score = (len(concept_hits) / max(1, len(question.expected_concepts))) * 35
        grounding_score = min(20, len(evidence_hits) * 10)
        clarity_score = 10 if len(answer_text.split()) >= 25 else 4
        score = max(0, min(100, round(length_score + concept_score + grounding_score + clarity_score, 1)))
        missing = [concept for concept in question.expected_concepts if concept not in concept_hits][:5]
        strengths = []
        if concept_hits:
            strengths.append("Covered relevant project concepts.")
        if evidence_hits:
            strengths.append("Connected the answer to concrete project evidence.")
        if len(answer_text.split()) >= 35:
            strengths.append("Gave enough detail for interview practice.")
        if not strengths:
            strengths.append("Submitted an answer that can be improved with more project-specific evidence.")
        question.answered = True
        return ProjectQuestionEvaluation(
            question_id=question_id,
            score=score,
            strengths=strengths,
            missing_points=missing or ["Add more precise project evidence and trade-off reasoning."],
            clarity_feedback="Structure the answer as context, evidence, trade-off, and conclusion.",
            technical_grounding="Mention relative files, routes, feature flows, or architecture nodes from the evidence panel.",
            better_answer_structure=self._better_structure(question),
            related_codebase_search_suggestion=f"Search: {question.related_area_label or question.category}",
            related_mentor_question=f"Explain {question.related_area_label or CATEGORY_LABELS[question.category]} for an interview.",
            model_answer=question.model_answer,
            provider_used="deterministic",
            fallback_used=True,
        )

    def _collect_evidence(self, analysis: CandidateProjectAnalysis, architecture: Optional[ArchitectureDiagramSet]) -> Dict[ProjectQuestionCategory, List[ProjectQuestionEvidence]]:
        evidence: Dict[str, List[ProjectQuestionEvidence]] = {category: [] for category in CATEGORY_LABELS}

        def add(category, path=None, evidence_type="analysis", symbol=None, api_route=None, architecture_node=None, feature_flow=None, confidence="MEDIUM", summary=""):
            safe = _safe_path(path)
            if path and not safe:
                return
            item = ProjectQuestionEvidence(
                relative_path=safe,
                evidence_type=evidence_type,
                symbol=symbol,
                api_route=api_route,
                architecture_node=architecture_node,
                feature_flow=feature_flow,
                confidence=confidence if confidence in {"HIGH", "MEDIUM", "LOW"} else "MEDIUM",
                summary=_bounded(summary),
            )
            evidence.setdefault(category, []).append(item)

        add("PROJECT_OVERVIEW", None, "summary", analysis.project_name, summary=analysis.project_summary or analysis.project_type, confidence=analysis.project_type_confidence)
        for item in analysis.important_files:
            path = item.get("relative_path")
            category = str(item.get("category", "")).lower()
            target = "BACKEND"
            if "front" in category or (path and "/src/" in path and path.endswith((".jsx", ".tsx", ".css"))):
                target = "FRONTEND"
            if "auth" in category or "security" in category:
                target = "AUTHENTICATION_SECURITY"
            if "test" in category or (path and "test" in path.lower()):
                target = "TESTING"
            add(target, path, "important_file", item.get("category"), summary=item.get("reason", ""), confidence="HIGH")
            add("DEBUGGING", path, "important_file", item.get("category"), summary=item.get("reason", ""), confidence="MEDIUM")
        for entry in analysis.entry_points:
            add("ARCHITECTURE", entry.relative_path, "entry_point", entry.component_type, summary=entry.explanation, confidence=entry.confidence)
            add("BACKEND", entry.relative_path, "entry_point", entry.component_type, summary=entry.explanation, confidence=entry.confidence)
        for api in analysis.api_endpoints:
            add("APIS", api.source_file, "api_endpoint", api.handler, api.route, summary=f"{api.method} {api.route}", confidence=api.confidence)
            add("BACKEND", api.source_file, "api_endpoint", api.handler, api.route, summary=f"{api.method} {api.route}", confidence=api.confidence)
            add("ERROR_HANDLING", api.source_file, "api_endpoint", api.handler, api.route, summary=f"API route {api.route}", confidence=api.confidence)
        for tech in analysis.technologies:
            target = "FRONTEND" if tech.category == "Frontend" else "DATABASE" if tech.category == "Database" else "BACKEND"
            for path in tech.evidence_paths or [None]:
                add(target, path, "technology", tech.name, summary=tech.reason, confidence=tech.confidence)
                add("DESIGN_DECISIONS", path, "technology", tech.name, summary=tech.reason, confidence=tech.confidence)
        for component in analysis.architecture_components:
            target = "FRONTEND" if component.category == "Frontend" else "DATABASE" if component.category == "Database" else "AUTHENTICATION_SECURITY" if "security" in component.category.lower() or "auth" in component.name.lower() else "ARCHITECTURE"
            for path in component.evidence_paths or [None]:
                add(target, path, "architecture_component", component.name, architecture_node=component.name, summary=component.description, confidence="HIGH")
                add("SCALABILITY", path, "architecture_component", component.name, architecture_node=component.name, summary=component.description, confidence="MEDIUM")
        for flow in analysis.feature_flows:
            add("FEATURE_FLOWS", None, "feature_flow", flow.name, feature_flow=flow.name, confidence=flow.confidence, summary=" -> ".join(flow.steps))
            add("PROJECT_IMPROVEMENTS", None, "feature_flow", flow.name, feature_flow=flow.name, confidence=flow.confidence, summary=" -> ".join(flow.steps))
        if analysis.database_technologies:
            add("DATABASE", None, "database", ", ".join(analysis.database_technologies), summary="Detected database technologies.", confidence="HIGH")
        if analysis.external_services:
            add("DEPLOYMENT_READINESS", None, "external_service", ", ".join(analysis.external_services), summary="Detected external services.", confidence="MEDIUM")
        if architecture:
            for diagram in architecture.diagrams:
                for node in diagram.nodes:
                    for path in node.related_paths or [None]:
                        add("ARCHITECTURE", path, "architecture_node", node.label, architecture_node=node.label, summary=node.description, confidence="HIGH")
        for category in evidence:
            evidence[category] = self._dedupe(evidence[category])[:5]
        return evidence

    def _deterministic_questions(self, categories: List[str], evidence_by_category: Dict[str, List[ProjectQuestionEvidence]], config: ProjectQuestionGenerationRequest) -> List[ProjectInterviewPracticeQuestion]:
        questions: List[ProjectInterviewPracticeQuestion] = []
        expanded = categories * max(1, (config.question_count // max(1, len(categories))) + 2)
        for category in expanded:
            if len(questions) >= config.question_count:
                break
            evidence = evidence_by_category.get(category, [])[:3]
            if not evidence:
                continue
            anchor = evidence[0]
            area = anchor.api_route or anchor.architecture_node or anchor.feature_flow or anchor.symbol or anchor.relative_path or CATEGORY_LABELS[category]
            text = QUESTION_TEMPLATES[category].format(area=area)
            if config.focus_area:
                text = f"{text} Relate your answer to {config.focus_area}."
            if config.difficulty == "FOLLOW_UP":
                text = f"Follow-up: {text} What trade-off or edge case would you mention?"
            concepts = self._concepts(category, evidence)
            model_answer = self._model_answer(category, area, evidence)
            questions.append(ProjectInterviewPracticeQuestion(
                question_text=text,
                category=category,
                difficulty=config.difficulty,
                style=self._style_for(category, config.interview_style),
                related_area_label=str(area)[:120],
                evidence=evidence,
                expected_concepts=concepts,
                model_answer=model_answer,
            ))
        return questions

    async def _try_ai_polish(self, analysis: CandidateProjectAnalysis, questions: List[ProjectInterviewPracticeQuestion]) -> List[ProjectInterviewPracticeQuestion]:
        packet = {
            "project": {"name": analysis.project_name, "type": analysis.project_type, "summary": _bounded(analysis.project_summary, 900)},
            "questions": [
                {
                    "id": question.id,
                    "question_text": question.question_text,
                    "category": question.category,
                    "difficulty": question.difficulty,
                    "style": question.style,
                    "evidence": [item.model_dump() for item in question.evidence],
                }
                for question in questions
            ],
        }
        prompt = (
            "Improve interview question wording using only the supplied evidence. "
            "Do not add files, APIs, technologies, expected answers, rubrics, or hidden evaluation data. "
            f"Safe packet: {json.dumps(packet, ensure_ascii=True)[:6000]}"
        )
        try:
            patch_set = await asyncio.wait_for(LLMService.generate_structured(prompt, response_model=AIQuestionPatchSet), timeout=self.ai_timeout_seconds)
            by_id = {patch.id: patch for patch in patch_set.questions}
            for question in questions:
                patch = by_id.get(question.id)
                if patch and self._patch_is_grounded(patch.question_text, question):
                    question.question_text = _bounded(patch.question_text, 600)
                    question.difficulty = patch.difficulty if patch.difficulty in {"EASY", "MEDIUM", "HARD", "FOLLOW_UP"} else question.difficulty
                    question.style = patch.style if patch.style in ProjectQuestionStyle.__args__ else question.style
                    question.related_area_label = f"{question.related_area_label} | AI polished" if question.related_area_label else "AI polished"
            return questions
        except Exception as exc:
            logger.warning("AI interview-question wording unavailable; deterministic fallback used: %s", exc.__class__.__name__)
            return questions

    def _patch_is_grounded(self, text: str, question: ProjectInterviewPracticeQuestion) -> bool:
        lowered = text.lower()
        known = " ".join(filter(None, [question.related_area_label or ""] + [item.relative_path or "" for item in question.evidence] + [item.symbol or "" for item in question.evidence] + [item.api_route or "" for item in question.evidence])).lower()
        return bool(text.strip()) and not any(term in lowered for term in SECRET_TERMS) and any(token in known for token in re.findall(r"[a-zA-Z0-9_/-]+", lowered) if len(token) > 2)

    @staticmethod
    def _dedupe(items: List[ProjectQuestionEvidence]) -> List[ProjectQuestionEvidence]:
        deduped = {}
        for item in items:
            key = f"{item.relative_path}:{item.evidence_type}:{item.symbol}:{item.api_route}:{item.feature_flow}"
            deduped.setdefault(key, item)
        return list(deduped.values())

    @staticmethod
    def _concepts(category: str, evidence: List[ProjectQuestionEvidence]) -> List[str]:
        values = [CATEGORY_LABELS[category].lower()]
        for item in evidence:
            values.extend([item.symbol or "", item.api_route or "", item.architecture_node or "", item.feature_flow or "", item.relative_path or ""])
        return [value.lower() for value in values if value][:8]

    @staticmethod
    def _model_answer(category: str, area: str, evidence: List[ProjectQuestionEvidence]) -> str:
        evidence_text = ", ".join(filter(None, [item.relative_path or item.api_route or item.architecture_node or item.feature_flow or item.symbol for item in evidence]))[:300]
        return f"A strong answer should explain {area} in the context of {CATEGORY_LABELS[category]}, cite the available project evidence ({evidence_text}), and mention one limitation or trade-off without inventing unsupported implementation details."

    @staticmethod
    def _better_structure(question: ProjectInterviewPracticeQuestion) -> str:
        return f"1. Start with the role of {question.related_area_label or CATEGORY_LABELS[question.category]}. 2. Cite the relative files, route, flow, or architecture node from evidence. 3. Explain the trade-off or failure mode. 4. End with what you would improve or test."

    @staticmethod
    def _style_for(category: str, requested: str) -> str:
        if category == "APIS":
            return "API_SPECIFIC"
        if category == "DATABASE":
            return "DATABASE_SPECIFIC"
        if category == "AUTHENTICATION_SECURITY":
            return "SECURITY_QUESTION"
        if category in {"FEATURE_FLOWS", "ARCHITECTURE"}:
            return "EXPLAIN_THE_FLOW"
        return requested

    @staticmethod
    def _title(config: ProjectQuestionGenerationRequest) -> str:
        category = CATEGORY_LABELS.get(config.categories[0], "Project") if config.categories else "Project"
        return f"{category} Practice"

    def _ai_configured(self) -> bool:
        return self.ai_available if self.ai_available is not None else bool(settings.gemini_keys or settings.GROQ_API_KEY)

    def _provider_label(self) -> str:
        if self.provider_label:
            return self.provider_label
        if settings.gemini_keys:
            return "gemini"
        if settings.GROQ_API_KEY:
            return "groq"
        return "deterministic"
