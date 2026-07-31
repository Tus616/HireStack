import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel, Field

from backend.config import settings
from backend.models import (
    ArchitectureDiagramSet,
    CandidateProject,
    CandidateProjectAnalysis,
    CandidateProjectMetric,
    ResumeProjectATSQuality,
    ResumeProjectBullet,
    ResumeProjectBulletPreset,
    ResumeProjectContribution,
    ResumeProjectDraft,
    ResumeProjectEvidence,
    ResumeProjectOptimizationRequest,
    ResumeProjectVersion,
)
from backend.services.llm import LLMService

logger = logging.getLogger(__name__)

OPTIMIZER_VERSION = "resume-project-optimizer-v1"
SECRET_TERMS = {"secret", "token", "password", "credential", "private key", "service-account", ".env", "api key"}
UNSUPPORTED_CLAIM_PATTERNS = [
    r"\b\d+(\.\d+)?\s*%",
    r"\b\d{2,}\s*(users|customers|requests|revenue|latency|faster|slower|accuracy|coverage)\b",
    r"\b(reduced|improved|increased|boosted|served|scaled|achieved)\b[^.]*\b(by|to)\b",
    r"\bproduction\b",
    r"\bdeployed at scale\b",
]

PRESET_COUNTS = {
    "TWO_CONCISE": 2,
    "THREE_BALANCED": 3,
    "FOUR_DETAILED": 4,
    "TECHNICAL_INTERNSHIP": 3,
    "PRODUCT_IMPACT": 3,
    "BACKEND_FOCUSED": 3,
    "FRONTEND_FOCUSED": 3,
    "FULL_STACK_FOCUSED": 4,
    "AI_ML_FOCUSED": 3,
}


class AIResumeDraft(BaseModel):
    one_line_summary: str = ""
    short_description: str = ""
    bullets: List[str] = Field(default_factory=list)
    tech_stack_line: str = ""
    hr_friendly_explanation: str = ""
    technical_interviewer_explanation: str = ""
    github_readme_summary: str = ""
    talking_points: List[str] = Field(default_factory=list)
    title_suggestions: List[str] = Field(default_factory=list)
    improvement_suggestions: List[str] = Field(default_factory=list)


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


def _bounded(text: str, limit: int = 600) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:limit]


class ResumeProjectOptimizerService:
    def __init__(self, use_ai: bool = True, ai_available: Optional[bool] = None, provider_label: Optional[str] = None, ai_timeout_seconds: float = 12.0):
        self.use_ai = use_ai
        self.ai_available = ai_available
        self.provider_label = provider_label
        self.ai_timeout_seconds = ai_timeout_seconds

    def config_hash(self, payload: ResumeProjectOptimizationRequest, analysis_id: str) -> str:
        packet = payload.model_dump()
        packet["analysis_id"] = analysis_id
        packet["version"] = OPTIMIZER_VERSION
        return hashlib.sha256(json.dumps(packet, sort_keys=True, default=str).encode("utf-8")).hexdigest()

    async def generate(
        self,
        project: CandidateProject,
        analysis: CandidateProjectAnalysis,
        architecture: Optional[ArchitectureDiagramSet],
        metrics: List[CandidateProjectMetric],
        payload: ResumeProjectOptimizationRequest,
    ) -> ResumeProjectVersion:
        evidence = self.collect_evidence(analysis, architecture)
        allowed_metrics = [metric for metric in metrics if metric.id in payload.metric_ids and metric.candidate_confirmed]
        draft = self._deterministic_draft(project, analysis, evidence, allowed_metrics, payload)
        provider = "deterministic"
        fallback = True
        if self.use_ai and self._ai_configured():
            ai_draft = await self._try_ai_polish(project, analysis, draft, evidence, allowed_metrics, payload)
            if ai_draft:
                draft = ai_draft
                provider = self._provider_label()
                fallback = False
        draft = self.validate_claims(draft, analysis, evidence, allowed_metrics)
        draft.quality = self.quality_check(draft, analysis, payload.contribution)
        now = datetime.now(timezone.utc)
        title = draft.title_suggestions[0] if draft.title_suggestions else f"{project.name} Resume Draft"
        return ResumeProjectVersion(
            project_id=project.id or "",
            analysis_id=analysis.id or "",
            owner_session_id=project.owner_session_id,
            owner_uid=project.owner_uid,
            title=title[:120],
            config_hash=self.config_hash(payload, analysis.id or ""),
            bullet_preset=payload.bullet_preset,
            contribution=payload.contribution,
            metrics=allowed_metrics,
            draft=draft,
            provider_used=provider,
            fallback_used=fallback,
            created_at=now,
            updated_at=now,
        )

    def collect_evidence(self, analysis: CandidateProjectAnalysis, architecture: Optional[ArchitectureDiagramSet]) -> List[ResumeProjectEvidence]:
        evidence: List[ResumeProjectEvidence] = []

        def add(path=None, evidence_type="analysis", symbol=None, api_route=None, feature_flow=None, architecture_node=None, technology=None, confidence="MEDIUM", summary=""):
            safe = _safe_path(path)
            if path and not safe:
                return
            evidence.append(ResumeProjectEvidence(
                relative_path=safe,
                evidence_type=evidence_type,
                symbol=symbol,
                api_route=api_route,
                feature_flow=feature_flow,
                architecture_node=architecture_node,
                technology=technology,
                confidence=confidence if confidence in {"HIGH", "MEDIUM", "LOW"} else "MEDIUM",
                summary=_bounded(summary, 500),
            ))

        add(evidence_type="summary", symbol=analysis.project_name, summary=analysis.project_summary or analysis.project_type, confidence=analysis.project_type_confidence)
        for tech in analysis.technologies:
            for path in tech.evidence_paths or [None]:
                add(path, "technology", tech.name, technology=tech.name, confidence=tech.confidence, summary=tech.reason)
        for api in analysis.api_endpoints:
            add(api.source_file, "api_endpoint", api.handler, api.route, confidence=api.confidence, summary=f"{api.method} {api.route}")
        for flow in analysis.feature_flows:
            add(None, "feature_flow", flow.name, feature_flow=flow.name, confidence=flow.confidence, summary=" -> ".join(flow.steps))
        for item in analysis.important_files:
            add(item.get("relative_path"), "important_file", item.get("category"), confidence="HIGH", summary=item.get("reason", ""))
        for component in analysis.architecture_components:
            for path in component.evidence_paths or [None]:
                add(path, "architecture_component", component.name, architecture_node=component.name, confidence="HIGH", summary=component.description)
        if architecture:
            for diagram in architecture.diagrams:
                for node in diagram.nodes:
                    for path in node.related_paths or [None]:
                        add(path, "architecture_node", node.label, architecture_node=node.label, confidence="HIGH", summary=node.description)
        deduped = {}
        for item in evidence:
            key = f"{item.relative_path}:{item.evidence_type}:{item.symbol}:{item.api_route}:{item.feature_flow}:{item.architecture_node}"
            deduped.setdefault(key, item)
        return list(deduped.values())[:30]

    def _deterministic_draft(self, project, analysis, evidence, metrics, payload) -> ResumeProjectDraft:
        technologies = list(dict.fromkeys([tech.name for tech in analysis.technologies]))[:10]
        api_count = len(analysis.api_endpoints)
        flow_names = [flow.name for flow in analysis.feature_flows][:4]
        contribution = payload.contribution
        role_prefix = f"{contribution.role} role: " if contribution.role else ""
        project_contains = f"{analysis.project_name} contains {', '.join(filter(None, [analysis.project_type, ', '.join(technologies[:4]), ', '.join(flow_names[:2])]))}."
        confirmed_features = contribution.implemented_features[:4]
        contribution_text = f" Candidate confirms implementation of {', '.join(confirmed_features)}." if confirmed_features else " Candidate contribution should be clarified before making ownership-heavy claims."
        metric_text = self._metric_phrase(metrics)
        bullet_count = PRESET_COUNTS.get(payload.bullet_preset, 3)
        bullets = []
        seeds = [
            f"Built a {analysis.project_type} using {', '.join(technologies[:4])} to support {', '.join(flow_names[:2]) or 'the detected project workflows'}",
            f"Developed project components backed by {api_count} detected API route{'s' if api_count != 1 else ''} and grounded architecture evidence",
            f"Implemented resume-ready project functionality across {', '.join(technologies[:3]) or 'the detected stack'} with clear file and flow evidence",
            f"Documented architecture, feature flows, and improvement areas for interview and recruiter-facing project explanation",
        ]
        if payload.bullet_preset == "BACKEND_FOCUSED":
            seeds[0] = f"Built backend project capabilities using {', '.join([t for t in technologies if t in {'FastAPI', 'MongoDB', 'Python', 'Node.js', 'Express'}] or technologies[:3])}"
        if payload.bullet_preset == "FRONTEND_FOCUSED":
            seeds[0] = f"Built frontend project workflows using {', '.join([t for t in technologies if t in {'React', 'TypeScript', 'JavaScript', 'Tailwind'}] or technologies[:3])}"
        if payload.bullet_preset == "PRODUCT_IMPACT":
            seeds[0] = f"Created a recruiter-friendly project workflow for {', '.join(flow_names[:2]) or analysis.project_type} without unsupported impact metrics"
        for index, seed in enumerate(seeds[:bullet_count]):
            text = seed.rstrip(".") + metric_text + "."
            bullets.append(ResumeProjectBullet(text=text, style=payload.bullet_preset, evidence=evidence[index:index + 3], uses_candidate_metric_ids=[m.id for m in metrics]))
        return ResumeProjectDraft(
            one_line_summary=f"{analysis.project_name}: {analysis.project_summary or f'a {analysis.project_type} built with {', '.join(technologies[:4])}'}",
            short_description=f"{project_contains}{contribution_text}",
            bullets=bullets,
            tech_stack_line=", ".join(technologies) or analysis.primary_language or "Detected project technologies unavailable",
            hr_friendly_explanation=f"{role_prefix}This project demonstrates practical ability to build and explain {analysis.project_type} workflows using detected technologies and evidence-backed features.",
            technical_interviewer_explanation=f"Technically, the project includes {len(analysis.architecture_components)} architecture component(s), {api_count} API endpoint(s), and feature flows such as {', '.join(flow_names) or 'the detected workflows'}.",
            github_readme_summary=f"{analysis.project_name} is a {analysis.project_type} with detected stack {', '.join(technologies[:6])}. The project evidence highlights {', '.join(flow_names[:3]) or 'core implementation flows'}.",
            talking_points=[
                f"Project contains: {', '.join(flow_names[:3]) or analysis.project_type}.",
                f"Detected stack: {', '.join(technologies[:6]) or 'limited technology evidence'}.",
                "Clarify which parts were personally implemented before making ownership-heavy resume claims.",
            ],
            title_suggestions=[project.name, f"{analysis.project_type.title()} Project", f"{(technologies[0] if technologies else 'Software')} Project"],
            improvement_suggestions=[
                "Add candidate-confirmed metrics only if you can verify them.",
                "Mention personal contribution separately from project-detected capabilities.",
                "Keep bullets metric-free unless evidence or confirmed metrics support numbers.",
            ],
            warnings=[],
        )

    async def _try_ai_polish(self, project, analysis, draft, evidence, metrics, payload) -> Optional[ResumeProjectDraft]:
        packet = {
            "project": {"name": project.name, "summary": analysis.project_summary, "type": analysis.project_type},
            "draft": draft.model_dump(),
            "evidence": [item.model_dump() for item in evidence[:12]],
            "candidate_confirmed_metrics": [metric.model_dump() for metric in metrics],
            "rules": "No unsupported metrics, scale, production, user counts, technologies, or features.",
        }
        prompt = f"Polish this resume project section using only supplied evidence. Return JSON only. Packet: {json.dumps(packet, ensure_ascii=True)[:9000]}"
        try:
            ai = await asyncio.wait_for(LLMService.generate_structured(prompt, response_model=AIResumeDraft), timeout=self.ai_timeout_seconds)
            polished = draft.model_copy(deep=True)
            if ai.one_line_summary:
                polished.one_line_summary = _bounded(ai.one_line_summary, 220)
            if ai.short_description:
                polished.short_description = _bounded(ai.short_description, 800)
            if ai.tech_stack_line:
                polished.tech_stack_line = _bounded(ai.tech_stack_line, 260)
            for field in ["hr_friendly_explanation", "technical_interviewer_explanation", "github_readme_summary"]:
                value = getattr(ai, field)
                if value:
                    setattr(polished, field, _bounded(value, 900))
            for index, text in enumerate(ai.bullets[:len(polished.bullets)]):
                if text:
                    polished.bullets[index].text = _bounded(text, 320)
            polished.talking_points = [_bounded(item, 220) for item in ai.talking_points[:8]] or polished.talking_points
            polished.title_suggestions = [_bounded(item, 80) for item in ai.title_suggestions[:5]] or polished.title_suggestions
            polished.improvement_suggestions = [_bounded(item, 220) for item in ai.improvement_suggestions[:8]] or polished.improvement_suggestions
            return polished
        except Exception as exc:
            logger.warning("AI resume project optimizer unavailable; deterministic fallback used: %s", exc.__class__.__name__)
            return None

    def validate_claims(self, draft: ResumeProjectDraft, analysis: CandidateProjectAnalysis, evidence: List[ResumeProjectEvidence], metrics: List[CandidateProjectMetric]) -> ResumeProjectDraft:
        validated = draft.model_copy(deep=True)
        known = " ".join(
            [analysis.project_name, analysis.project_type, analysis.project_summary]
            + [tech.name for tech in analysis.technologies]
            + [flow.name for flow in analysis.feature_flows]
            + [api.route for api in analysis.api_endpoints]
            + [metric.value for metric in metrics]
        ).lower()
        warnings = list(validated.warnings)

        def clean(text: str) -> str:
            original = text or ""
            cleaned = original
            for pattern in UNSUPPORTED_CLAIM_PATTERNS:
                if re.search(pattern, cleaned, flags=re.IGNORECASE):
                    cleaned = re.sub(pattern, "evidence-backed", cleaned, flags=re.IGNORECASE)
                    warnings.append("Removed or softened an unsupported metric, scale, deployment, or impact claim.")
            return _bounded(cleaned, 1000)

        validated.one_line_summary = clean(validated.one_line_summary)
        validated.short_description = clean(validated.short_description)
        validated.tech_stack_line = ", ".join([tech.name for tech in analysis.technologies][:10])
        validated.hr_friendly_explanation = clean(validated.hr_friendly_explanation)
        validated.technical_interviewer_explanation = clean(validated.technical_interviewer_explanation)
        validated.github_readme_summary = clean(validated.github_readme_summary)
        for bullet in validated.bullets:
            bullet.text = clean(bullet.text)
            bullet.evidence = [item for item in bullet.evidence if not item.relative_path or _safe_path(item.relative_path)]
        validated.talking_points = [clean(item) for item in validated.talking_points[:10]]
        validated.title_suggestions = [clean(item)[:80] for item in validated.title_suggestions[:5]]
        validated.improvement_suggestions = [clean(item) for item in validated.improvement_suggestions[:10]]
        validated.warnings = list(dict.fromkeys(warnings))[:8]
        return validated

    def quality_check(self, draft: ResumeProjectDraft, analysis: CandidateProjectAnalysis, contribution: ResumeProjectContribution) -> ResumeProjectATSQuality:
        warnings = []
        strengths = []
        edits = []
        bullets = draft.bullets
        action_verbs = {"built", "developed", "implemented", "created", "designed", "documented", "integrated", "optimized"}
        starts = [bullet.text.split(" ", 1)[0].lower().strip(".,") for bullet in bullets if bullet.text]
        if any(start in action_verbs for start in starts):
            strengths.append("Uses action-oriented resume bullets.")
        else:
            warnings.append("Add stronger action verbs.")
        if draft.tech_stack_line:
            strengths.append("Includes detected technology keywords.")
        if len(set(starts)) < len(starts):
            warnings.append("Some bullet action verbs are repetitive.")
            edits.append("Vary bullet openings across built, implemented, integrated, documented, or designed.")
        if not contribution.implemented_features:
            warnings.append("Candidate contribution is not specific yet.")
            edits.append("Add personally implemented features before using ownership-heavy phrasing.")
        long_bullets = [bullet for bullet in bullets if len(bullet.text) > 260]
        if long_bullets:
            warnings.append("Some bullets are long.")
            edits.append("Trim bullets to one concise result-oriented sentence.")
        if not warnings:
            strengths.append("No unsupported metric pattern was detected after validation.")
        score = 55 + len(strengths) * 12 - len(warnings) * 8
        if analysis.technologies:
            score += 8
        return ResumeProjectATSQuality(
            score=max(0, min(100, round(score, 1))),
            strengths=strengths[:5],
            warnings=warnings[:6],
            recommended_edits=edits[:6] or ["Add verified metrics only when you can confirm the source."],
        )

    @staticmethod
    def _metric_phrase(metrics: List[CandidateProjectMetric]) -> str:
        if not metrics:
            return ""
        metric = metrics[0]
        unit = f" {metric.unit}" if metric.unit else ""
        return f" with candidate-provided metric: {metric.name} {metric.value}{unit}"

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
