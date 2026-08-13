import logging
import hashlib
import os
import re
import shutil
import tempfile
import asyncio
import uuid
import json
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, status, UploadFile, File, Form, Depends, BackgroundTasks, Query, Header, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from bson import ObjectId
from pydantic import BaseModel, EmailStr, Field
from typing import Dict, Any, List, Optional
from urllib.parse import quote, urlencode

from backend.config import settings
from backend.dependencies import get_authenticated_user, get_candidate_owner_id, get_candidate_session, get_candidate_user, get_hr_user
from backend.services.database import DatabaseService, DatabaseUnavailableError
from backend.services.project_analyzer import ANALYSIS_VERSION, ProjectAnalyzer
from backend.services.project_learning import LEARNING_VERSION, ProjectLearningService
from backend.services.general_interview import GeneralInterviewService
from backend.services.speech_transcription import SpeechTranscriptionError, SpeechTranscriptionService
from backend.services.interview_performance import InterviewPerformanceService
from backend.services.hr_recruitment_service import HRRecruitmentService, APPLICATION_STAGES
from backend.services.project_mentor import ProjectMentorService
from backend.services.project_interview import ProjectInterviewService
from backend.services.project_interview_questions import ProjectInterviewQuestionService
from backend.services.resume_project_optimizer import ResumeProjectOptimizerService
from backend.services.resume_evaluation_pipeline import (
    build_evaluations_from_score,
    classify_links,
    create_tool_tasks,
    run_tool_tasks,
    deterministic_resume_intelligence,
    extract_resume_links,
    score_resume_evidence,
)
from backend.services.architecture_diagram import ArchitectureDiagramService
from backend.services.codebase_search import CodebaseSearchService
from backend.services.project_storage import (
    ProjectStorageError,
    ProjectSizeLimitError,
    ProjectStorageService,
    UnsupportedProjectFileError,
    sanitize_filename,
)
from backend.services.email_otp import (
    EmailOtpError,
    create_and_send_signup_otp,
    mark_signup_otp_used,
    normalize_email,
    verify_signup_otp,
)
from backend.services.firebase_auth import FirebaseAuthError, FirebaseAuthUnavailable, firebase_auth_service
from backend.services.pending_resume_evaluations import (
    PendingEvaluationAlreadyUsed,
    PendingEvaluationError,
    PendingEvaluationExpired,
    PendingEvaluationForbidden,
    PendingEvaluationNotFound,
    complete_pending_evaluation,
    consume_oauth_state,
    create_oauth_state,
    create_pending_evaluation,
    fail_pending_evaluation,
    load_pending_evaluation,
    mark_pending_in_progress,
)
from backend.tools.google_oauth import (
    google_credentials_path,
    google_oauth_status as get_google_oauth_status,
    google_token_path,
    required_google_scopes,
)
from backend.graph import app_graph
from backend.graph.workflow import ensure_scored_state
from backend.models import (
    AnonymousMigrationResult,
    AnalysisStartResponse,
    ArchitectureDiagram,
    ArchitectureDiagramSetPublic,
    ArchitectureDiagramType,
    AuthenticatedPrincipal,
    AuthenticatedUserPublic,
    Candidate,
    CandidateAppearanceSettings,
    CandidatePreferencesSettings,
    CandidateProfileSettings,
    CandidateProjectMetric,
    CandidateSettingsPublic,
    CandidateStoredFilePublic,
    GeneralInterviewAnswerRequest,
    GeneralInterviewAnswerResponse,
    GeneralInterviewConfig,
    GeneralInterviewDifficulty,
    GeneralInterviewEvaluation,
    GeneralInterviewEvaluationPublic,
    GeneralInterviewExperienceLevel,
    GeneralInterviewMode,
    GeneralInterviewQuestionPublic,
    GeneralInterviewRole,
    GeneralInterviewSession,
    GeneralInterviewSessionPublic,
    GeneralInterviewSessionSummary,
    GeneralInterviewStyle,
    GeneralInterviewTranscriptionResponse,
    GeneralInterviewTurnPublic,
    GeneralMentorConversation,
    GeneralMentorConversationPublic,
    GeneralMentorMessage,
    GeneralMentorRequest,
    GeneralMentorResponse,
    InterviewPerformanceDashboard,
    InterviewPerformanceRange,
    Ranking,
    Job,
    CandidateJobsResponse,
    JobPublic,
    CandidateProject,
    CandidateProjectAnalysis,
    CandidateProjectAnalysisPublic,
    CandidateProjectPublic,
    CodebaseSearchConversation,
    CodebaseSearchConversationPublic,
    CodebaseSearchConversationSummary,
    CodebaseSearchFeedback,
    CodebaseSearchMessage,
    CodebaseSearchRequest,
    CodebaseSearchResponse,
    CodebaseSearchSuggestion,
    LessonAttemptPublic,
    LessonKnowledgeCheckPublic,
    LessonQuestionPublic,
    LessonSubmitRequest,
    ProjectLearningModulePublic,
    ProjectLearningPath,
    ProjectLearningPathPublic,
    ProjectLearningProgressPublic,
    ProjectLesson,
    ProjectLessonPublic,
    ProjectInterviewAnswerRequest,
    ProjectInterviewAnswerResponse,
    ProjectInterviewConfig,
    ProjectInterviewEvaluation,
    ProjectInterviewEvaluationPublic,
    ProjectInterviewSession,
    ProjectInterviewSessionPublic,
    ProjectInterviewSessionSummary,
    ProjectInterviewTurnPublic,
    ProjectQuestionAnswerRequest,
    ProjectQuestionAnswerResponse,
    ProjectQuestionAttempt,
    ProjectQuestionAttemptPublic,
    ProjectQuestionBookmarkRequest,
    ProjectQuestionEvaluation,
    ProjectQuestionGenerationRequest,
    ProjectQuestionSet,
    ProjectQuestionSetResponse,
    ProjectQuestionSetSummary,
    ResumeProjectExportRequest,
    ResumeProjectExportResponse,
    ResumeProjectMetricRequest,
    ResumeProjectOptimizationRequest,
    ResumeProjectOptimizationResponse,
    ResumeProjectVersion,
    ResumeProjectVersionSummary,
    ResumeProjectVersionUpdate,
    SkillMatch,
    TechnicalEvaluation,
    VerificationEvaluation,
    JobMatchEvaluation,
    ProjectMentorConversation,
    ProjectMentorConversationPublic,
    ProjectMentorConversationSummary,
    ProjectMentorFeedback,
    ProjectMentorFeedbackRequest,
    ProjectMentorMessage,
    ProjectMentorRequest,
    ProjectMentorResponse,
)
from backend.security import get_current_user, get_current_hr_user
from backend.services.llm import LLMProviderError, LLMService
from backend.tools.pdf import PDFTool

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize global DB Service
db_service = DatabaseService()
hr_recruitment = HRRecruitmentService(db_service)
project_storage = ProjectStorageService()
project_analyzer = ProjectAnalyzer()
project_learning = ProjectLearningService()
general_interview = GeneralInterviewService()
speech_transcription = SpeechTranscriptionService()
interview_performance = InterviewPerformanceService()
project_mentor = ProjectMentorService()
project_interview = ProjectInterviewService(project_mentor)
project_interview_questions = ProjectInterviewQuestionService()
resume_project_optimizer = ResumeProjectOptimizerService()
architecture_diagrams = ArchitectureDiagramService()
codebase_search = CodebaseSearchService()
learning_generation_locks: Dict[str, asyncio.Lock] = {}
architecture_generation_locks: Dict[str, asyncio.Lock] = {}
codebase_search_locks: Dict[str, asyncio.Lock] = {}
question_generation_locks: Dict[str, asyncio.Lock] = {}
resume_optimizer_locks: Dict[str, asyncio.Lock] = {}


def _learning_lock(owner_id: str, project_id: str) -> asyncio.Lock:
    key = f"{owner_id}:{project_id}"
    lock = learning_generation_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        learning_generation_locks[key] = lock
    return lock


def _architecture_lock(owner_id: str, project_id: str) -> asyncio.Lock:
    key = f"{owner_id}:{project_id}"
    lock = architecture_generation_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        architecture_generation_locks[key] = lock
    return lock


def _codebase_search_lock(owner_id: str, project_id: str) -> asyncio.Lock:
    key = f"{owner_id}:{project_id}"
    lock = codebase_search_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        codebase_search_locks[key] = lock
    return lock


def _question_generation_lock(owner_id: str, project_id: str) -> asyncio.Lock:
    key = f"{owner_id}:{project_id}"
    lock = question_generation_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        question_generation_locks[key] = lock
    return lock


def _resume_optimizer_lock(owner_id: str, project_id: str) -> asyncio.Lock:
    key = f"{owner_id}:{project_id}"
    lock = resume_optimizer_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        resume_optimizer_locks[key] = lock
    return lock

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Asynchronous context manager handling startup and shutdown operations.
    Integrates database connection pooling.
    """
    logger.info("Starting up Recruitment Operating System...")
    await db_service.connect()
    yield
    logger.info("Shutting down Recruitment Operating System...")
    await db_service.disconnect()

# Create FastAPI Instance
app = FastAPI(
    title="HireStack API",
    description="Backend services for the HireStack Candidate and Recruitment Platform.",
    version="1.0.0",
    lifespan=lifespan
)
app.state.db_service = db_service


@app.exception_handler(DatabaseUnavailableError)
async def database_unavailable_handler(request, exc):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database persistence is currently unavailable."},
    )

from fastapi.middleware.cors import CORSMiddleware

# Configure CORS for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ========================================================
# REQUEST / RESPONSE MODELS
# ========================================================

class EvaluationRequest(BaseModel):
    raw_resume_text: str = Field(..., description="Raw text of the candidate's resume.")
    job_id: str = Field(..., description="Target Job posting identifier.")
    candidate_id: Optional[str] = Field(default=None, description="Optional Candidate ID if pre-existing in database.")

class EvaluationResponse(BaseModel):
    success: bool
    candidate: Optional[Candidate] = None
    ranking: Optional[Ranking] = None
    reason: str
    score: Optional[float] = None
    matchTier: Optional[str] = None
    feedback: Optional[str] = None
    strengths: List[str] = Field(default_factory=list)
    missingKeywords: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    providerUsed: str = "ai"
    fallbackUsed: bool = False
    warnings: List[str] = Field(default_factory=list)
    application: Optional[Dict[str, Any]] = None
    score_mode: Optional[str] = None
    confidence: Optional[float] = None
    components: Dict[str, Any] = Field(default_factory=dict)
    tool_evidence: List[Dict[str, Any]] = Field(default_factory=list)
    verification_summary: Dict[str, Any] = Field(default_factory=dict)
    fallback_reason: Optional[str] = None
    limitations: List[str] = Field(default_factory=list)
    report: Optional[Dict[str, Any]] = None
    google_doc_status: Optional[Dict[str, Any]] = None
    email_status: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    authorization_required: bool = False
    oauth_url: Optional[str] = None
    pending_evaluation_id: Optional[str] = None
    message: Optional[str] = None
    google_oauth_status: Optional[Dict[str, Any]] = None


class HrRegistrationRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    company: str = Field(..., min_length=1, max_length=160)
    title: str = Field(..., min_length=1, max_length=120)


class EmailOtpRequest(BaseModel):
    email: EmailStr
    role: Optional[str] = Field(default="candidate", max_length=20)
    display_name: Optional[str] = Field(default=None, max_length=120)
    full_name: Optional[str] = Field(default=None, max_length=120)
    company: Optional[str] = Field(default=None, max_length=160)
    title: Optional[str] = Field(default=None, max_length=120)


class VerifyEmailOtpRequest(EmailOtpRequest):
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    password: str = Field(..., min_length=6, max_length=128)


class EmailOtpPublicResponse(BaseModel):
    success: bool
    email: str
    message: str
    expires_at: Optional[datetime] = None
    cooldown_seconds: Optional[int] = None
    email_verified: bool = False
    signup_status: str = "pending_verification"
    custom_token: Optional[str] = None

class ChatRequest(BaseModel):
    session_id: str
    candidate_id: str = Field(..., description="ID of the real candidate being discussed.")
    job_id: str = Field(..., description="ID of the job the candidate applied for.")
    message: str
    history: List[Dict[str, str]] = Field(default_factory=list)

class ChatResponse(BaseModel):
    response: str
    updated_history: List[Dict[str, str]]

class GitHubProjectRequest(BaseModel):
    repository_url: str = Field(..., description="Public GitHub repository URL.")
    description: Optional[str] = Field(default=None, description="Optional project description.")

# ========================================================
# ENDPOINTS
# ========================================================

def safe_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


CANDIDATE_VISIBLE_JOB_STATUSES = {"OPEN", "ACTIVE", "PUBLISHED"}


def is_candidate_visible_job(job: Job) -> bool:
    return (job.status or "OPEN").upper() in CANDIDATE_VISIBLE_JOB_STATUSES


def match_tier_from_score(score: float) -> str:
    if score >= 85:
        return "High"
    if score >= 65:
        return "Medium"
    return "Low"


def public_resume_score_payload(result_state: Dict[str, Any]) -> Dict[str, Any]:
    ranking = result_state.get("ranking")
    if not ranking:
        errors = result_state.get("errors") or []
        detail = "Resume analysis completed but no score was generated."
        if errors:
            detail = f"{detail} {'; '.join(str(item) for item in errors[-3:])}"
        raise safe_error(status.HTTP_502_BAD_GATEWAY, "RESUME_SCORE_MISSING", detail)
    score = max(0.0, min(float(ranking.final_score), 100.0))
    match_eval = result_state.get("job_match_evaluation")
    tech_eval = result_state.get("technical_evaluation")
    missing_keywords = list(getattr(match_eval, "skill_gap", []) or [])
    strengths = list(getattr(tech_eval, "technical_strengths", []) or [])
    feedback = ranking.reason or f"Resume scored {score:.1f}/100 against the selected job description."
    return {
        "score": score,
        "matchTier": match_tier_from_score(score),
        "feedback": feedback,
        "strengths": strengths,
        "missingKeywords": missing_keywords,
        "recommendations": missing_keywords[:5],
        "providerUsed": result_state.get("provider_used") or "ai",
        "fallbackUsed": bool(result_state.get("fallback_used", False)),
        "warnings": list(result_state.get("warnings") or []),
        "score_mode": result_state.get("score_mode") or (result_state.get("scoring") or {}).get("score_mode"),
        "confidence": (result_state.get("scoring") or {}).get("confidence") or getattr(ranking, "confidence", None),
        "components": (result_state.get("scoring") or {}).get("components") or {},
        "tool_evidence": list(result_state.get("tool_evidence") or []),
        "verification_summary": {
            "verified": len([item for item in (result_state.get("tool_evidence") or []) if item.get("status") == "verified"]),
            "partial": len([item for item in (result_state.get("tool_evidence") or []) if item.get("status") in {"partially_verified", "unauthorized"}]),
            "failed": len([item for item in (result_state.get("tool_evidence") or []) if item.get("status") in {"failed", "unreachable"}]),
        },
        "fallback_reason": result_state.get("fallback_reason"),
        "limitations": list((result_state.get("scoring") or {}).get("limitations") or []),
        "report": result_state.get("report"),
        "google_doc_status": result_state.get("google_doc_status"),
        "email_status": result_state.get("email_status"),
    }


COMMON_RESUME_WORDS = {
    "and", "or", "the", "a", "an", "to", "of", "in", "for", "with", "on", "at", "by",
    "role", "job", "description", "candidate", "experience", "years", "team", "work",
    "skills", "required", "preferred", "responsibilities", "requirements",
}


def resume_keywords(text: str) -> List[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{2,}", (text or "").lower())
    seen = set()
    keywords = []
    for word in words:
        clean = word.strip(".,;:()[]{}")
        if clean in COMMON_RESUME_WORDS or clean in seen:
            continue
        seen.add(clean)
        keywords.append(clean)
    return keywords[:80]


async def deterministic_resume_score_state(raw_resume_text: str, job_description: str, warnings: List[str]) -> Dict[str, Any]:
    resume_text = raw_resume_text or ""
    links = extract_resume_links(resume_text)
    classified = classify_links(links)
    
    tasks = create_tool_tasks(classified)
    tool_evidence = await run_tool_tasks(tasks, None)
    
    intelligence = deterministic_resume_intelligence(resume_text, None, classified, warnings)
    state: Dict[str, Any] = {
        "raw_resume_text": resume_text,
        "job_description": job_description,
        "candidate": None,
        "extracted_links": links,
        "classified_links": classified,
        "resume_intelligence": intelligence,
        "tool_evidence": tool_evidence,
        "fallback_used": True,
        "fallback_reason": warnings[-1] if warnings else "AI workflow unavailable; evidence-based deterministic fallback used.",
    }
    scoring = score_resume_evidence(state)
    state["scoring"] = scoring
    state["score_mode"] = scoring.get("score_mode", "degraded_fallback")
    state["provider_used"] = "deterministic"
    state["warnings"] = warnings
    state.update(build_evaluations_from_score(state, scoring))
    legacy_feedback_prefix = f"Fallback score ({state['score_mode']}): {state['ranking'].final_score}/100. "
    state["ranking"].reason = legacy_feedback_prefix + state["ranking"].reason
    state["report"] = {
        "summary": state["ranking"].reason,
        "score_mode": state["score_mode"],
        "components": scoring.get("components") or {},
        "limitations": scoring.get("limitations") or [],
        "tool_evidence": tool_evidence,
    }
    state["google_doc_status"] = {"status": "skipped", "reason": "fallback_or_disabled"}
    state["email_status"] = {"status": "skipped", "reason": "fallback_or_disabled"}
    return state


def google_authorization_required_payload(pending_record: Dict[str, Any], oauth_status: Dict[str, Any]) -> EvaluationResponse:
    pending_id = pending_record["pending_evaluation_id"]
    message = "Google authorization is required to continue verification."
    return EvaluationResponse(
        success=False,
        candidate=None,
        ranking=None,
        reason=message,
        status="authorization_required",
        authorization_required=True,
        oauth_url=_oauth_start_url(pending_id),
        pending_evaluation_id=pending_id,
        message=message,
        google_oauth_status=oauth_status,
        providerUsed="pending_google_auth",
        fallbackUsed=False,
        warnings=[],
    )


def _candidate_settings_root() -> Path:
    root = Path(settings.CANDIDATE_SETTINGS_STORAGE_DIR)
    if not root.is_absolute():
        root = Path(__file__).resolve().parent.parent / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def _candidate_settings_file_path(owner_uid: str, kind: str, storage_key: str) -> Path:
    safe_key = Path(storage_key).name
    root = _candidate_settings_root() / owner_uid / kind
    root.mkdir(parents=True, exist_ok=True)
    return root / safe_key


def _candidate_settings_existing_file_path(owner_uid: str, kind: str, storage_key: str) -> Path:
    safe_key = Path(storage_key).name
    root = _candidate_settings_root() / owner_uid / kind
    return root / safe_key


def _content_disposition(disposition: str, filename: str) -> str:
    safe_name = sanitize_filename(filename or "download")
    return f"{disposition}; filename*=UTF-8''{quote(safe_name)}"


async def _store_candidate_settings_upload(
    owner_uid: str,
    kind: str,
    file: UploadFile,
    allowed_content_types: set[str],
    allowed_suffixes: set[str],
    max_bytes: int,
) -> CandidateStoredFilePublic:
    original_filename = sanitize_filename(file.filename or f"{kind}-upload")
    suffix = Path(original_filename).suffix.lower()
    content_type = (file.content_type or "").lower()
    if suffix not in allowed_suffixes or content_type not in allowed_content_types:
        raise safe_error(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "UNSUPPORTED_FILE_TYPE", "Unsupported file type.")

    storage_key = f"{uuid.uuid4().hex}{suffix}"
    target_path = _candidate_settings_file_path(owner_uid, kind, storage_key)
    total = 0
    try:
        with target_path.open("wb") as handle:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    handle.close()
                    target_path.unlink(missing_ok=True)
                    raise safe_error(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "FILE_TOO_LARGE", "Uploaded file is too large.")
                handle.write(chunk)
    finally:
        await file.close()

    return CandidateStoredFilePublic(
        original_filename=original_filename,
        content_type=content_type or "application/octet-stream",
        size_bytes=total,
        uploaded_at=datetime.now(timezone.utc),
        storage_key=storage_key,
        parsed_status="stored",
    )


SYNTHETIC_APPLICATION_IDENTITIES = {
    "resume playground candidate",
    "candidate@example.com",
    "unknown candidate",
    "test candidate",
}


def _candidate_application_identity(principal: AuthenticatedPrincipal, candidate_settings: CandidateSettingsPublic) -> Dict[str, Any]:
    profile = candidate_settings.profile
    account = candidate_settings.account
    email = str(account.email or principal.email or "").strip().lower()
    if not email or email in SYNTHETIC_APPLICATION_IDENTITIES:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "INVALID_CANDIDATE_EMAIL", "A valid authenticated email is required before applying.")
    name = (
        (profile.full_name or "").strip()
        or (profile.display_name or "").strip()
        or (principal.display_name or "").strip()
        or email.split("@", 1)[0].replace(".", " ").replace("_", " ").title()
    )
    if not name or name.strip().lower() in SYNTHETIC_APPLICATION_IDENTITIES:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "INVALID_CANDIDATE_NAME", "A valid candidate profile name is required before applying.")
    if not candidate_settings.profile_completed or not candidate_settings.onboarding_completed:
        raise safe_error(status.HTTP_409_CONFLICT, "PROFILE_INCOMPLETE", "Complete your profile before applying for this role.")
    return {
        "name": name,
        "email": email,
        "phone": profile.phone_number,
        "location": profile.location,
        "headline": profile.professional_headline,
    }


RESUME_EXTRACTION_PARSER_VERSION = "pdf-tool-v1"


def _validate_pdf_bytes(content: bytes) -> None:
    if not content or content[:5] != b"%PDF-":
        raise safe_error(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "INVALID_PDF", "Uploaded resume is not a valid PDF file.")


def _normalize_resume_text(text: str) -> str:
    normalized = re.sub(r"\r\n?", "\n", text or "")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def _resume_section_between(text: str, start_patterns: List[str], stop_patterns: List[str]) -> List[str]:
    lower = text.lower()
    starts = [lower.find(pattern) for pattern in start_patterns if lower.find(pattern) != -1]
    if not starts:
        return []
    start = min(starts)
    tail = text[start:]
    lower_tail = tail.lower()
    stops = [lower_tail.find(pattern) for pattern in stop_patterns if lower_tail.find(pattern) > 0]
    section = tail[:min(stops)] if stops else tail
    lines = [line.strip(" -:\t") for line in section.splitlines()[1:] if line.strip(" -:\t")]
    return lines[:20]


def _extract_structured_resume_sections(text: str) -> Dict[str, Any]:
    normalized = _normalize_resume_text(text)
    lines = [line.strip() for line in normalized.splitlines() if line.strip()]
    email_match = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", normalized)
    phone_match = re.search(r"(?:\+?\d[\d\s().-]{7,}\d)", normalized)
    link_matches = re.findall(r"https?://[^\s)>\]]+|(?:github|linkedin)\.com/[^\s)>\]]+", normalized, flags=re.IGNORECASE)
    section_stops = ["education", "skills", "experience", "work experience", "projects", "certifications", "certificates", "links", "achievements"]
    skills_text = " ".join(_resume_section_between(normalized, ["skills", "technical skills"], [item for item in section_stops if item != "skills"]))
    skills = [item.strip(" .") for item in re.split(r"[,|;/•\n]", skills_text) if item.strip(" .")]
    return {
        "name": lines[0][:120] if lines else "",
        "email": email_match.group(0) if email_match else "",
        "phone": phone_match.group(0).strip() if phone_match else "",
        "education": _resume_section_between(normalized, ["education"], [item for item in section_stops if item != "education"]),
        "skills": skills[:50],
        "experience": _resume_section_between(normalized, ["experience", "work experience"], [item for item in section_stops if item not in {"experience", "work experience"}]),
        "projects": _resume_section_between(normalized, ["projects", "project experience"], [item for item in section_stops if item != "projects"]),
        "certifications": _resume_section_between(normalized, ["certifications", "certificates"], [item for item in section_stops if item not in {"certifications", "certificates"}]),
        "links": list(dict.fromkeys(link_matches))[:20],
    }


def _resume_extraction_payload(raw_text: str, warnings: Optional[List[str]] = None) -> Dict[str, Any]:
    normalized = _normalize_resume_text(raw_text)
    warning_items = list(warnings or [])
    if not normalized:
        warning_items.append("No readable text was extracted from the PDF.")
    structured = _extract_structured_resume_sections(normalized)
    has_sections = any(structured.get(key) for key in ("email", "phone", "education", "skills", "experience", "projects", "certifications", "links"))
    status_value = "READY" if normalized and has_sections else "PARTIAL" if normalized else "FAILED"
    return {
        "extraction_status": status_value,
        "parsed_status": status_value,
        "parser_version": RESUME_EXTRACTION_PARSER_VERSION,
        "extracted_chars": len(normalized),
        "extracted_plain_text": normalized[:50000],
        "extracted_text_preview": normalized[:2000],
        "extracted_structured_sections": structured,
        "extraction_warnings": warning_items,
    }


def _store_application_resume_snapshot(
    owner_uid: str,
    original_filename: str,
    source_path: str,
    content_type: str,
    size_bytes: int,
    extraction: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    safe_name = sanitize_filename(original_filename or "application-resume.pdf")
    if Path(safe_name).suffix.lower() != ".pdf":
        raise safe_error(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "UNSUPPORTED_FILE_TYPE", "Please upload a PDF resume.")
    storage_key = f"{uuid.uuid4().hex}.pdf"
    target_path = _candidate_settings_file_path(owner_uid, "application_resumes", storage_key)
    digest = hashlib.sha256()
    with open(source_path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    shutil.copyfile(source_path, target_path)
    now = datetime.now(timezone.utc)
    extraction_payload = extraction or _resume_extraction_payload("")
    return {
        "original_filename": safe_name,
        "content_type": content_type or "application/pdf",
        "size_bytes": size_bytes,
        "uploaded_at": now,
        "submitted_at": now,
        "storage_key": storage_key,
        "checksum_sha256": digest.hexdigest(),
        **extraction_payload,
    }


async def _application_resume_response(owner_uid: str, resume: Dict[str, Any], disposition: str) -> FileResponse:
    storage_key = resume.get("storage_key")
    if not storage_key:
        raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_NOT_FOUND", "Application resume was not found.")
    content_type = (resume.get("content_type") or "application/pdf").lower()
    if content_type not in {"application/pdf", "application/octet-stream", ""}:
        raise safe_error(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "INVALID_RESUME_FILE", "Stored application resume is not a PDF.")
    path = _candidate_settings_existing_file_path(owner_uid, "application_resumes", storage_key)
    if not path.is_file():
        raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_FILE_MISSING", "Application resume file is unavailable.")
    with path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise safe_error(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "INVALID_RESUME_FILE", "Stored application resume is not a valid PDF.")
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": _content_disposition(disposition, resume.get("original_filename") or "application-resume.pdf"),
            "Cache-Control": "private, no-store",
        },
    )


def _require_project_dependencies() -> None:
    if db_service.db is None:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    try:
        project_storage.ensure_ready()
    except ProjectStorageError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project storage is currently unavailable.")


def _public_project(project: CandidateProject) -> CandidateProjectPublic:
    public_data = project.model_dump(exclude={"owner_session_id", "storage_key"})
    return CandidateProjectPublic(**public_data)


def _public_analysis(analysis: CandidateProjectAnalysis) -> CandidateProjectAnalysisPublic:
    public_data = analysis.model_dump(exclude={"owner_session_id"})
    return CandidateProjectAnalysisPublic(**public_data)


def _public_architecture_diagram_set(diagram_set) -> ArchitectureDiagramSetPublic:
    public_data = diagram_set.model_dump(exclude={"owner_session_id"})
    return ArchitectureDiagramSetPublic(**public_data)


def _public_lesson(lesson: ProjectLesson) -> ProjectLessonPublic:
    public_data = lesson.model_dump(exclude={"knowledge_check"})
    public_data["knowledge_check"] = LessonKnowledgeCheckPublic(
        questions=[
            LessonQuestionPublic(
                id=question.id,
                question_type=question.question_type,
                prompt=question.prompt,
                options=question.options,
            )
            for question in lesson.knowledge_check.questions
        ]
    )
    return ProjectLessonPublic(**public_data)


def _public_learning_path(path: ProjectLearningPath) -> ProjectLearningPathPublic:
    modules = [
        ProjectLearningModulePublic(
            id=module.id,
            order=module.order,
            title=module.title,
            description=module.description,
            lessons=[_public_lesson(lesson) for lesson in module.lessons],
        )
        for module in path.modules
    ]
    public_data = path.model_dump(exclude={"owner_session_id", "modules"})
    public_data["modules"] = modules
    return ProjectLearningPathPublic(**public_data)


def _public_progress(progress) -> ProjectLearningProgressPublic:
    public_data = progress.model_dump(exclude={"owner_session_id"})
    return ProjectLearningProgressPublic(**public_data)


def _public_attempt(attempt) -> LessonAttemptPublic:
    public_data = attempt.model_dump(exclude={"owner_session_id"})
    return LessonAttemptPublic(**public_data)


def _public_mentor_conversation(conversation: ProjectMentorConversation) -> ProjectMentorConversationPublic:
    public_data = conversation.model_dump(exclude={"owner_session_id"})
    return ProjectMentorConversationPublic(**public_data)


def _mentor_conversation_summary(conversation: ProjectMentorConversation) -> ProjectMentorConversationSummary:
    preview = ""
    if conversation.messages:
        preview = conversation.messages[-1].content[:160]
    return ProjectMentorConversationSummary(
        id=conversation.id,
        title=conversation.title,
        last_message_preview=preview,
        message_count=len(conversation.messages),
        updated_at=conversation.updated_at,
        last_message_at=conversation.last_message_at,
    )


def _public_interview_session(session: ProjectInterviewSession) -> ProjectInterviewSessionPublic:
    turns = [
        ProjectInterviewTurnPublic(
            question=project_interview.public_question(turn.question),
            answer=turn.answer,
            evaluation=_public_interview_evaluation(turn.evaluation),
            created_at=turn.created_at,
            answered_at=turn.answered_at,
        )
        for turn in session.turns
    ]
    public_data = session.model_dump(exclude={"owner_session_id", "question_plan", "turns", "current_question"})
    public_data["turns"] = turns
    public_data["current_question"] = project_interview.public_question(session.current_question)
    return ProjectInterviewSessionPublic(**public_data)


def _public_interview_evaluation(evaluation: ProjectInterviewEvaluation | None) -> ProjectInterviewEvaluationPublic | None:
    if not evaluation:
        return None
    data = evaluation.model_dump(exclude={"follow_up_question"})
    data["follow_up_question"] = project_interview.public_question(evaluation.follow_up_question)
    return ProjectInterviewEvaluationPublic(**data)


def _interview_session_summary(session: ProjectInterviewSession) -> ProjectInterviewSessionSummary:
    return ProjectInterviewSessionSummary(
        id=session.id,
        status=session.status,
        difficulty=session.config.difficulty,
        focus_area=session.config.focus_area,
        question_count=session.question_count,
        answered_count=session.answered_count,
        completed_primary_count=session.completed_primary_count,
        overall_score=session.final_report.overall_score if session.final_report else None,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _public_general_interview_evaluation(evaluation: GeneralInterviewEvaluation | None) -> GeneralInterviewEvaluationPublic | None:
    if not evaluation:
        return None
    data = evaluation.model_dump(exclude={"follow_up_question"})
    data["follow_up_question"] = general_interview.public_question(evaluation.follow_up_question)
    return GeneralInterviewEvaluationPublic(**data)


def _public_general_interview_session(session: GeneralInterviewSession) -> GeneralInterviewSessionPublic:
    turns = [
        GeneralInterviewTurnPublic(
            question=general_interview.public_question(turn.question),
            answer=turn.answer,
            evaluation=_public_general_interview_evaluation(turn.evaluation),
            created_at=turn.created_at,
            answered_at=turn.answered_at,
        )
        for turn in session.turns
    ]
    public_data = session.model_dump(exclude={"owner_session_id", "question_plan", "turns", "current_question", "config"})
    config_data = session.config.model_dump(exclude={"resume_text"})
    public_data["config"] = GeneralInterviewConfig(**config_data)
    public_data["turns"] = turns
    public_data["current_question"] = general_interview.public_question(session.current_question)
    return GeneralInterviewSessionPublic(**public_data)


def _general_interview_summary(session: GeneralInterviewSession) -> GeneralInterviewSessionSummary:
    return GeneralInterviewSessionSummary(
        id=session.id,
        status=session.status,
        interview_type=session.config.interview_type,
        interview_mode=session.config.interview_mode,
        role=session.config.role,
        difficulty=session.config.difficulty,
        primary_question_count=session.primary_question_count,
        answered_primary_questions=session.answered_primary_questions,
        overall_score=session.final_report.overall_score if session.final_report else None,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _storage_exception_to_http(error: ProjectStorageError) -> HTTPException:
    status_code = getattr(error, "status_code", status.HTTP_400_BAD_REQUEST)
    return safe_error(status_code, getattr(error, "code", "ARCHIVE_EXTRACTION_FAILED"), error.public_message)


async def _stream_upload_to_temp(file: UploadFile, original_filename: str) -> str:
    suffix = ".zip" if original_filename.lower().endswith(".zip") else ""
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    temp_path = temp_file.name
    total = 0
    try:
        with temp_file:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > project_storage.max_upload_bytes:
                    raise ProjectSizeLimitError("Project ZIP exceeds the configured 500 MB upload limit.", "ZIP_TOO_LARGE")
                temp_file.write(chunk)
        return temp_path
    except Exception:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


async def _run_project_analysis_background(analysis_id: str, project_id: str, owner_session_id: str) -> None:
    safe_message = "Project analysis failed. Please retry or upload a smaller project."
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        analysis = await db_service.get_project_analysis(owner_session_id, project_id, analysis_id)
        if not project or not analysis:
            return

        analysis.status = "ANALYZING"
        analysis.updated_at = datetime.now(timezone.utc)
        await db_service.update_project_analysis(analysis)
        project.status = "ANALYZING"
        project.updated_at = datetime.now(timezone.utc)
        await db_service.update_candidate_project(owner_session_id, project)

        project_root = project_storage.get_project_root(project.storage_key)
        completed = await asyncio.wait_for(
            project_analyzer.analyze(project, project_root, use_ai=True),
            timeout=max(settings.PROJECT_ANALYSIS_JOB_TIMEOUT_SECONDS, 1),
        )
        completed.id = analysis.id
        completed.created_at = analysis.created_at
        completed.updated_at = datetime.now(timezone.utc)
        completed.owner_uid = owner_session_id
        completed.owner_session_id = ""
        if not completed.completed_at:
            completed.completed_at = datetime.now(timezone.utc)
        updated_analysis = await db_service.update_project_analysis(completed)
        if not updated_analysis:
            raise RuntimeError("analysis_persistence_failed")

        project.status = "ANALYZED"
        project.updated_at = datetime.now(timezone.utc)
        project.error_message = None
        updated_project = await db_service.update_candidate_project(owner_session_id, project)
        if not updated_project:
            raise RuntimeError("project_status_persistence_failed")
    except asyncio.TimeoutError:
        logger.error("Candidate project analysis timed out.")
        await _mark_project_analysis_failed(owner_session_id, project_id, analysis_id, "Project analysis timed out. Please retry.")
    except Exception:
        logger.exception("Candidate project analysis failed.")
        await _mark_project_analysis_failed(owner_session_id, project_id, analysis_id, safe_message)


def _analysis_is_stale(analysis: CandidateProjectAnalysis | None) -> bool:
    if not analysis or analysis.status not in {"QUEUED", "ANALYZING", "IN_PROGRESS"}:
        return False
    timestamp = analysis.updated_at or analysis.created_at
    if not timestamp:
        return False
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - timestamp > timedelta(seconds=max(settings.PROJECT_ANALYSIS_STALE_AFTER_SECONDS, 1))


async def _mark_project_analysis_failed(owner_session_id: str, project_id: str, analysis_id: str | None, message: str) -> None:
    try:
        analysis = await db_service.get_project_analysis(owner_session_id, project_id, analysis_id) if analysis_id else await db_service.get_latest_project_analysis(owner_session_id, project_id)
        if analysis:
            analysis.status = "FAILED"
            analysis.error_message = message
            analysis.updated_at = datetime.now(timezone.utc)
            analysis.completed_at = datetime.now(timezone.utc)
            await db_service.update_project_analysis(analysis)
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if project:
            project.status = "ANALYSIS_FAILED"
            project.error_message = message
            project.updated_at = datetime.now(timezone.utc)
            await db_service.update_candidate_project(owner_session_id, project)
    except Exception:
        logger.exception("Failed to persist project analysis failure state.")

@app.get("/health", status_code=status.HTTP_200_OK, tags=["System"])
async def health_check():
    """
    Basic health check API to verify services are operational.
    """
    database_health = await db_service.verify_connection()
    degraded = not (
        database_health["database_reachable"]
        and database_health["database_authenticated"]
        and database_health["database_indexes_ready"]
    )
    return {
        "status": "degraded" if degraded else "healthy",
        "app_name": "HireStack API",
        **database_health,
    }


def _require_local_google_oauth_request(request: Request) -> None:
    host = request.client.host if request.client else ""
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Google OAuth setup is local-only.")


def _google_oauth_flow(scopes: Optional[List[str]] = None):
    from google_auth_oauthlib.flow import Flow

    credentials_path = google_credentials_path()
    if not credentials_path.exists():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google credentials.json is missing.")
    oauth_scopes = scopes if scopes is not None else required_google_scopes()
    if not oauth_scopes:
        oauth_scopes = required_google_scopes()
    return Flow.from_client_secrets_file(
        str(credentials_path),
        scopes=oauth_scopes,
        redirect_uri=settings.GOOGLE_REDIRECT_URI,
        autogenerate_code_verifier=False,
    )


def _oauth_start_url(pending_evaluation_id: Optional[str] = None) -> str:
    query = {}
    if pending_evaluation_id:
        query["pending_evaluation_id"] = pending_evaluation_id
    suffix = f"?{urlencode(query)}" if query else ""
    return f"http://localhost:8000/auth/google/start{suffix}"


def _frontend_oauth_redirect(path: str, params: Dict[str, str]) -> str:
    safe_path = path if path.startswith("/") else "/candidate/playground"
    query = urlencode(params)
    return f"{settings.FRONTEND_URL.rstrip('/')}{safe_path}?{query}"


@app.get("/auth/google/status", tags=["System"])
async def google_oauth_status(request: Request):
    _require_local_google_oauth_request(request)
    return get_google_oauth_status(refresh_if_possible=True)


@app.get("/auth/google/start", tags=["System"])
async def start_google_oauth(request: Request, pending_evaluation_id: Optional[str] = Query(default=None)):
    _require_local_google_oauth_request(request)
    logger.info("[GOOGLE_AUTH] OAuth start requested.")
    if pending_evaluation_id:
        try:
            load_pending_evaluation(pending_evaluation_id)
        except PendingEvaluationError:
            return HTMLResponse(
                "<!doctype html><html><body><h1>Google authorization cannot start</h1>"
                "<p>The pending resume evaluation was not found or has expired.</p></body></html>",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
    scopes = required_google_scopes()
    if not scopes:
        return RedirectResponse(_frontend_oauth_redirect("/candidate/playground", {"google_auth": "not_required"}))
    oauth_state = create_oauth_state(pending_evaluation_id)
    flow = _google_oauth_flow()
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        state=oauth_state,
    )
    logger.info("[GOOGLE_AUTH] OAuth start created.")
    return RedirectResponse(auth_url)


@app.get("/auth/google/callback", response_class=HTMLResponse, tags=["System"])
async def google_oauth_callback(
    request: Request,
    code: str = Query(default=""),
    error: str = Query(default=""),
    state: str = Query(default=""),
):
    _require_local_google_oauth_request(request)
    logger.info("[GOOGLE_AUTH] Callback received.")
    pending_id = None
    return_path = "/candidate/playground"
    try:
        state_record = consume_oauth_state(state)
        pending_id = state_record.get("pending_evaluation_id")
        if pending_id:
            pending = load_pending_evaluation(pending_id)
            return_path = pending.get("frontend_return_path") or return_path
    except PendingEvaluationError:
        if not code:
            return HTMLResponse(
                "<!doctype html><html><body><h1>Google authorization failed</h1>"
                "<p>The authorization state was invalid or expired. Please retry the resume analysis.</p></body></html>",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        logger.warning("[GOOGLE_AUTH] OAuth state was invalid or expired; continuing token creation without pending evaluation.")
    if error:
        return RedirectResponse(_frontend_oauth_redirect(return_path, {"google_auth": "denied", **({"pending_evaluation_id": pending_id} if pending_id else {})}))
    if not code:
        return RedirectResponse(_frontend_oauth_redirect(return_path, {"google_auth": "failed", "reason": "missing_code", **({"pending_evaluation_id": pending_id} if pending_id else {})}))
    try:
        flow = _google_oauth_flow()
        flow.fetch_token(code=code)
        token_path = google_token_path()
        token_path.write_text(flow.credentials.to_json(), encoding="utf-8")
        oauth_status = get_google_oauth_status(refresh_if_possible=False)
        if not oauth_status.get("token_file_exists") or oauth_status.get("token_missing_scopes"):
            return RedirectResponse(_frontend_oauth_redirect(return_path, {"google_auth": "failed", "reason": "missing_scopes", **({"pending_evaluation_id": pending_id} if pending_id else {})}))
        logger.info("[GOOGLE_AUTH] Token stored successfully.")
        logger.info("[GOOGLE_AUTH] Required scopes verified.")
        return RedirectResponse(_frontend_oauth_redirect(return_path, {"google_auth": "success", **({"pending_evaluation_id": pending_id} if pending_id else {})}))
    except Exception:
        logger.exception("[GOOGLE_AUTH] Authorization code exchange failed.")
        return RedirectResponse(_frontend_oauth_redirect(return_path, {"google_auth": "failed", "reason": "callback_failed", **({"pending_evaluation_id": pending_id} if pending_id else {})}))


@app.get(f"{settings.API_V1_STR}/auth/me", response_model=AuthenticatedUserPublic, tags=["Authentication"])
async def get_auth_me(current_user: AuthenticatedPrincipal = Depends(get_authenticated_user)):
    return AuthenticatedUserPublic(
        uid=current_user.uid,
        email=current_user.email,
        display_name=current_user.display_name,
        photo_url=current_user.photo_url,
        role=current_user.role,
        email_verified=current_user.email_verified,
        phone_verified=current_user.phone_verified,
        signup_status=current_user.signup_status,
        onboarding_completed=current_user.onboarding_completed,
    )


def _otp_http_error(exc: EmailOtpError) -> HTTPException:
    return safe_error(
        getattr(exc, "status_code", status.HTTP_400_BAD_REQUEST),
        getattr(exc, "code", "OTP_INVALID"),
        getattr(exc, "public_message", "Verification code could not be accepted."),
    )


@app.post(f"{settings.API_V1_STR}/auth/start-email-otp", response_model=EmailOtpPublicResponse, tags=["Authentication"])
async def start_email_otp(
    payload: EmailOtpRequest,
    request: Request,
):
    email = normalize_email(payload.email)
    if not email:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "EMAIL_REQUIRED", "A valid email is required.")
    try:
        db_service.require_ready()
        if await db_service.app_user_email_exists(email) or firebase_auth_service.email_exists(email):
            raise safe_error(status.HTTP_409_CONFLICT, "ACCOUNT_EXISTS", "An account already exists for this email.")
        safe_role = payload.role if payload.role in {"candidate", "hr"} else "candidate"
        if safe_role == "hr" and settings.firebase_hr_emails and email not in settings.firebase_hr_emails:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This email is not authorized for HR registration.")
        signup_metadata = {
            "role": safe_role,
            "display_name": (payload.display_name or payload.full_name or "").strip(),
            "full_name": (payload.full_name or payload.display_name or "").strip(),
            "company": (payload.company or "").strip(),
            "title": (payload.title or "").strip(),
        }
        result = await create_and_send_signup_otp(
            db_service.db,
            email,
            signup_metadata=signup_metadata,
            request_ip=request.client.host if request.client else "",
        )
        return EmailOtpPublicResponse(
            success=True,
            email=result["email"],
            expires_at=result["expires_at"],
            cooldown_seconds=result["cooldown_seconds"],
            message="Verification code sent.",
        )
    except EmailOtpError as exc:
        raise _otp_http_error(exc)
    except FirebaseAuthUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_detail)
    except FirebaseAuthError:
        raise safe_error(status.HTTP_409_CONFLICT, "ACCOUNT_EXISTS", "An account already exists for this email.")


@app.post(f"{settings.API_V1_STR}/auth/resend-email-otp", response_model=EmailOtpPublicResponse, tags=["Authentication"])
async def resend_email_otp(payload: EmailOtpRequest, request: Request):
    try:
        db_service.require_ready()
        email = normalize_email(payload.email)
        if await db_service.app_user_email_exists(email) or firebase_auth_service.email_exists(email):
            raise safe_error(status.HTTP_409_CONFLICT, "ACCOUNT_EXISTS", "An account already exists for this email.")
        safe_role = payload.role if payload.role in {"candidate", "hr"} else "candidate"
        if safe_role == "hr" and settings.firebase_hr_emails and email not in settings.firebase_hr_emails:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This email is not authorized for HR registration.")
        result = await create_and_send_signup_otp(
            db_service.db,
            email,
            signup_metadata={
                "role": safe_role,
                "display_name": (payload.display_name or payload.full_name or "").strip(),
                "full_name": (payload.full_name or payload.display_name or "").strip(),
                "company": (payload.company or "").strip(),
                "title": (payload.title or "").strip(),
            },
            request_ip=request.client.host if request.client else "",
        )
        return EmailOtpPublicResponse(
            success=True,
            email=result["email"],
            expires_at=result["expires_at"],
            cooldown_seconds=result["cooldown_seconds"],
            message="Verification code sent.",
        )
    except EmailOtpError as exc:
        raise _otp_http_error(exc)
    except FirebaseAuthUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_detail)


@app.post(f"{settings.API_V1_STR}/auth/verify-email-otp", response_model=EmailOtpPublicResponse, tags=["Authentication"])
async def verify_email_otp(payload: VerifyEmailOtpRequest):
    try:
        db_service.require_ready()
        email = normalize_email(payload.email)
        otp_result = await verify_signup_otp(db_service.db, email, payload.otp)
        if await db_service.app_user_email_exists(email) or firebase_auth_service.email_exists(email):
            raise safe_error(status.HTTP_409_CONFLICT, "ACCOUNT_EXISTS", "An account already exists for this email.")
        metadata = otp_result.get("signup_metadata") or {}
        role = payload.role if payload.role in {"candidate", "hr"} else metadata.get("role", "candidate")
        role = role if role in {"candidate", "hr"} else "candidate"
        if role == "hr" and settings.firebase_hr_emails and email not in settings.firebase_hr_emails:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This email is not authorized for HR registration.")
        display_name = (payload.display_name or payload.full_name or metadata.get("display_name") or metadata.get("full_name") or "").strip()
        firebase_user = firebase_auth_service.create_email_password_user(
            email=email,
            password=payload.password,
            display_name=display_name or None,
        )
        try:
            await db_service.create_app_user_after_email_otp(
                firebase_uid=firebase_user.uid,
                email=email,
                display_name=display_name or email,
                role=role,
                hr_profile={
                    "full_name": (payload.full_name or metadata.get("full_name") or display_name).strip(),
                    "company": (payload.company or metadata.get("company") or "").strip(),
                    "title": (payload.title or metadata.get("title") or "").strip(),
                } if role == "hr" else None,
            )
        except Exception:
            firebase_auth_service.delete_user(firebase_user.uid)
            raise
        await mark_signup_otp_used(db_service.db, otp_result["otp_id"])
        custom_token = firebase_auth_service.create_custom_token(firebase_user.uid)
        return EmailOtpPublicResponse(
            success=True,
            email=email,
            email_verified=True,
            signup_status="active",
            custom_token=custom_token,
            message="Email verified.",
        )
    except EmailOtpError as exc:
        raise _otp_http_error(exc)
    except FirebaseAuthUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.public_detail)
    except FirebaseAuthError:
        raise safe_error(status.HTTP_409_CONFLICT, "ACCOUNT_EXISTS", "An account already exists for this email.")
    except ValueError:
        raise safe_error(status.HTTP_409_CONFLICT, "ACCOUNT_EXISTS", "An account already exists for this email.")


@app.post(f"{settings.API_V1_STR}/auth/hr/register", response_model=AuthenticatedUserPublic, tags=["Authentication"])
async def register_hr_account(
    payload: HrRegistrationRequest,
    current_user: AuthenticatedPrincipal = Depends(get_authenticated_user),
):
    if settings.firebase_hr_emails and (not current_user.email or current_user.email.lower() not in settings.firebase_hr_emails):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This email is not authorized for HR registration.")
    try:
        user = await db_service.register_hr_user(
            current_user,
            full_name=payload.full_name,
            company=payload.company,
            title=payload.title,
        )
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database persistence is currently unavailable.")
    return AuthenticatedUserPublic(
        uid=current_user.uid,
        email=user.email,
        display_name=user.display_name,
        photo_url=user.photo_url,
        role=user.role,
        email_verified=user.email_verified,
        phone_verified=user.phone_verified,
        signup_status=user.signup_status,
        onboarding_completed=user.onboarding_completed,
    )


@app.post(f"{settings.API_V1_STR}/auth/migrate-anonymous-data", response_model=AnonymousMigrationResult, tags=["Authentication"])
async def migrate_anonymous_data(
    x_legacy_candidate_session: str = Header(default="", alias="X-Legacy-Candidate-Session"),
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user),
):
    if not settings.ALLOW_ANONYMOUS_SESSION_MIGRATION:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Anonymous data migration is disabled.")
    try:
        import uuid
        legacy_session_id = str(uuid.UUID(x_legacy_candidate_session))
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid legacy candidate session.")
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing legacy candidate session.")
    try:
        return AnonymousMigrationResult(**await db_service.migrate_legacy_candidate_session(current_user.uid, legacy_session_id))
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Legacy candidate session has already been migrated.")
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database persistence is currently unavailable.")


@app.get(f"{settings.API_V1_STR}/candidate/settings", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def get_candidate_settings(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        return await db_service.get_candidate_settings(current_user.uid)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


@app.put(f"{settings.API_V1_STR}/candidate/settings/profile", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def update_candidate_profile_settings(
    payload: CandidateProfileSettings,
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user),
):
    try:
        return await db_service.update_candidate_profile_settings(current_user.uid, payload)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


@app.post(f"{settings.API_V1_STR}/candidate/settings/onboarding/complete", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def complete_candidate_onboarding(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        return await db_service.complete_candidate_onboarding(current_user.uid)
    except ValueError as exc:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "PROFILE_INCOMPLETE", str(exc))
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


@app.put(f"{settings.API_V1_STR}/candidate/settings/preferences", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def update_candidate_preferences_settings(
    payload: CandidatePreferencesSettings,
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user),
):
    try:
        return await db_service.update_candidate_preferences_settings(current_user.uid, payload)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


@app.put(f"{settings.API_V1_STR}/candidate/settings/appearance", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def update_candidate_appearance_settings(
    payload: CandidateAppearanceSettings,
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user),
):
    try:
        return await db_service.update_candidate_appearance_settings(current_user.uid, payload)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


@app.post(f"{settings.API_V1_STR}/candidate/settings/profile-picture", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def upload_candidate_profile_picture(
    file: UploadFile = File(..., description="JPEG, PNG, or WebP profile picture."),
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user),
):
    max_bytes = settings.CANDIDATE_PROFILE_PICTURE_MAX_MB * 1024 * 1024
    metadata = await _store_candidate_settings_upload(
        current_user.uid,
        "profile_picture",
        file,
        {"image/jpeg", "image/png", "image/webp", "application/octet-stream", ""},
        {".jpg", ".jpeg", ".png", ".webp"},
        max_bytes,
    )
    try:
        return await db_service.update_candidate_settings_file(current_user.uid, "profile_picture", metadata)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


@app.delete(f"{settings.API_V1_STR}/candidate/settings/profile-picture", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def delete_candidate_profile_picture(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        existing = await db_service.get_candidate_settings(current_user.uid)
        if existing.profile_picture:
            _candidate_settings_file_path(current_user.uid, "profile_picture", existing.profile_picture.storage_key).unlink(missing_ok=True)
        return await db_service.update_candidate_settings_file(current_user.uid, "profile_picture", None)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


@app.get(f"{settings.API_V1_STR}/candidate/settings/profile-picture/view", tags=["Candidate Settings"])
async def view_candidate_profile_picture(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        existing = await db_service.get_candidate_settings(current_user.uid)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")
    if not existing.profile_picture:
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROFILE_PICTURE_NOT_FOUND", "Profile picture was not found.")
    path = _candidate_settings_existing_file_path(current_user.uid, "profile_picture", existing.profile_picture.storage_key)
    if not path.is_file():
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROFILE_PICTURE_FILE_MISSING", "Profile picture file is unavailable. Please upload it again.")
    return FileResponse(
        path,
        media_type=existing.profile_picture.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": _content_disposition("inline", existing.profile_picture.original_filename),
            "Cache-Control": "private, no-store",
        },
    )


@app.post(f"{settings.API_V1_STR}/candidate/settings/resume", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def upload_candidate_saved_resume(
    file: UploadFile = File(..., description="Primary resume PDF."),
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user),
):
    max_bytes = settings.CANDIDATE_RESUME_MAX_MB * 1024 * 1024
    metadata = await _store_candidate_settings_upload(
        current_user.uid,
        "resume",
        file,
        {"application/pdf", "application/octet-stream", ""},
        {".pdf"},
        max_bytes,
    )
    metadata.parsed_status = "stored"
    try:
        return await db_service.update_candidate_settings_file(current_user.uid, "resume", metadata)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


def _public_general_mentor_conversation(conversation: GeneralMentorConversation) -> GeneralMentorConversationPublic:
    return GeneralMentorConversationPublic(
        id=conversation.id or "",
        title=conversation.title,
        messages=conversation.messages,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _general_mentor_title(message: str) -> str:
    clean = " ".join(message.strip().split())
    return clean[:56] or "New Chat"


@app.get(
    f"{settings.API_V1_STR}/candidate/mentor/general/conversations",
    tags=["Candidate AI Mentor"],
)
async def list_general_mentor_conversations(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        return await db_service.list_general_mentor_conversations(current_user.uid)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "AI Mentor history is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/mentor/general/conversations/{{conversation_id}}",
    response_model=GeneralMentorConversationPublic,
    tags=["Candidate AI Mentor"],
)
async def get_general_mentor_conversation(conversation_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        conversation = await db_service.get_general_mentor_conversation(current_user.uid, conversation_id)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "AI Mentor history is currently unavailable.")
    if not conversation:
        raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "AI Mentor conversation not found.")
    return _public_general_mentor_conversation(conversation)


@app.delete(
    f"{settings.API_V1_STR}/candidate/mentor/general/conversations/{{conversation_id}}",
    tags=["Candidate AI Mentor"],
)
async def delete_general_mentor_conversation(conversation_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        deleted = await db_service.delete_general_mentor_conversation(current_user.uid, conversation_id)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "AI Mentor history is currently unavailable.")
    if not deleted:
        raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "AI Mentor conversation not found.")
    return {"deleted": True}


@app.post(
    f"{settings.API_V1_STR}/candidate/mentor/general/chat",
    response_model=GeneralMentorResponse,
    tags=["Candidate AI Mentor"],
)
async def send_general_mentor_message(payload: GeneralMentorRequest, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    trimmed = payload.message.strip()
    if not trimmed:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "BLANK_MESSAGE", "Message cannot be blank.")
    try:
        conversation = await db_service.get_general_mentor_conversation(current_user.uid, payload.conversation_id) if payload.conversation_id else None
        now = datetime.now(timezone.utc)
        if not conversation:
            conversation = GeneralMentorConversation(
                owner_uid=current_user.uid,
                title=_general_mentor_title(trimmed),
                created_at=now,
                updated_at=now,
            )
        user_message = GeneralMentorMessage(role="user", content=trimmed, created_at=now)
        system_prompt = (
            "You are the HireStack AI Mentor helping candidates understand projects, improve interview readiness, and communicate their skills clearly. Help with programming, DSA, interview preparation, "
            "resume questions, career preparation, software engineering, and learning plans. Do not ask for or reveal secrets. "
            "Do not use project code or project context in this general chat mode."
        )
        history = "\n".join(
            f"{message.role}: {message.content[:1200]}"
            for message in conversation.messages[-8:]
        )
        prompt = f"Recent chat:\n{history}\n\nCandidate: {trimmed}\n\nAnswer clearly and practically."
        try:
            answer = await asyncio.wait_for(LLMService.generate(prompt, system_instruction=system_prompt), timeout=25)
            provider = "ai"
        except (asyncio.TimeoutError, LLMProviderError):
            answer = "AI Mentor is temporarily unavailable. Please retry in a moment."
            provider = "unavailable"
        assistant_message = GeneralMentorMessage(role="assistant", content=answer[:12000], created_at=datetime.now(timezone.utc), provider=provider)
        conversation.messages.extend([user_message, assistant_message])
        conversation.updated_at = assistant_message.created_at
        conversation.id = await db_service.save_general_mentor_conversation(conversation)
        return GeneralMentorResponse(
            conversation_id=conversation.id,
            conversation_title=conversation.title,
            user_message=user_message,
            assistant_message=assistant_message,
        )
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "AI Mentor history is currently unavailable.")


def _hr_mentor_safe_analytics_context(analytics: Dict[str, Any]) -> str:
    metrics = analytics.get("metrics") or {}
    stages = analytics.get("pipeline_stage_distribution") or {}
    safe_metrics = {
        "active_jobs": metrics.get("active_jobs"),
        "total_applicants": metrics.get("total_applicants"),
        "pending_reviews": metrics.get("new_applicants"),
        "shortlisted_candidates": metrics.get("shortlisted_candidates"),
        "interviews_scheduled": metrics.get("interviews_scheduled"),
        "offers_awaiting_action": metrics.get("offers_awaiting_action"),
        "selected_candidates": metrics.get("selected_candidates"),
        "average_match_score": metrics.get("average_match_score"),
    }
    stage_text = ", ".join(f"{stage}={count}" for stage, count in stages.items())
    metric_text = ", ".join(f"{key}={value}" for key, value in safe_metrics.items() if value is not None)
    return f"Safe aggregate analytics only. Metrics: {metric_text or 'none available'}. Stage distribution: {stage_text or 'none available'}."


def _hr_mentor_fallback_answer(question: str) -> str:
    lower = question.lower()
    if "job description" in lower or "jd" in lower:
        return (
            "AI Mentor is temporarily unavailable, so here is a safe checklist: clarify the role outcome, list must-have skills separately from nice-to-have skills, "
            "state interview expectations, remove vague buzzwords, and add measurable responsibilities without inventing compensation or guarantees."
        )
    if "screen" in lower or "question" in lower:
        return (
            "AI Mentor is temporarily unavailable. A practical screening set: 1. Ask for a recent relevant project. 2. Probe one must-have skill. "
            "3. Ask how they handled ambiguity. 4. Ask for collaboration examples. 5. Use the same rubric for every candidate."
        )
    if "reject" in lower or "shortlist" in lower or "message" in lower:
        return (
            "AI Mentor is temporarily unavailable. Keep candidate messages concise, respectful, and evidence-based. Avoid final legal claims, sensitive attributes, "
            "or automated hiring decisions; frame drafts for HR review before sending."
        )
    return (
        "AI Mentor is temporarily unavailable. Use a structured HR approach: define the hiring goal, separate evidence from assumptions, apply one consistent rubric, "
        "document the decision reason, and keep final hiring decisions under human review."
    )


@app.get(
    f"{settings.API_V1_STR}/hr/mentor/general/conversations",
    tags=["HR AI Mentor"],
)
async def list_hr_general_mentor_conversations(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    try:
        return await db_service.list_hr_general_mentor_conversations(current_user.uid)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "HR AI Mentor history is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/hr/mentor/general/conversations/{{conversation_id}}",
    response_model=GeneralMentorConversationPublic,
    tags=["HR AI Mentor"],
)
async def get_hr_general_mentor_conversation(conversation_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    try:
        conversation = await db_service.get_hr_general_mentor_conversation(current_user.uid, conversation_id)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "HR AI Mentor history is currently unavailable.")
    if not conversation:
        raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "HR AI Mentor conversation not found.")
    return _public_general_mentor_conversation(conversation)


@app.delete(
    f"{settings.API_V1_STR}/hr/mentor/general/conversations/{{conversation_id}}",
    tags=["HR AI Mentor"],
)
async def delete_hr_general_mentor_conversation(conversation_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    try:
        deleted = await db_service.delete_hr_general_mentor_conversation(current_user.uid, conversation_id)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "HR AI Mentor history is currently unavailable.")
    if not deleted:
        raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "HR AI Mentor conversation not found.")
    return {"deleted": True}


@app.post(
    f"{settings.API_V1_STR}/hr/mentor/general/chat",
    response_model=GeneralMentorResponse,
    tags=["HR AI Mentor"],
)
async def send_hr_general_mentor_message(payload: GeneralMentorRequest, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    trimmed = payload.message.strip()
    if not trimmed:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "BLANK_MESSAGE", "Message cannot be blank.")
    try:
        conversation = await db_service.get_hr_general_mentor_conversation(current_user.uid, payload.conversation_id) if payload.conversation_id else None
        if payload.conversation_id and not conversation:
            raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "HR AI Mentor conversation not found.")
        now = datetime.now(timezone.utc)
        if not conversation:
            conversation = GeneralMentorConversation(
                owner_uid=current_user.uid,
                title=_general_mentor_title(trimmed),
                created_at=now,
                updated_at=now,
            )
        user_message = GeneralMentorMessage(role="user", content=trimmed, created_at=now)
        try:
            analytics = await hr_recruitment.analytics_overview(current_user, {})
            safe_context = _hr_mentor_safe_analytics_context(analytics)
        except Exception:
            safe_context = "Safe aggregate analytics unavailable for this request."
        system_prompt = (
            "You are the HireStack Recruitment AI Mentor helping HR teams improve jobs, screening, interviews, candidate communication, and hiring workflows. Help with recruitment operations, job descriptions, "
            "screening questions, interview plans, candidate communication drafts, hiring-board interpretation, and analytics summaries. "
            "Only use safe aggregate context provided in the prompt. Do not reveal or request Firebase UIDs, tokens, private HR notes, "
            "raw resume text, hidden scoring prompts, raw project code, or candidate private AI Mentor history. Do not make automatic final "
            "hiring decisions; keep advice advisory and ask HR to review before acting."
        )
        history = "\n".join(
            f"{message.role}: {message.content[:1200]}"
            for message in conversation.messages[-8:]
        )
        prompt = (
            f"{safe_context}\n\nRecent HR mentor chat:\n{history}\n\n"
            f"HR question: {trimmed}\n\nAnswer clearly, practically, and keep all recommendations advisory."
        )
        try:
            answer = await asyncio.wait_for(LLMService.generate(prompt, system_instruction=system_prompt), timeout=25)
            provider = "ai"
        except (asyncio.TimeoutError, LLMProviderError):
            answer = _hr_mentor_fallback_answer(trimmed)
            provider = "deterministic"
        assistant_message = GeneralMentorMessage(role="assistant", content=answer[:12000], created_at=datetime.now(timezone.utc), provider=provider)
        conversation.messages.extend([user_message, assistant_message])
        conversation.updated_at = assistant_message.created_at
        conversation.id = await db_service.save_hr_general_mentor_conversation(conversation)
        return GeneralMentorResponse(
            conversation_id=conversation.id,
            conversation_title=conversation.title,
            user_message=user_message,
            assistant_message=assistant_message,
        )
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "HR AI Mentor history is currently unavailable.")


@app.delete(f"{settings.API_V1_STR}/candidate/settings/resume", response_model=CandidateSettingsPublic, tags=["Candidate Settings"])
async def delete_candidate_saved_resume(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    try:
        existing = await db_service.get_candidate_settings(current_user.uid)
        if existing.resume:
            _candidate_settings_file_path(current_user.uid, "resume", existing.resume.storage_key).unlink(missing_ok=True)
        return await db_service.update_candidate_settings_file(current_user.uid, "resume", None)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")


async def _candidate_resume_response(current_user: AuthenticatedPrincipal, disposition: str) -> FileResponse:
    try:
        existing = await db_service.get_candidate_settings(current_user.uid)
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
    except LookupError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "SETTINGS_NOT_FOUND", "Candidate settings were not found.")
    if not existing.resume:
        raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_NOT_FOUND", "Resume was not found.")
    path = _candidate_settings_existing_file_path(current_user.uid, "resume", existing.resume.storage_key)
    if not path.is_file():
        raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_FILE_MISSING", "Resume file is unavailable. Please upload it again.")
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": _content_disposition(disposition, existing.resume.original_filename),
            "Cache-Control": "private, no-store",
        },
    )


@app.get(f"{settings.API_V1_STR}/candidate/settings/resume/view", tags=["Candidate Settings"])
async def view_candidate_saved_resume(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await _candidate_resume_response(current_user, "inline")


@app.get(f"{settings.API_V1_STR}/candidate/settings/resume/download", tags=["Candidate Settings"])
async def download_candidate_saved_resume(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await _candidate_resume_response(current_user, "attachment")


@app.post(
    f"{settings.API_V1_STR}/candidate/general-interviews",
    response_model=GeneralInterviewSessionPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Candidate General Interview"],
)
async def create_general_interview_session(
    payload: GeneralInterviewConfig,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    try:
        session = general_interview.create_session(owner_session_id, payload)
        session.owner_uid = owner_session_id
        session.id = await db_service.create_general_interview_session(session)
        return _public_general_interview_session(session)
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")


@app.post(
    f"{settings.API_V1_STR}/candidate/general-interviews/resume",
    response_model=GeneralInterviewSessionPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Candidate General Interview"],
)
async def create_resume_general_interview_session(
    file: UploadFile = File(..., description="Resume PDF file."),
    role: GeneralInterviewRole = Form("SOFTWARE_ENGINEER"),
    difficulty: GeneralInterviewDifficulty = Form("INTERMEDIATE"),
    style: GeneralInterviewStyle = Form("BALANCED"),
    interview_mode: GeneralInterviewMode = Form("TEXT"),
    question_count: int = Form(5),
    experience_level: GeneralInterviewExperienceLevel = Form("FRESHER"),
    job_description: Optional[str] = Form(None),
    auto_read_questions: bool = Form(False),
    speech_rate: float = Form(1.0),
    speech_pitch: float = Form(1.0),
    speech_volume: float = Form(1.0),
    voice_name: Optional[str] = Form(None),
    answer_time_limit_seconds: Optional[int] = Form(None),
    save_recording: bool = Form(False),
    transcript_language: str = Form("en-US"),
    video_quality: str = Form("AUTO"),
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    filename = (file.filename or "").lower()
    content_type = (file.content_type or "").lower()
    if not filename.endswith(".pdf") or content_type not in {"application/pdf", "application/octet-stream", ""}:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Only PDF resumes are supported.")
    tmp_path = None
    try:
        raw = await file.read()
        if not raw:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume file is empty.")
        if len(raw) > settings.GENERAL_INTERVIEW_MAX_RESUME_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Resume PDF is too large.")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(raw)
            tmp_path = tmp.name
        parsed = await PDFTool().run(tmp_path)
        resume_text = (parsed.get("extracted_text") or "").strip()
        if not resume_text or resume_text == "Failed to parse PDF.":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Resume text could not be extracted.")
        config = GeneralInterviewConfig(
            interview_mode=interview_mode,
            interview_type="RESUME_BASED",
            role=role,
            difficulty=difficulty,
            style=style,
            question_count=question_count,
            experience_level=experience_level,
            job_description=job_description,
            resume_text=resume_text,
            auto_read_questions=auto_read_questions,
            speech_rate=speech_rate,
            speech_pitch=speech_pitch,
            speech_volume=speech_volume,
            voice_name=voice_name,
            answer_time_limit_seconds=answer_time_limit_seconds,
            save_recording=save_recording,
            transcript_language=transcript_language,
            video_quality=video_quality,
        )
        session = general_interview.create_session(owner_session_id, config)
        session.owner_uid = owner_session_id
        session.id = await db_service.create_general_interview_session(session)
        return _public_general_interview_session(session)
    except HTTPException:
        raise
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                logger.warning("Temporary resume file cleanup failed.")


@app.get(
    f"{settings.API_V1_STR}/candidate/general-interviews",
    response_model=List[GeneralInterviewSessionSummary],
    status_code=status.HTTP_200_OK,
    tags=["Candidate General Interview"],
)
async def list_general_interview_sessions(owner_session_id: str = Depends(get_candidate_owner_id)):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    try:
        sessions = await db_service.get_general_interview_sessions(owner_session_id)
        return [_general_interview_summary(session) for session in sessions]
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/general-interviews/{{session_id}}",
    response_model=GeneralInterviewSessionPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate General Interview"],
)
async def get_general_interview_session(session_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    try:
        session = await db_service.get_general_interview_session(owner_session_id, session_id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    return _public_general_interview_session(session)


@app.post(
    f"{settings.API_V1_STR}/candidate/general-interviews/{{session_id}}/answer",
    response_model=GeneralInterviewAnswerResponse,
    status_code=status.HTTP_200_OK,
    tags=["Candidate General Interview"],
)
async def answer_general_interview_question(
    session_id: str,
    payload: GeneralInterviewAnswerRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    try:
        session = await db_service.get_general_interview_session(owner_session_id, session_id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    try:
        session, evaluation = await general_interview.submit_answer(
            session,
            payload.answer,
            payload.question_id,
            use_ai=True,
            transcript=payload.transcript,
            media_metadata=payload.media_metadata,
            delivery_observations=payload.delivery_observations,
        )
        await db_service.update_general_interview_session(session)
        public_session = _public_general_interview_session(session)
        return GeneralInterviewAnswerResponse(
            session=public_session,
            evaluation=_public_general_interview_evaluation(evaluation),
            next_question=public_session.current_question,
            final_report=public_session.final_report,
        )
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@app.post(
    f"{settings.API_V1_STR}/candidate/interviews/mock/{{session_id}}/transcribe",
    response_model=GeneralInterviewTranscriptionResponse,
    status_code=status.HTTP_200_OK,
    tags=["Candidate General Interview"],
)
async def transcribe_general_interview_media(
    session_id: str,
    file: UploadFile = File(..., description="Audio or video recording for manual transcript assistance."),
    duration_seconds: Optional[float] = Form(None),
    media_kind: str = Form("AUDIO"),
    recording_saved: bool = Form(False),
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    if db_service.db is None:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview persistence is currently unavailable.")
    try:
        session = await db_service.get_general_interview_session(owner_session_id, session_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview persistence is currently unavailable.")
    if not session:
        raise safe_error(status.HTTP_404_NOT_FOUND, "INTERVIEW_NOT_FOUND", "Interview session not found.")
    if session.config.interview_mode == "TEXT":
        raise safe_error(status.HTTP_400_BAD_REQUEST, "INVALID_INTERVIEW_MODE", "Media transcription is only available for voice or video interviews.")

    suffix = Path(file.filename or "").suffix[:12]
    tmp_path = None
    size_bytes = 0
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp_path = tmp.name
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size_bytes += len(chunk)
                if size_bytes > speech_transcription.max_upload_bytes:
                    raise SpeechTranscriptionError("MEDIA_TOO_LARGE", "The recording is too large for transcription.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
                tmp.write(chunk)
        response = await speech_transcription.transcribe(
            file_path=tmp_path,
            filename=file.filename or "recording",
            content_type=file.content_type or "",
            size_bytes=size_bytes,
            duration_seconds=duration_seconds,
            media_kind=media_kind,
            recording_saved=recording_saved,
        )
        session.media_metadata.append(response.media_metadata)
        session.transcription_status = response.transcription_status
        session.recording_saved = session.recording_saved or response.media_metadata.recording_saved
        session.updated_at = datetime.now(timezone.utc)
        await db_service.update_general_interview_session(session)
        return response
    except SpeechTranscriptionError as exc:
        raise safe_error(exc.status_code, exc.code, exc.message)
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                logger.warning("Temporary interview media cleanup failed.")


@app.post(
    f"{settings.API_V1_STR}/candidate/general-interviews/{{session_id}}/abandon",
    response_model=GeneralInterviewSessionPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate General Interview"],
)
async def abandon_general_interview_session(session_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    try:
        session = await db_service.get_general_interview_session(owner_session_id, session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
        session = general_interview.abandon(session)
        await db_service.abandon_general_interview_session(session)
        return _public_general_interview_session(session)
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@app.delete(
    f"{settings.API_V1_STR}/candidate/general-interviews/{{session_id}}",
    status_code=status.HTTP_200_OK,
    tags=["Candidate General Interview"],
)
async def delete_general_interview_session(session_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    try:
        deleted = await db_service.delete_general_interview_session(owner_session_id, session_id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    return {"success": True}


@app.get(
    f"{settings.API_V1_STR}/candidate/interviews/performance",
    response_model=InterviewPerformanceDashboard,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Interview Performance"],
)
async def get_candidate_interview_performance(
    range: InterviewPerformanceRange = Query(default="ALL_TIME"),
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    if db_service.db is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview performance data is currently unavailable.")
    try:
        project_sessions = await db_service.get_candidate_project_interviews_for_performance(owner_session_id)
        general_sessions = await db_service.get_candidate_general_interviews_for_performance(owner_session_id)
        projects = await db_service.get_candidate_projects(owner_session_id)
        learning_paths = await db_service.get_candidate_learning_paths_for_performance(owner_session_id)
        learning_progress = await db_service.get_candidate_learning_progress_for_performance(owner_session_id)
        analyses = await db_service.get_candidate_project_analyses_for_performance(owner_session_id)
        return interview_performance.build_dashboard(
            owner_session_id=owner_session_id,
            project_sessions=project_sessions,
            general_sessions=general_sessions,
            projects=projects,
            learning_paths=learning_paths,
            learning_progress=learning_progress,
            analyses=analyses,
            range_value=range,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview performance data is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects",
    response_model=List[CandidateProjectPublic],
    status_code=status.HTTP_200_OK,
    tags=["Candidate Projects"]
)
async def list_candidate_projects(owner_session_id: str = Depends(get_candidate_owner_id)):
    """
    List project intake records for the current anonymous candidate session.
    Prototype session ownership only; not secure authentication.
    """
    _require_project_dependencies()
    try:
        projects = await db_service.get_candidate_projects(owner_session_id)
        return [_public_project(project) for project in projects]
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Project persistence is currently unavailable.",
        )


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/upload",
    response_model=CandidateProjectPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Candidate Projects"]
)
async def upload_candidate_project(
    file: UploadFile = File(..., description="Project ZIP file."),
    project_name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    """
    Import a candidate project ZIP securely without executing any uploaded code.
    """
    _require_project_dependencies()
    original_filename = sanitize_filename(file.filename or "project.zip")
    temp_path = None
    try:
        if not original_filename.lower().endswith(".zip"):
            raise UnsupportedProjectFileError("Only .zip project files are supported.")
        temp_path = await _stream_upload_to_temp(file, original_filename)
        metadata = project_storage.store_zip_file(Path(temp_path), source_filename=original_filename)
        display_name = (project_name or original_filename.rsplit(".", 1)[0]).strip()[:120]
        project = CandidateProject(
            owner_session_id="",
            owner_uid=owner_session_id,
            name=display_name or original_filename.rsplit(".", 1)[0],
            description=description.strip()[:1000] if description else None,
            source_type="zip",
            original_filename=original_filename,
            storage_key=metadata.storage_key,
            status="READY_FOR_ANALYSIS",
            file_count=metadata.file_count,
            total_size_bytes=metadata.total_size_bytes,
            primary_language=metadata.primary_language,
        )
        try:
            project.id = await db_service.save_candidate_project(project)
        except Exception:
            project_storage.delete_storage_key(metadata.storage_key)
            logger.exception("Failed to save uploaded candidate project metadata.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Project persistence is currently unavailable.",
            )
        return _public_project(project)
    except ProjectStorageError as e:
        raise _storage_exception_to_http(e)
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/github",
    response_model=CandidateProjectPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Candidate Projects"]
)
async def import_github_candidate_project(
    payload: GitHubProjectRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    """
    Import a public GitHub repository by safely downloading its default branch ZIP.
    """
    _require_project_dependencies()
    storage_key = None
    try:
        repo_meta = await project_storage.fetch_github_metadata(payload.repository_url)
        zip_bytes = await project_storage.download_github_archive(repo_meta)
        stored = project_storage.store_zip_bytes(
            zip_bytes,
            source_filename=f"{repo_meta.owner}-{repo_meta.repo}.zip",
        )
        storage_key = stored.storage_key
        project = CandidateProject(
            owner_session_id="",
            owner_uid=owner_session_id,
            name=repo_meta.name,
            description=(payload.description or repo_meta.description),
            source_type="github",
            github_url=repo_meta.normalized_url,
            github_owner=repo_meta.owner,
            github_repo=repo_meta.repo,
            github_default_branch=repo_meta.default_branch,
            storage_key=stored.storage_key,
            status="READY_FOR_ANALYSIS",
            file_count=stored.file_count,
            total_size_bytes=stored.total_size_bytes,
            primary_language=repo_meta.primary_language or stored.primary_language,
        )
        try:
            project.id = await db_service.save_candidate_project(project)
        except Exception:
            project_storage.delete_storage_key(stored.storage_key)
            logger.exception("Failed to save GitHub candidate project metadata.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Project persistence is currently unavailable.",
            )
        return _public_project(project)
    except ProjectStorageError as e:
        if storage_key:
            project_storage.delete_storage_key(storage_key)
        raise _storage_exception_to_http(e)


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}",
    response_model=CandidateProjectPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Projects"]
)
async def get_candidate_project(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    """
    Get one candidate project owned by the current anonymous candidate session.
    """
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Project persistence is currently unavailable.",
        )
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    return _public_project(project)


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/analyze",
    response_model=AnalysisStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["Candidate Project Analysis"]
)
async def start_candidate_project_analysis(
    project_id: str,
    background_tasks: BackgroundTasks,
    force: bool = Query(default=False),
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    """
    Queue safe deterministic project analysis with optional AI narrative generation.
    """
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    if not project:
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")

    try:
        project_root = project_storage.get_project_root(project.storage_key)
        current_fingerprint = project_analyzer.compute_current_fingerprint(project_root)
    except ProjectStorageError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project source storage is currently unavailable.")

    latest = await db_service.get_latest_project_analysis(owner_session_id, project_id)
    if latest and _analysis_is_stale(latest):
        await _mark_project_analysis_failed(
            owner_session_id,
            project_id,
            latest.id,
            "Previous project analysis became stale. Please retry.",
        )
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        latest = await db_service.get_latest_project_analysis(owner_session_id, project_id)
    if latest and latest.status in {"QUEUED", "ANALYZING", "IN_PROGRESS"}:
        return AnalysisStartResponse(
            analysis_id=latest.id,
            project_id=project_id,
            status=latest.status,
            message="Project analysis is already running.",
        )
    if project.status not in {"READY_FOR_ANALYSIS", "ANALYZED", "ANALYSIS_FAILED"}:
        raise safe_error(status.HTTP_409_CONFLICT, "ANALYSIS_IN_PROGRESS", "Project is not ready for analysis.")
    if (
        latest
        and not force
        and latest.status in {"COMPLETED", "COMPLETED_WITHOUT_AI"}
        and latest.analysis_version == ANALYSIS_VERSION
        and latest.source_fingerprint == current_fingerprint
        and latest.id
    ):
        return AnalysisStartResponse(
            analysis_id=latest.id,
            project_id=project_id,
            status=latest.status,
            message="Existing completed analysis is current.",
        )

    analysis = CandidateProjectAnalysis(
        project_id=project_id,
        owner_session_id="",
        owner_uid=owner_session_id,
        status="ANALYZING",
        analysis_version=ANALYSIS_VERSION,
        source_fingerprint=current_fingerprint,
        project_name=project.name,
    )
    try:
        analysis.id = await db_service.create_project_analysis(analysis)
        project.status = "ANALYZING"
        project.updated_at = datetime.now(timezone.utc)
        await db_service.update_candidate_project(owner_session_id, project)
    except Exception:
        logger.exception("Failed to queue candidate project analysis.")
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project analysis persistence is currently unavailable.")

    background_tasks.add_task(_run_project_analysis_background, analysis.id, project_id, owner_session_id)
    return AnalysisStartResponse(
        analysis_id=analysis.id,
        project_id=project_id,
        status=analysis.status,
        message="Project analysis started.",
    )


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/analysis",
    response_model=CandidateProjectAnalysisPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Analysis"]
)
async def get_latest_candidate_project_analysis(
    project_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        analysis = await db_service.get_latest_project_analysis(owner_session_id, project_id)
        if _analysis_is_stale(analysis):
            await _mark_project_analysis_failed(
                owner_session_id,
                project_id,
                analysis.id,
                "Previous project analysis became stale. Please retry.",
            )
            analysis = await db_service.get_latest_project_analysis(owner_session_id, project_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    if not project:
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
    if not analysis:
        raise safe_error(status.HTTP_404_NOT_FOUND, "ANALYSIS_NOT_GENERATED", "Project analysis has not been generated yet.")
    return _public_analysis(analysis)


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/analysis/{{analysis_id}}",
    response_model=CandidateProjectAnalysisPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Analysis"]
)
async def get_candidate_project_analysis_by_id(
    project_id: str,
    analysis_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        analysis = await db_service.get_project_analysis(owner_session_id, project_id, analysis_id)
        if _analysis_is_stale(analysis):
            await _mark_project_analysis_failed(
                owner_session_id,
                project_id,
                analysis.id,
                "Previous project analysis became stale. Please retry.",
            )
            analysis = await db_service.get_project_analysis(owner_session_id, project_id, analysis_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    if not project:
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
    if not analysis:
        raise safe_error(status.HTTP_404_NOT_FOUND, "ANALYSIS_NOT_GENERATED", "Project analysis has not been generated yet.")
    return _public_analysis(analysis)


async def _get_project_and_completed_architecture_analysis(owner_session_id: str, project_id: str):
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        analysis = await db_service.get_latest_project_analysis(owner_session_id, project_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    if not project:
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
    if not analysis:
        raise safe_error(status.HTTP_409_CONFLICT, "ANALYSIS_REQUIRED", "Complete project analysis before generating architecture diagrams.")
    if analysis.status not in {"COMPLETED", "COMPLETED_WITHOUT_AI"}:
        raise safe_error(status.HTTP_409_CONFLICT, "ANALYSIS_IN_PROGRESS", "Project analysis is not complete yet.")
    return project, analysis


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/architecture",
    response_model=ArchitectureDiagramSetPublic,
    tags=["Candidate Architecture Diagrams"],
)
async def get_candidate_project_architecture(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    project, analysis = await _get_project_and_completed_architecture_analysis(owner_session_id, project_id)
    try:
        diagram_set = await db_service.get_architecture_diagram_set(owner_session_id, project.id or project_id, analysis.id or "")
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Architecture diagram persistence is currently unavailable.")
    if not diagram_set:
        raise safe_error(status.HTTP_404_NOT_FOUND, "ARCHITECTURE_NOT_GENERATED", "Architecture diagrams have not been generated yet.")
    return _public_architecture_diagram_set(diagram_set)


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/architecture",
    response_model=ArchitectureDiagramSetPublic,
    tags=["Candidate Architecture Diagrams"],
)
async def generate_candidate_project_architecture(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    project, analysis = await _get_project_and_completed_architecture_analysis(owner_session_id, project_id)
    async with _architecture_lock(owner_session_id, project_id):
        try:
            existing = await db_service.get_architecture_diagram_set(owner_session_id, project.id or project_id, analysis.id or "")
            if existing:
                return _public_architecture_diagram_set(existing)
            diagram_set = await architecture_diagrams.generate(analysis)
            diagram_set.project_id = project.id or project_id
            diagram_set.owner_uid = owner_session_id
            diagram_set.owner_session_id = ""
            diagram_set.id = await db_service.upsert_architecture_diagram_set(diagram_set)
            return _public_architecture_diagram_set(diagram_set)
        except RuntimeError:
            raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Architecture diagram persistence is currently unavailable.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/architecture/regenerate",
    response_model=ArchitectureDiagramSetPublic,
    tags=["Candidate Architecture Diagrams"],
)
async def regenerate_candidate_project_architecture(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    project, analysis = await _get_project_and_completed_architecture_analysis(owner_session_id, project_id)
    async with _architecture_lock(owner_session_id, project_id):
        try:
            diagram_set = await architecture_diagrams.generate(analysis)
            diagram_set.project_id = project.id or project_id
            diagram_set.owner_uid = owner_session_id
            diagram_set.owner_session_id = ""
            diagram_set.id = await db_service.upsert_architecture_diagram_set(diagram_set)
            return _public_architecture_diagram_set(diagram_set)
        except RuntimeError:
            raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Architecture diagram persistence is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/architecture/{{diagram_type}}",
    response_model=ArchitectureDiagram,
    tags=["Candidate Architecture Diagrams"],
)
async def get_candidate_project_architecture_diagram(
    project_id: str,
    diagram_type: ArchitectureDiagramType,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    diagram_set = await get_candidate_project_architecture(project_id, owner_session_id)
    for diagram in diagram_set.diagrams:
        if diagram.diagram_type == diagram_type:
            return diagram
    raise safe_error(status.HTTP_404_NOT_FOUND, "DIAGRAM_NOT_FOUND", "Architecture diagram type was not found.")


def _public_codebase_conversation_summary(conversation: CodebaseSearchConversation) -> CodebaseSearchConversationSummary:
    preview = ""
    if conversation.messages:
        preview = conversation.messages[-1].content[:160]
    return CodebaseSearchConversationSummary(
        id=conversation.id or "",
        title=conversation.title,
        last_message_preview=preview,
        updated_at=conversation.updated_at,
    )


def _public_codebase_conversation(conversation: CodebaseSearchConversation) -> CodebaseSearchConversationPublic:
    return CodebaseSearchConversationPublic(
        id=conversation.id,
        project_id=conversation.project_id,
        title=conversation.title,
        messages=conversation.messages,
        provider_used=conversation.provider_used,
        fallback_used=conversation.fallback_used,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


async def _get_project_analysis_and_architecture_for_search(owner_session_id: str, project_id: str):
    project, analysis = await _get_project_and_completed_architecture_analysis(owner_session_id, project_id)
    architecture = None
    try:
        architecture = await db_service.get_architecture_diagram_set(owner_session_id, project.id or project_id, analysis.id or "")
    except RuntimeError:
        architecture = None
    return project, analysis, architecture


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/codebase-search/suggestions",
    response_model=List[CodebaseSearchSuggestion],
    tags=["Candidate Codebase Search"],
)
async def get_codebase_search_suggestions(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    _, analysis, architecture = await _get_project_analysis_and_architecture_for_search(owner_session_id, project_id)
    evidence = codebase_search.retrieve(analysis, "authentication api database upload error", architecture)
    return codebase_search.suggestions_from_evidence(evidence, architecture)


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/codebase-search",
    response_model=CodebaseSearchResponse,
    tags=["Candidate Codebase Search"],
)
async def search_candidate_codebase(
    project_id: str,
    payload: CodebaseSearchRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    question = payload.question.strip()
    if not question:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "BLANK_QUERY", "Enter a question before searching.")
    if len(question) > 1000:
        raise safe_error(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "QUERY_TOO_LONG", "Codebase search questions must be 1000 characters or fewer.")
    project, analysis, architecture = await _get_project_analysis_and_architecture_for_search(owner_session_id, project_id)
    async with _codebase_search_lock(owner_session_id, project_id):
        try:
            conversation = None
            if payload.conversation_id:
                conversation = await db_service.get_codebase_search_conversation(owner_session_id, project.id or project_id, payload.conversation_id)
            if not conversation:
                conversation = CodebaseSearchConversation(
                    project_id=project.id or project_id,
                    owner_session_id="",
                    owner_uid=owner_session_id,
                    title=question[:80],
                )
            response = await codebase_search.answer(analysis, question, architecture)
            user_message = CodebaseSearchMessage(role="user", content=question)
            assistant_message = CodebaseSearchMessage(role="assistant", content=response.answer, response=response)
            conversation.messages = [*conversation.messages[-18:], user_message, assistant_message]
            conversation.updated_at = datetime.now(timezone.utc)
            conversation.provider_used = response.provider_used
            conversation.fallback_used = response.fallback_used
            conversation.id = await db_service.save_codebase_search_conversation(conversation)
            response.conversation_id = conversation.id
            assistant_message.response = response
            await db_service.save_codebase_search_conversation(conversation)
            return response
        except RuntimeError:
            raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Codebase search history is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/codebase-search/history",
    response_model=List[CodebaseSearchConversationSummary],
    tags=["Candidate Codebase Search"],
)
async def list_codebase_search_history(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        conversations = await db_service.list_codebase_search_conversations(owner_session_id, project.id or project_id)
        return [_public_codebase_conversation_summary(item) for item in conversations]
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Codebase search history is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/codebase-search/history/{{conversation_id}}",
    response_model=CodebaseSearchConversationPublic,
    tags=["Candidate Codebase Search"],
)
async def get_codebase_search_history(project_id: str, conversation_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        conversation = await db_service.get_codebase_search_conversation(owner_session_id, project.id or project_id, conversation_id)
        if not conversation:
            raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "Codebase search conversation not found.")
        return _public_codebase_conversation(conversation)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Codebase search history is currently unavailable.")


@app.delete(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/codebase-search/history/{{conversation_id}}",
    tags=["Candidate Codebase Search"],
)
async def delete_codebase_search_history(project_id: str, conversation_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        deleted = await db_service.delete_codebase_search_conversation(owner_session_id, project.id or project_id, conversation_id)
        if not deleted:
            raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "Codebase search conversation not found.")
        return {"deleted": True}
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Codebase search history is currently unavailable.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/codebase-search/feedback",
    tags=["Candidate Codebase Search"],
)
async def submit_codebase_search_feedback(project_id: str, payload: CodebaseSearchFeedback, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        conversation = await db_service.get_codebase_search_conversation(owner_session_id, project.id or project_id, payload.conversation_id)
        if not conversation:
            raise safe_error(status.HTTP_404_NOT_FOUND, "CONVERSATION_NOT_FOUND", "Codebase search conversation not found.")
        await db_service.save_codebase_search_feedback(owner_session_id, project.id or project_id, payload)
        return {"recorded": True}
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Codebase search feedback is currently unavailable.")


def _public_question_set(question_set: ProjectQuestionSet) -> ProjectQuestionSetResponse:
    return ProjectQuestionSetResponse(
        id=question_set.id or "",
        project_id=question_set.project_id,
        analysis_id=question_set.analysis_id,
        title=question_set.title,
        preset=question_set.preset,
        categories=question_set.categories,
        difficulty=question_set.difficulty,
        question_count=question_set.question_count,
        include_followups=question_set.include_followups,
        focus_area=question_set.focus_area,
        interview_style=question_set.interview_style,
        questions=[
            {
                "id": question.id,
                "question_text": question.question_text,
                "category": question.category,
                "difficulty": question.difficulty,
                "style": question.style,
                "related_area_label": question.related_area_label,
                "evidence_available": bool(question.evidence),
                "evidence": question.evidence,
                "answered": question.answered,
                "bookmarked": question.bookmarked,
            }
            for question in question_set.questions
        ],
        provider_used=question_set.provider_used,
        fallback_used=question_set.fallback_used,
        created_at=question_set.created_at,
        updated_at=question_set.updated_at,
    )


def _question_set_summary(question_set: ProjectQuestionSet) -> ProjectQuestionSetSummary:
    return ProjectQuestionSetSummary(
        id=question_set.id or "",
        title=question_set.title,
        preset=question_set.preset,
        difficulty=question_set.difficulty,
        question_count=len(question_set.questions),
        answered_count=sum(1 for question in question_set.questions if question.answered),
        bookmarked_count=sum(1 for question in question_set.questions if question.bookmarked),
        provider_used=question_set.provider_used,
        fallback_used=question_set.fallback_used,
        created_at=question_set.created_at,
        updated_at=question_set.updated_at,
    )


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interview-questions",
    response_model=ProjectQuestionSetResponse,
    tags=["Candidate Interview Questions"],
)
async def generate_project_interview_questions(
    project_id: str,
    payload: ProjectQuestionGenerationRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project, analysis, architecture = await _get_project_analysis_and_architecture_for_search(owner_session_id, project_id)
        async with _question_generation_lock(owner_session_id, project.id or project_id):
            config = project_interview_questions.normalize_request(payload)
            config_hash = project_interview_questions.config_hash(config, analysis.id or "")
            if not config.force and not payload.force:
                existing = await db_service.find_question_set_by_config(owner_session_id, project.id or project_id, analysis.id or "", config_hash)
                if existing:
                    return _public_question_set(existing)
            question_set = await project_interview_questions.generate(project, analysis, architecture, config)
            question_set.owner_session_id = ""
            question_set.owner_uid = owner_session_id
            question_set.id = await db_service.save_question_set(question_set)
            await db_service.prune_question_sets(owner_session_id, project.id or project_id, keep=10)
            return _public_question_set(question_set)
    except ValueError as exc:
        raise safe_error(status.HTTP_400_BAD_REQUEST, "INVALID_QUESTION_CONFIG", str(exc))
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview questions are currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interview-questions",
    response_model=List[ProjectQuestionSetSummary],
    tags=["Candidate Interview Questions"],
)
async def list_project_interview_question_sets(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        sets = await db_service.list_question_sets(owner_session_id, project.id or project_id)
        return [_question_set_summary(item) for item in sets]
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview question sets are currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interview-questions/{{question_set_id}}",
    response_model=ProjectQuestionSetResponse,
    tags=["Candidate Interview Questions"],
)
async def get_project_interview_question_set(project_id: str, question_set_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        question_set = await db_service.get_question_set(owner_session_id, project.id or project_id, question_set_id)
        if not question_set:
            raise safe_error(status.HTTP_404_NOT_FOUND, "QUESTION_SET_NOT_FOUND", "Interview question set not found.")
        return _public_question_set(question_set)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview question set is currently unavailable.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interview-questions/{{question_set_id}}/answer",
    response_model=ProjectQuestionAnswerResponse,
    tags=["Candidate Interview Questions"],
)
async def answer_project_interview_question(project_id: str, question_set_id: str, payload: ProjectQuestionAnswerRequest, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        question_set = await db_service.get_question_set(owner_session_id, project.id or project_id, question_set_id)
        if not question_set:
            raise safe_error(status.HTTP_404_NOT_FOUND, "QUESTION_SET_NOT_FOUND", "Interview question set not found.")
        evaluation = project_interview_questions.evaluate(question_set, payload.question_id, payload.answer)
        question_set.updated_at = datetime.now(timezone.utc)
        await db_service.save_question_set(question_set)
        attempt = ProjectQuestionAttempt(
            project_id=project.id or project_id,
            question_set_id=question_set.id or question_set_id,
            question_id=payload.question_id,
            owner_session_id="",
            owner_uid=owner_session_id,
            answer=payload.answer.strip(),
            evaluation=evaluation,
        )
        attempt.id = await db_service.save_question_attempt(attempt)
        return ProjectQuestionAnswerResponse(
            question_set=_public_question_set(question_set),
            attempt=ProjectQuestionAttemptPublic(
                id=attempt.id,
                project_id=attempt.project_id,
                question_set_id=attempt.question_set_id,
                question_id=attempt.question_id,
                answer=attempt.answer,
                evaluation=attempt.evaluation,
                created_at=attempt.created_at,
            ),
            evaluation=evaluation,
        )
    except KeyError:
        raise safe_error(status.HTTP_404_NOT_FOUND, "QUESTION_NOT_FOUND", "Interview question not found.")
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview answer could not be saved.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interview-questions/{{question_set_id}}/bookmark",
    response_model=ProjectQuestionSetResponse,
    tags=["Candidate Interview Questions"],
)
async def bookmark_project_interview_question(project_id: str, question_set_id: str, payload: ProjectQuestionBookmarkRequest, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        question_set = await db_service.get_question_set(owner_session_id, project.id or project_id, question_set_id)
        if not question_set:
            raise safe_error(status.HTTP_404_NOT_FOUND, "QUESTION_SET_NOT_FOUND", "Interview question set not found.")
        question = next((item for item in question_set.questions if item.id == payload.question_id), None)
        if not question:
            raise safe_error(status.HTTP_404_NOT_FOUND, "QUESTION_NOT_FOUND", "Interview question not found.")
        question.bookmarked = payload.bookmarked
        question_set.updated_at = datetime.now(timezone.utc)
        await db_service.save_question_set(question_set)
        return _public_question_set(question_set)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Bookmark could not be saved.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interview-questions/{{question_set_id}}/regenerate",
    response_model=ProjectQuestionSetResponse,
    tags=["Candidate Interview Questions"],
)
async def regenerate_project_interview_questions(project_id: str, question_set_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        current = await db_service.get_question_set(owner_session_id, project.id or project_id, question_set_id)
        if not current:
            raise safe_error(status.HTTP_404_NOT_FOUND, "QUESTION_SET_NOT_FOUND", "Interview question set not found.")
        payload = ProjectQuestionGenerationRequest(
            categories=current.categories,
            difficulty=current.difficulty,
            question_count=current.question_count,
            include_followups=current.include_followups,
            focus_area=current.focus_area,
            interview_style=current.interview_style,
            preset=current.preset,
            force=True,
        )
        await db_service.delete_question_set(owner_session_id, project.id or project_id, question_set_id)
        return await generate_project_interview_questions(project_id, payload, owner_session_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview questions could not be regenerated.")


@app.delete(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interview-questions/{{question_set_id}}",
    tags=["Candidate Interview Questions"],
)
async def delete_project_interview_question_set(project_id: str, question_set_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        deleted = await db_service.delete_question_set(owner_session_id, project.id or project_id, question_set_id)
        if not deleted:
            raise safe_error(status.HTTP_404_NOT_FOUND, "QUESTION_SET_NOT_FOUND", "Interview question set not found.")
        return {"deleted": True}
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Interview question set could not be deleted.")


def _public_resume_version(version: ResumeProjectVersion) -> ResumeProjectOptimizationResponse:
    return ResumeProjectOptimizationResponse(
        id=version.id or "",
        project_id=version.project_id,
        analysis_id=version.analysis_id,
        title=version.title,
        bullet_preset=version.bullet_preset,
        contribution=version.contribution,
        metrics=version.metrics,
        draft=version.draft,
        provider_used=version.provider_used,
        fallback_used=version.fallback_used,
        created_at=version.created_at,
        updated_at=version.updated_at,
    )


def _resume_version_summary(version: ResumeProjectVersion) -> ResumeProjectVersionSummary:
    return ResumeProjectVersionSummary(
        id=version.id or "",
        title=version.title,
        bullet_preset=version.bullet_preset,
        bullet_count=len(version.draft.bullets),
        quality_score=version.draft.quality.score,
        provider_used=version.provider_used,
        fallback_used=version.fallback_used,
        created_at=version.created_at,
        updated_at=version.updated_at,
    )


def _export_resume_project(version: ResumeProjectVersion, export_format: str, include_metrics: bool = True) -> ResumeProjectExportResponse:
    if export_format == "JSON":
        content = version.model_dump_json(exclude={"owner_session_id", "owner_uid", "config_hash"}, indent=2)
        return ResumeProjectExportResponse(filename=f"{version.title}.json", content_type="application/json", content=content)
    metric_lines = []
    if include_metrics:
        metric_lines = [
            f"- Candidate-provided metric: {metric.name}: {metric.value}{(' ' + metric.unit) if metric.unit else ''}"
            for metric in version.metrics
            if metric.candidate_confirmed
        ]
    bullet_lines = [f"- {bullet.text}" for bullet in version.draft.bullets]
    if export_format == "TEXT":
        content = "\n".join([
            version.title,
            version.draft.one_line_summary,
            "",
            "Bullets:",
            *bullet_lines,
            "",
            f"Tech Stack: {version.draft.tech_stack_line}",
            *(["", "Metrics:", *metric_lines] if metric_lines else []),
        ])
        return ResumeProjectExportResponse(filename=f"{version.title}.txt", content_type="text/plain", content=content)
    content = "\n".join([
        f"## {version.title}",
        "",
        version.draft.short_description,
        "",
        "### Resume Bullets",
        *bullet_lines,
        "",
        f"**Tech Stack:** {version.draft.tech_stack_line}",
        *(["", "### Candidate-Provided Metrics", *metric_lines] if metric_lines else []),
    ])
    return ResumeProjectExportResponse(filename=f"{version.title}.md", content_type="text/markdown", content=content)


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer/generate",
    response_model=ResumeProjectOptimizationResponse,
    tags=["Candidate Resume Project Optimizer"],
)
async def generate_resume_project_optimization(project_id: str, payload: ResumeProjectOptimizationRequest, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project, analysis, architecture = await _get_project_analysis_and_architecture_for_search(owner_session_id, project_id)
        async with _resume_optimizer_lock(owner_session_id, project.id or project_id):
            metrics = await db_service.list_project_metrics(owner_session_id, project.id or project_id)
            config_hash = resume_project_optimizer.config_hash(payload, analysis.id or "")
            if not payload.force:
                existing = await db_service.find_resume_optimization_by_config(owner_session_id, project.id or project_id, analysis.id or "", config_hash)
                if existing:
                    return _public_resume_version(existing)
            version = await resume_project_optimizer.generate(project, analysis, architecture, metrics, payload)
            version.owner_session_id = ""
            version.owner_uid = owner_session_id
            version.id = await db_service.save_resume_optimization(version)
            await db_service.prune_resume_optimizations(owner_session_id, project.id or project_id, keep=10)
            return _public_resume_version(version)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Resume Project Optimizer is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer",
    response_model=List[ResumeProjectVersionSummary],
    tags=["Candidate Resume Project Optimizer"],
)
async def list_resume_project_optimizations(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        versions = await db_service.list_resume_optimizations(owner_session_id, project.id or project_id)
        return [_resume_version_summary(version) for version in versions]
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Resume optimizer versions are currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer/{{version_id}}",
    response_model=ResumeProjectOptimizationResponse,
    tags=["Candidate Resume Project Optimizer"],
)
async def get_resume_project_optimization(project_id: str, version_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        version = await db_service.get_resume_optimization(owner_session_id, project.id or project_id, version_id)
        if not version:
            raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_VERSION_NOT_FOUND", "Resume project version not found.")
        return _public_resume_version(version)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Resume optimizer version is currently unavailable.")


@app.put(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer/{{version_id}}",
    response_model=ResumeProjectOptimizationResponse,
    tags=["Candidate Resume Project Optimizer"],
)
async def update_resume_project_optimization(project_id: str, version_id: str, payload: ResumeProjectVersionUpdate, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        version = await db_service.get_resume_optimization(owner_session_id, project.id or project_id, version_id)
        if not version:
            raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_VERSION_NOT_FOUND", "Resume project version not found.")
        analysis = await db_service.get_latest_project_analysis(owner_session_id, project.id or project_id)
        if not analysis:
            raise safe_error(status.HTTP_409_CONFLICT, "ANALYSIS_REQUIRED", "Complete project analysis before editing resume content.")
        version.title = payload.title or version.title
        version.draft = resume_project_optimizer.validate_claims(payload.draft, analysis, [], version.metrics)
        version.draft.quality = resume_project_optimizer.quality_check(version.draft, analysis, version.contribution)
        version.updated_at = datetime.now(timezone.utc)
        await db_service.save_resume_optimization(version)
        return _public_resume_version(version)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Resume optimizer version could not be saved.")


@app.delete(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer/{{version_id}}",
    tags=["Candidate Resume Project Optimizer"],
)
async def delete_resume_project_optimization(project_id: str, version_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        deleted = await db_service.delete_resume_optimization(owner_session_id, project.id or project_id, version_id)
        if not deleted:
            raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_VERSION_NOT_FOUND", "Resume project version not found.")
        return {"deleted": True}
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Resume optimizer version could not be deleted.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer/metrics",
    response_model=CandidateProjectMetric,
    tags=["Candidate Resume Project Optimizer"],
)
async def add_resume_project_metric(project_id: str, payload: ResumeProjectMetricRequest, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        if not payload.candidate_confirmed:
            raise safe_error(status.HTTP_400_BAD_REQUEST, "METRIC_CONFIRMATION_REQUIRED", "Confirm the metric is accurate before saving it.")
        metric = CandidateProjectMetric(**payload.model_dump(), candidate_provided=True)
        await db_service.add_project_metric(owner_session_id, project.id or project_id, metric)
        return metric
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Metric could not be saved.")


@app.delete(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer/metrics/{{metric_id}}",
    tags=["Candidate Resume Project Optimizer"],
)
async def delete_resume_project_metric(project_id: str, metric_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        deleted = await db_service.delete_project_metric(owner_session_id, project.id or project_id, metric_id)
        if not deleted:
            raise safe_error(status.HTTP_404_NOT_FOUND, "METRIC_NOT_FOUND", "Metric not found.")
        return {"deleted": True}
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Metric could not be deleted.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/resume-optimizer/export",
    response_model=ResumeProjectExportResponse,
    tags=["Candidate Resume Project Optimizer"],
)
async def export_resume_project_optimization(project_id: str, payload: ResumeProjectExportRequest, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        version = await db_service.get_resume_optimization(owner_session_id, project.id or project_id, payload.version_id)
        if not version:
            raise safe_error(status.HTTP_404_NOT_FOUND, "RESUME_VERSION_NOT_FOUND", "Resume project version not found.")
        return _export_resume_project(version, payload.export_format, payload.include_metrics)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Resume project export is currently unavailable.")


async def _get_project_and_completed_analysis(owner_session_id: str, project_id: str):
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        analysis = await db_service.get_latest_project_analysis(owner_session_id, project_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    if not project:
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
    if not analysis:
        raise safe_error(status.HTTP_409_CONFLICT, "ANALYSIS_REQUIRED", "Complete project analysis before generating a learning path.")
    if analysis.status not in {"COMPLETED", "COMPLETED_WITHOUT_AI"}:
        raise safe_error(status.HTTP_409_CONFLICT, "ANALYSIS_IN_PROGRESS", "Project analysis is not complete yet.")
    return project, analysis


async def _get_current_learning_path(owner_session_id: str, project_id: str) -> ProjectLearningPath:
    try:
        path = await db_service.get_latest_learning_path(owner_session_id, project_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    if not path:
        raise safe_error(status.HTTP_404_NOT_FOUND, "LEARNING_NOT_GENERATED", "Guided learning has not been generated yet.")
    return path


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/learning",
    response_model=ProjectLearningPathPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Candidate Project Learning"]
)
async def generate_candidate_project_learning(
    project_id: str,
    force: bool = Query(default=False),
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    lock = _learning_lock(owner_session_id, project_id)
    async with lock:
        try:
            project = await db_service.get_candidate_project(owner_session_id, project_id)
            existing = await db_service.get_latest_learning_path(owner_session_id, project_id)
        except RuntimeError:
            raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
        if not project:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
        if existing and not force:
            return _public_learning_path(existing)

        project, analysis = await _get_project_and_completed_analysis(owner_session_id, project_id)
        try:
            existing = await db_service.get_latest_learning_path(owner_session_id, project_id)
            if existing and not force and project_learning.compatible(existing, analysis):
                return _public_learning_path(existing)

            path = await project_learning.generate_learning_path(project, analysis, use_ai=True)
            path.owner_uid = owner_session_id
            path.id = await db_service.create_learning_path(path)
            progress = project_learning.initialize_progress(path)
            progress.owner_uid = owner_session_id
            progress.id = await db_service.create_or_update_learning_progress(progress)
            return _public_learning_path(path)
        except RuntimeError:
            raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Learning persistence is currently unavailable.")
        except Exception:
            logger.exception("Failed to generate candidate project learning path.")
            raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Learning path generation is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/learning",
    response_model=ProjectLearningPathPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Learning"]
)
async def get_candidate_project_learning(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        path = await db_service.get_latest_learning_path(owner_session_id, project_id)
    except RuntimeError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Project persistence is currently unavailable.")
    if not project:
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "Project not found.")
    if not path:
        raise safe_error(status.HTTP_404_NOT_FOUND, "LEARNING_NOT_GENERATED", "Guided learning has not been generated yet.")
    return _public_learning_path(path)


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/learning/lessons/{{lesson_id}}",
    response_model=ProjectLessonPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Learning"]
)
async def get_candidate_project_lesson(
    project_id: str,
    lesson_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    path = await _get_current_learning_path(owner_session_id, project_id)
    lesson = project_learning.find_lesson(path, lesson_id)
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")
    return _public_lesson(lesson)


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/learning/progress",
    response_model=ProjectLearningProgressPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Learning"]
)
async def get_candidate_project_learning_progress(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    path = await _get_current_learning_path(owner_session_id, project_id)
    try:
        progress = await db_service.get_learning_progress(owner_session_id, project_id, path.id)
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Learning progress is currently unavailable.",
        )
    if not progress:
        progress = project_learning.initialize_progress(path)
        progress.owner_uid = owner_session_id
        progress.id = await db_service.create_or_update_learning_progress(progress)
    return _public_progress(progress)


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/learning/lessons/{{lesson_id}}/submit",
    response_model=LessonAttemptPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Learning"]
)
async def submit_candidate_project_lesson(
    project_id: str,
    lesson_id: str,
    payload: LessonSubmitRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    path = await _get_current_learning_path(owner_session_id, project_id)
    lesson = project_learning.find_lesson(path, lesson_id)
    if not lesson:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")
    try:
        progress = await db_service.get_learning_progress(owner_session_id, project_id, path.id)
        if not progress:
            progress = project_learning.initialize_progress(path)
            progress.owner_uid = owner_session_id
        attempt, progress = await project_learning.evaluate_lesson(path, lesson, progress, payload.answers, use_ai=True)
        attempt.owner_uid = owner_session_id
        progress.owner_uid = owner_session_id
        attempt.id = await db_service.create_lesson_attempt(attempt)
        progress.id = await db_service.create_or_update_learning_progress(progress)
        path.status = progress.status
        path.updated_at = datetime.now(timezone.utc)
        await db_service.update_learning_path(path)
        return _public_attempt(attempt)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Learning progress is currently unavailable.",
        )


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/learning/lessons/{{lesson_id}}/complete",
    response_model=ProjectLearningProgressPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Learning"]
)
async def complete_candidate_project_lesson(
    project_id: str,
    lesson_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    path = await _get_current_learning_path(owner_session_id, project_id)
    try:
        progress = await db_service.get_learning_progress(owner_session_id, project_id, path.id)
        if not progress:
            progress = project_learning.initialize_progress(path)
            progress.owner_uid = owner_session_id
        progress = project_learning.mark_lesson_complete(path, progress, lesson_id)
        progress.owner_uid = owner_session_id
        progress.id = await db_service.create_or_update_learning_progress(progress)
        path.status = progress.status
        path.updated_at = datetime.now(timezone.utc)
        await db_service.update_learning_path(path)
        return _public_progress(progress)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found.")
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Learning progress is currently unavailable.",
        )


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/mentor/chat",
    response_model=ProjectMentorResponse,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Mentor"]
)
async def chat_with_project_mentor(
    project_id: str,
    payload: ProjectMentorRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project_mentor.validate_question(payload.message)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc))

    project, analysis = await _get_project_and_completed_analysis(owner_session_id, project_id)
    try:
        learning_path = await db_service.get_latest_learning_path(owner_session_id, project_id)
        conversation = None
        if payload.conversation_id:
            conversation = await db_service.get_mentor_conversation(owner_session_id, project_id, payload.conversation_id)
            if not conversation:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor conversation not found.")
        project_root = None
        try:
            project_root = project_storage.get_project_root(project.storage_key)
        except ProjectStorageError:
            project_root = None

        conversation, user_message, assistant_message, answer = await project_mentor.answer(
            project=project,
            analysis=analysis,
            learning_path=learning_path,
            project_root=project_root,
            conversation=conversation,
            message=payload.message,
            mode=payload.mode,
            use_ai=True,
        )
        conversation.owner_uid = owner_session_id
        if conversation.id:
            await db_service.append_mentor_messages(conversation)
        else:
            conversation.id = await db_service.create_mentor_conversation(conversation)
        return ProjectMentorResponse(
            conversation_id=conversation.id,
            conversation_title=conversation.title,
            user_message=user_message,
            assistant_message=assistant_message,
            response=answer,
        )
    except HTTPException:
        raise
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mentor persistence is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/mentor/conversations",
    response_model=List[ProjectMentorConversationSummary],
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Mentor"]
)
async def list_project_mentor_conversations(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
        conversations = await db_service.get_mentor_conversations(owner_session_id, project_id)
        return [_mentor_conversation_summary(conversation) for conversation in conversations]
    except HTTPException:
        raise
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mentor persistence is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/mentor/conversations/{{conversation_id}}",
    response_model=ProjectMentorConversationPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Mentor"]
)
async def get_project_mentor_conversation(
    project_id: str,
    conversation_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        conversation = await db_service.get_mentor_conversation(owner_session_id, project_id, conversation_id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mentor persistence is currently unavailable.")
    if not project or not conversation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor conversation not found.")
    return _public_mentor_conversation(conversation)


@app.delete(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/mentor/conversations/{{conversation_id}}",
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Mentor"]
)
async def delete_project_mentor_conversation(
    project_id: str,
    conversation_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        deleted = await db_service.delete_mentor_conversation(owner_session_id, project_id, conversation_id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mentor persistence is currently unavailable.")
    if not project or not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor conversation not found.")
    return {"success": True}


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/mentor/suggestions",
    response_model=List,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Mentor"]
)
async def get_project_mentor_suggestions(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    project, analysis = await _get_project_and_completed_analysis(owner_session_id, project_id)
    try:
        learning_path = await db_service.get_latest_learning_path(owner_session_id, project_id)
    except RuntimeError:
        learning_path = None
    return project_mentor.suggest_questions(analysis, learning_path)


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/mentor/conversations/{{conversation_id}}/messages/{{message_id}}/feedback",
    response_model=ProjectMentorConversationPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Mentor"]
)
async def submit_project_mentor_feedback(
    project_id: str,
    conversation_id: str,
    message_id: str,
    payload: ProjectMentorFeedbackRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        conversation = await db_service.get_mentor_conversation(owner_session_id, project_id, conversation_id)
        if not project or not conversation:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor conversation not found.")
        updated = False
        for message in conversation.messages:
            if message.id == message_id and message.role == "assistant":
                message.feedback = ProjectMentorFeedback(rating=payload.rating, note=payload.note)
                updated = True
                break
        if not updated:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mentor message not found.")
        conversation.updated_at = datetime.now(timezone.utc)
        await db_service.update_mentor_conversation(conversation)
        return _public_mentor_conversation(conversation)
    except HTTPException:
        raise
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Mentor persistence is currently unavailable.")


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interviews",
    response_model=ProjectInterviewSessionPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Candidate Project Interview"]
)
async def create_project_interview_session(
    project_id: str,
    payload: ProjectInterviewConfig,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    project, analysis = await _get_project_and_completed_analysis(owner_session_id, project_id)
    try:
        project_root = project_storage.get_project_root(project.storage_key)
    except ProjectStorageError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Project source storage is currently unavailable.")
    try:
        learning_path = await db_service.get_latest_learning_path(owner_session_id, project_id)
        progress = await db_service.get_learning_progress(owner_session_id, project_id, learning_path.id) if learning_path and learning_path.id else None
        session = project_interview.create_session(project, analysis, learning_path, progress, project_root, payload)
        session.owner_uid = owner_session_id
        session.id = await db_service.create_project_interview_session(session)
        return _public_interview_session(session)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interviews",
    response_model=List[ProjectInterviewSessionSummary],
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Interview"]
)
async def list_project_interview_sessions(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
        sessions = await db_service.get_project_interview_sessions(owner_session_id, project_id)
        return [_interview_session_summary(session) for session in sessions]
    except HTTPException:
        raise
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")


@app.get(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interviews/{{session_id}}",
    response_model=ProjectInterviewSessionPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Interview"]
)
async def get_project_interview_session(
    project_id: str,
    session_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        session = await db_service.get_project_interview_session(owner_session_id, project_id, session_id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    if not project or not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    return _public_interview_session(session)


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interviews/{{session_id}}/answer",
    response_model=ProjectInterviewAnswerResponse,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Interview"]
)
async def answer_project_interview_question(
    project_id: str,
    session_id: str,
    payload: ProjectInterviewAnswerRequest,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        session = await db_service.get_project_interview_session(owner_session_id, project_id, session_id)
        analysis = await db_service.get_project_analysis(owner_session_id, project_id, session.analysis_id) if session else None
        learning_path = await db_service.get_latest_learning_path(owner_session_id, project_id) if project else None
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    if not project or not session or not analysis:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    try:
        session, evaluation = await project_interview.submit_answer(session, payload.answer, payload.question_id, analysis, learning_path, use_ai=True)
        await db_service.update_project_interview_session(session)
        public_session = _public_interview_session(session)
        return ProjectInterviewAnswerResponse(
            session=public_session,
            evaluation=_public_interview_evaluation(evaluation),
            next_question=public_session.current_question,
            final_report=public_session.final_report,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except OverflowError as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@app.post(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interviews/{{session_id}}/abandon",
    response_model=ProjectInterviewSessionPublic,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Interview"]
)
async def abandon_project_interview_session(
    project_id: str,
    session_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        session = await db_service.get_project_interview_session(owner_session_id, project_id, session_id)
        if not project or not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
        session = project_interview.abandon(session)
        await db_service.update_project_interview_session(session)
        return _public_interview_session(session)
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@app.delete(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}/interviews/{{session_id}}",
    status_code=status.HTTP_200_OK,
    tags=["Candidate Project Interview"]
)
async def delete_project_interview_session(
    project_id: str,
    session_id: str,
    owner_session_id: str = Depends(get_candidate_owner_id),
):
    _require_project_dependencies()
    try:
        project = await db_service.get_candidate_project(owner_session_id, project_id)
        deleted = await db_service.delete_project_interview_session(owner_session_id, project_id, session_id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Interview persistence is currently unavailable.")
    if not project or not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview session not found.")
    return {"success": True}


@app.delete(
    f"{settings.API_V1_STR}/candidate/projects/{{project_id}}",
    status_code=status.HTTP_200_OK,
    tags=["Candidate Projects"]
)
async def delete_candidate_project(project_id: str, owner_session_id: str = Depends(get_candidate_owner_id)):
    """
    Delete one candidate project and its stored source directory.
    """
    _require_project_dependencies()
    try:
        project = await db_service.delete_candidate_project(owner_session_id, project_id)
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Project persistence is currently unavailable.",
        )
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    project_storage.delete_storage_key(project.storage_key)
    return {"success": True}

@app.post("/token", tags=["Authentication"])
async def login_for_access_token():
    """
    Legacy demo JWT login endpoint retained only to return a clear migration response.
    """
    raise HTTPException(status_code=status.HTTP_410_GONE, detail="Legacy demo authentication is disabled.")


def hr_query_params(
    search: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    stage: Optional[str] = Query(default=None),
    tier: Optional[str] = Query(default=None),
    min_score: Optional[float] = Query(default=None),
    max_score: Optional[float] = Query(default=None),
    skills: Optional[str] = Query(default=None),
    sort: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    return {
        "search": search,
        "status": status,
        "stage": stage,
        "tier": tier,
        "min_score": min_score,
        "max_score": max_score,
        "skills": [item.strip() for item in (skills or "").split(",") if item.strip()],
        "sort": sort,
    }


async def hr_service_call(coro):
    try:
        return await coro
    except DatabaseUnavailableError:
        raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Database persistence is currently unavailable.")
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.get(f"{settings.API_V1_STR}/hr/jobs", tags=["HR Recruitment"])
async def hr_list_jobs(
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: AuthenticatedPrincipal = Depends(get_hr_user),
):
    return await hr_service_call(hr_recruitment.list_jobs(current_user, {"search": search, "status": status_filter}))


@app.post(f"{settings.API_V1_STR}/hr/jobs", status_code=status.HTTP_201_CREATED, tags=["HR Recruitment"])
async def hr_create_job(payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.create_job(current_user, payload))


@app.get(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}", tags=["HR Recruitment"])
async def hr_get_job(job_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.get_job(current_user, job_id))


@app.put(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}", tags=["HR Recruitment"])
async def hr_update_job(job_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_job(current_user, job_id, payload))


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/publish", tags=["HR Recruitment"])
async def hr_publish_job(job_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.set_job_status(current_user, job_id, "PUBLISHED"))


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/pause", tags=["HR Recruitment"])
async def hr_pause_job(job_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.set_job_status(current_user, job_id, "PAUSED"))


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/close", tags=["HR Recruitment"])
async def hr_close_job(job_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.set_job_status(current_user, job_id, "CLOSED"))


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/duplicate", status_code=status.HTTP_201_CREATED, tags=["HR Recruitment"])
async def hr_duplicate_job(job_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.duplicate_job(current_user, job_id))


@app.delete(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}", tags=["HR Recruitment"])
async def hr_delete_or_archive_job(job_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.delete_or_archive_job(current_user, job_id))


@app.get(f"{settings.API_V1_STR}/hr/settings", tags=["HR Recruitment"])
async def hr_get_settings(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.get_settings(current_user))


@app.put(f"{settings.API_V1_STR}/hr/settings", tags=["HR Recruitment"])
async def hr_update_settings(payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_settings(current_user, payload))


@app.post(f"{settings.API_V1_STR}/hr/settings/profile-picture", tags=["HR Recruitment"])
async def hr_upload_profile_picture(
    file: UploadFile = File(..., description="JPEG, PNG, or WebP profile picture."),
    current_user: AuthenticatedPrincipal = Depends(get_hr_user),
):
    max_bytes = settings.CANDIDATE_PROFILE_PICTURE_MAX_MB * 1024 * 1024
    existing_doc = await hr_recruitment.db.hr_settings.find_one({"owner_hr_uid": current_user.uid})
    existing_picture = (existing_doc or {}).get("profile_picture") or {}
    metadata = await _store_candidate_settings_upload(
        current_user.uid,
        "hr_profile_picture",
        file,
        {"image/jpeg", "image/png", "image/webp", "application/octet-stream", ""},
        {".jpg", ".jpeg", ".png", ".webp"},
        max_bytes,
    )
    now = datetime.now(timezone.utc)
    metadata_doc = metadata.model_dump()
    metadata_doc["storage_key"] = metadata.storage_key
    if existing_picture.get("storage_key") and existing_picture.get("storage_key") != metadata.storage_key:
        _candidate_settings_file_path(current_user.uid, "hr_profile_picture", existing_picture["storage_key"]).unlink(missing_ok=True)
    await hr_recruitment.db.hr_settings.update_one(
        {"owner_hr_uid": current_user.uid},
        {"$set": {"profile_picture": metadata_doc, "updated_at": now}, "$setOnInsert": {"owner_hr_uid": current_user.uid, "created_at": now}},
        upsert=True,
    )
    await hr_recruitment.db.app_users.update_one(
        {"firebase_uid": current_user.uid},
        {"$set": {"photo_url": f"{settings.API_V1_STR}/hr/settings/profile-picture/view", "updated_at": now}},
    )
    return await hr_service_call(hr_recruitment.get_settings(current_user))


@app.delete(f"{settings.API_V1_STR}/hr/settings/profile-picture", tags=["HR Recruitment"])
async def hr_delete_profile_picture(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    doc = await hr_recruitment.db.hr_settings.find_one({"owner_hr_uid": current_user.uid})
    picture = (doc or {}).get("profile_picture") or {}
    if picture.get("storage_key"):
        _candidate_settings_file_path(current_user.uid, "hr_profile_picture", picture["storage_key"]).unlink(missing_ok=True)
    now = datetime.now(timezone.utc)
    await hr_recruitment.db.hr_settings.update_one(
        {"owner_hr_uid": current_user.uid},
        {"$unset": {"profile_picture": ""}, "$set": {"updated_at": now}},
        upsert=False,
    )
    await hr_recruitment.db.app_users.update_one(
        {"firebase_uid": current_user.uid},
        {"$set": {"photo_url": "", "updated_at": now}},
    )
    return await hr_service_call(hr_recruitment.get_settings(current_user))


@app.get(f"{settings.API_V1_STR}/hr/settings/profile-picture/view", tags=["HR Recruitment"])
async def hr_view_profile_picture(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    doc = await hr_recruitment.db.hr_settings.find_one({"owner_hr_uid": current_user.uid})
    picture = (doc or {}).get("profile_picture") or {}
    if not picture.get("storage_key"):
        await hr_recruitment.db.app_users.update_one(
            {"firebase_uid": current_user.uid, "photo_url": f"{settings.API_V1_STR}/hr/settings/profile-picture/view"},
            {"$set": {"photo_url": "", "updated_at": datetime.now(timezone.utc)}},
        )
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROFILE_PICTURE_NOT_FOUND", "HR profile picture was not found.")
    path = _candidate_settings_existing_file_path(current_user.uid, "hr_profile_picture", picture["storage_key"])
    if not path.is_file():
        now = datetime.now(timezone.utc)
        await hr_recruitment.db.hr_settings.update_one(
            {"owner_hr_uid": current_user.uid},
            {"$unset": {"profile_picture": ""}, "$set": {"updated_at": now}},
        )
        await hr_recruitment.db.app_users.update_one(
            {"firebase_uid": current_user.uid, "photo_url": f"{settings.API_V1_STR}/hr/settings/profile-picture/view"},
            {"$set": {"photo_url": "", "updated_at": now}},
        )
        raise safe_error(status.HTTP_404_NOT_FOUND, "PROFILE_PICTURE_FILE_MISSING", "HR profile picture file is unavailable. Please upload it again.")
    return FileResponse(
        path,
        media_type=picture.get("content_type") or "application/octet-stream",
        headers={
            "Content-Disposition": _content_disposition("inline", picture.get("original_filename") or "hr-profile-picture"),
            "Cache-Control": "private, no-store",
        },
    )


@app.get(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications", tags=["HR Recruitment"])
async def hr_list_applications(
    job_id: str,
    search: Optional[str] = Query(default=None),
    stage: Optional[str] = Query(default=None),
    tier: Optional[str] = Query(default=None),
    min_score: Optional[float] = Query(default=None),
    max_score: Optional[float] = Query(default=None),
    skills: Optional[str] = Query(default=None),
    sort: Optional[str] = Query(default=None),
    current_user: AuthenticatedPrincipal = Depends(get_hr_user),
):
    filters = hr_query_params(search=search, stage=stage, tier=tier, min_score=min_score, max_score=max_score, skills=skills, sort=sort)
    return await hr_service_call(hr_recruitment.list_applications(current_user, job_id, filters))


@app.get(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}", tags=["HR Recruitment"])
async def hr_get_application(job_id: str, application_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.candidate_profile(current_user, job_id, application_id))


@app.put(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}/stage", tags=["HR Recruitment"])
async def hr_change_application_stage(job_id: str, application_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.change_stage(current_user, job_id, application_id, payload))


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}/notes", tags=["HR Recruitment"])
async def hr_add_note(job_id: str, application_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.add_note(current_user, job_id, application_id, payload))


@app.put(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}/tags", tags=["HR Recruitment"])
async def hr_update_tags(job_id: str, application_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_tags(current_user, job_id, application_id, payload))


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}/star", tags=["HR Recruitment"])
async def hr_star_application(job_id: str, application_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.star(current_user, job_id, application_id, payload))


@app.get(f"{settings.API_V1_STR}/hr/pipeline", tags=["HR Recruitment"])
async def hr_pipeline(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.pipeline(current_user))


@app.get(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/pipeline", tags=["HR Recruitment"])
async def hr_job_pipeline(job_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.pipeline(current_user, job_id))


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/candidate-comparison", tags=["HR Recruitment"])
async def hr_compare_candidates(job_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.compare(current_user, job_id, payload.get("application_ids") or [], payload.get("note", "")))


@app.get(f"{settings.API_V1_STR}/hr/interviews", tags=["HR Recruitment"])
async def hr_list_interviews(
    job_id: Optional[str] = Query(default=None),
    application_id: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    interview_type: Optional[str] = Query(default=None),
    current_user: AuthenticatedPrincipal = Depends(get_hr_user),
):
    return await hr_service_call(hr_recruitment.list_interviews(current_user, {"job_id": job_id, "application_id": application_id, "status": status_filter, "interview_type": interview_type}))


@app.post(f"{settings.API_V1_STR}/hr/interviews", status_code=status.HTTP_201_CREATED, tags=["HR Recruitment"])
async def hr_create_interview(payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.create_interview(current_user, payload))


@app.get(f"{settings.API_V1_STR}/hr/interviews/{{interview_id}}", tags=["HR Recruitment"])
async def hr_get_interview(interview_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    items = await hr_service_call(hr_recruitment.list_interviews(current_user, {}))
    match = next((item for item in items.get("interviews", []) if item.get("id") == interview_id), None)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Interview not found.")
    return match


@app.put(f"{settings.API_V1_STR}/hr/interviews/{{interview_id}}", tags=["HR Recruitment"])
async def hr_update_interview(interview_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_interview(current_user, interview_id, payload))


@app.post(f"{settings.API_V1_STR}/hr/interviews/{{interview_id}}/feedback", tags=["HR Recruitment"])
async def hr_add_interview_feedback(interview_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.add_feedback(current_user, interview_id, payload))


@app.post(f"{settings.API_V1_STR}/hr/interviews/{{interview_id}}/cancel", tags=["HR Recruitment"])
async def hr_cancel_interview(interview_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_interview(current_user, interview_id, {"status": "CANCELLED"}))


@app.delete(f"{settings.API_V1_STR}/hr/interviews/{{interview_id}}", tags=["HR Recruitment"])
async def hr_delete_interview(interview_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.delete_interview(current_user, interview_id))


@app.get(f"{settings.API_V1_STR}/hr/messages", tags=["HR Recruitment"])
async def hr_list_messages(application_id: Optional[str] = Query(default=None), current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.list_messages(current_user, {"application_id": application_id}))


@app.post(f"{settings.API_V1_STR}/hr/messages", status_code=status.HTTP_201_CREATED, tags=["HR Recruitment"])
async def hr_send_message(payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.send_message(current_user, payload))


@app.post(f"{settings.API_V1_STR}/hr/messages/{{message_id}}/archive", tags=["HR Recruitment"])
async def hr_archive_message(message_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.archive_message(current_user, message_id))


@app.get(f"{settings.API_V1_STR}/hr/notifications", tags=["HR Recruitment"])
async def hr_notifications(
    category: Optional[str] = Query(default=None),
    unread: bool = Query(default=False),
    current_user: AuthenticatedPrincipal = Depends(get_hr_user),
):
    return await hr_service_call(hr_recruitment.hr_notifications(current_user, category, unread))


@app.get(f"{settings.API_V1_STR}/hr/notifications/unread-count", tags=["HR Recruitment"])
async def hr_notification_unread_count(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.hr_unread_count(current_user))


@app.put(f"{settings.API_V1_STR}/hr/notifications/{{notification_id}}/read", tags=["HR Recruitment"])
async def hr_notification_read(notification_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_hr_notification(current_user, notification_id, "read"))


@app.post(f"{settings.API_V1_STR}/hr/notifications/read-all", tags=["HR Recruitment"])
async def hr_notification_read_all(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.mark_all_hr_notifications_read(current_user))


@app.get(f"{settings.API_V1_STR}/hr/templates", tags=["HR Recruitment"])
async def hr_templates(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.templates(current_user))


@app.post(f"{settings.API_V1_STR}/hr/templates", status_code=status.HTTP_201_CREATED, tags=["HR Recruitment"])
async def hr_create_template(payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.save_template(current_user, payload))


@app.put(f"{settings.API_V1_STR}/hr/templates/{{template_id}}", tags=["HR Recruitment"])
async def hr_update_template(template_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.save_template(current_user, payload, template_id))


@app.delete(f"{settings.API_V1_STR}/hr/templates/{{template_id}}", tags=["HR Recruitment"])
async def hr_delete_template(template_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.delete_template(current_user, template_id))


@app.get(f"{settings.API_V1_STR}/hr/analytics/overview", tags=["HR Recruitment"])
async def hr_analytics_overview(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.analytics_overview(current_user, {}))


@app.get(f"{settings.API_V1_STR}/hr/analytics/pipeline", tags=["HR Recruitment"])
async def hr_analytics_pipeline(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.analytics_overview(current_user, {}))


@app.get(f"{settings.API_V1_STR}/hr/analytics/jobs", tags=["HR Recruitment"])
async def hr_analytics_jobs(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.list_jobs(current_user, {}))


@app.get(f"{settings.API_V1_STR}/hr/analytics/interviews", tags=["HR Recruitment"])
async def hr_analytics_interviews(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.list_interviews(current_user, {}))


@app.get(f"{settings.API_V1_STR}/hr/analytics/offers", tags=["HR Recruitment"])
async def hr_analytics_offers(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.list_offers(current_user, {}))


@app.get(f"{settings.API_V1_STR}/hr/offers", tags=["HR Recruitment"])
async def hr_list_offers(status_filter: Optional[str] = Query(default=None, alias="status"), current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.list_offers(current_user, {"status": status_filter}))


@app.post(f"{settings.API_V1_STR}/hr/offers", status_code=status.HTTP_201_CREATED, tags=["HR Recruitment"])
async def hr_create_offer(payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.create_offer(current_user, payload))


@app.delete(f"{settings.API_V1_STR}/hr/offers/{{offer_id}}", tags=["HR Recruitment"])
async def hr_delete_offer(offer_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.delete_offer(current_user, offer_id))


@app.get(f"{settings.API_V1_STR}/hr/offers/{{offer_id}}", tags=["HR Recruitment"])
async def hr_get_offer(offer_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    offers = await hr_service_call(hr_recruitment.list_offers(current_user, {}))
    match = next((item for item in offers.get("offers", []) if item.get("id") == offer_id), None)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    return match


@app.put(f"{settings.API_V1_STR}/hr/offers/{{offer_id}}", tags=["HR Recruitment"])
async def hr_update_offer(offer_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    await hr_recruitment.db.recruitment_offers.update_one({"_id": ObjectId(offer_id) if ObjectId.is_valid(offer_id) else offer_id, "owner_hr_uid": current_user.uid}, {"$set": {**payload, "updated_at": datetime.now(timezone.utc)}})
    return await hr_get_offer(offer_id, current_user)


@app.post(f"{settings.API_V1_STR}/hr/offers/{{offer_id}}/approve", tags=["HR Recruitment"])
async def hr_approve_offer(offer_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_offer_status(current_user, offer_id, "APPROVED"))


@app.post(f"{settings.API_V1_STR}/hr/offers/{{offer_id}}/send", tags=["HR Recruitment"])
async def hr_send_offer(offer_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_offer_status(current_user, offer_id, "SENT"))


@app.post(f"{settings.API_V1_STR}/hr/offers/{{offer_id}}/withdraw", tags=["HR Recruitment"])
async def hr_withdraw_offer(offer_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    return await hr_service_call(hr_recruitment.update_offer_status(current_user, offer_id, "WITHDRAWN"))


@app.get(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}/resume/view", tags=["HR Recruitment"])
async def hr_resume_view(job_id: str, application_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    resume = await hr_service_call(hr_recruitment.application_resume_for_hr(current_user, job_id, application_id))
    return await _application_resume_response(resume["owner_uid"], resume, "inline")


@app.get(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}/resume/download", tags=["HR Recruitment"])
async def hr_resume_download(job_id: str, application_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    resume = await hr_service_call(hr_recruitment.application_resume_for_hr(current_user, job_id, application_id))
    return await _application_resume_response(resume["owner_uid"], resume, "attachment")


@app.post(f"{settings.API_V1_STR}/hr/jobs/{{job_id}}/applications/{{application_id}}/resume/retry-extraction", tags=["HR Recruitment"])
async def hr_resume_retry_extraction(job_id: str, application_id: str, current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    resume = await hr_service_call(hr_recruitment.application_resume_for_hr(current_user, job_id, application_id))
    path = _candidate_settings_existing_file_path(resume["owner_uid"], "application_resumes", resume.get("storage_key", ""))
    if not path.is_file():
        extraction = _resume_extraction_payload("", ["Original PDF file is unavailable; extraction cannot be retried."])
        extraction["extraction_status"] = "FAILED"
        extraction["parsed_status"] = "FAILED"
        return await hr_service_call(hr_recruitment.update_application_resume_extraction(current_user, job_id, application_id, extraction))
    try:
        with path.open("rb") as handle:
            _validate_pdf_bytes(handle.read(5))
        pdf_result = await asyncio.wait_for(PDFTool().run(file_path=str(path)), timeout=max(settings.RESUME_EVALUATION_PDF_TIMEOUT_SECONDS, 1))
        raw_text = _normalize_resume_text(pdf_result.get("extracted_text", ""))
        extraction = _resume_extraction_payload(raw_text, [] if raw_text else ["Parser returned no readable text."])
    except asyncio.TimeoutError:
        extraction = _resume_extraction_payload("", ["Resume extraction timed out."])
    except Exception as exc:
        extraction = _resume_extraction_payload("", [f"Resume extraction failed: {type(exc).__name__}."])
    if not extraction.get("extracted_plain_text"):
        extraction["extraction_status"] = "FAILED"
        extraction["parsed_status"] = "FAILED"
    return await hr_service_call(hr_recruitment.update_application_resume_extraction(current_user, job_id, application_id, extraction))


@app.get(f"{settings.API_V1_STR}/candidate/applications", tags=["Candidate Recruitment"])
async def candidate_applications(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_applications(current_user))


@app.get(f"{settings.API_V1_STR}/candidate/recruitment/dashboard", tags=["Candidate Recruitment"])
async def candidate_recruitment_dashboard(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_dashboard(current_user))


@app.get(f"{settings.API_V1_STR}/candidate/applications/{{application_id}}", tags=["Candidate Recruitment"])
async def candidate_application_detail(application_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_application(current_user, application_id))


@app.post(f"{settings.API_V1_STR}/candidate/applications/{{application_id}}/withdraw", tags=["Candidate Recruitment"])
async def candidate_withdraw_application(application_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.withdraw_candidate_application(current_user, application_id))


@app.get(f"{settings.API_V1_STR}/candidate/applications/{{application_id}}/resume/view", tags=["Candidate Recruitment"])
async def candidate_application_resume_view(application_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    resume = await hr_service_call(hr_recruitment.application_resume_for_candidate(current_user, application_id))
    return await _application_resume_response(resume["owner_uid"], resume, "inline")


@app.get(f"{settings.API_V1_STR}/candidate/applications/{{application_id}}/resume/download", tags=["Candidate Recruitment"])
async def candidate_application_resume_download(application_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    resume = await hr_service_call(hr_recruitment.application_resume_for_candidate(current_user, application_id))
    return await _application_resume_response(resume["owner_uid"], resume, "attachment")


@app.get(f"{settings.API_V1_STR}/candidate/notifications", tags=["Candidate Recruitment"])
async def candidate_notifications(
    category: Optional[str] = Query(default=None),
    unread: bool = Query(default=False),
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user),
):
    return await hr_service_call(hr_recruitment.candidate_notifications(current_user, category, unread))


@app.get(f"{settings.API_V1_STR}/candidate/notifications/unread-count", tags=["Candidate Recruitment"])
async def candidate_notification_unread_count(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_unread_count(current_user))


@app.put(f"{settings.API_V1_STR}/candidate/notifications/{{notification_id}}/read", tags=["Candidate Recruitment"])
async def candidate_notification_read(notification_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.update_candidate_notification(current_user, notification_id, "read"))


@app.put(f"{settings.API_V1_STR}/candidate/notifications/{{notification_id}}/unread", tags=["Candidate Recruitment"])
async def candidate_notification_unread(notification_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.update_candidate_notification(current_user, notification_id, "unread"))


@app.post(f"{settings.API_V1_STR}/candidate/notifications/read-all", tags=["Candidate Recruitment"])
async def candidate_notification_read_all(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.mark_all_candidate_notifications_read(current_user))


@app.delete(f"{settings.API_V1_STR}/candidate/notifications/{{notification_id}}", tags=["Candidate Recruitment"])
async def candidate_notification_delete(notification_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.update_candidate_notification(current_user, notification_id, "archive"))


@app.get(f"{settings.API_V1_STR}/candidate/messages", tags=["Candidate Recruitment"])
async def candidate_messages(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_messages(current_user))


@app.get(f"{settings.API_V1_STR}/candidate/offers", tags=["Candidate Recruitment"])
async def candidate_offers(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_offers(current_user))


@app.get(f"{settings.API_V1_STR}/candidate/offers/{{offer_id}}", tags=["Candidate Recruitment"])
async def candidate_offer(offer_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_offer(current_user, offer_id))


@app.post(f"{settings.API_V1_STR}/candidate/offers/{{offer_id}}/accept", tags=["Candidate Recruitment"])
async def candidate_offer_accept(offer_id: str, current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_offer_response(current_user, offer_id, "ACCEPTED"))


@app.post(f"{settings.API_V1_STR}/candidate/offers/{{offer_id}}/reject", tags=["Candidate Recruitment"])
async def candidate_offer_reject(offer_id: str, payload: Dict[str, Any], current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    return await hr_service_call(hr_recruitment.candidate_offer_response(current_user, offer_id, "REJECTED", payload.get("reason", "")))


@app.post(
    f"{settings.API_V1_STR}/jobs",
    status_code=status.HTTP_201_CREATED,
    tags=["Jobs Management"]
)
async def create_job(
    job: Job,
    current_user: AuthenticatedPrincipal = Depends(get_hr_user)
):
    """
    Manager/HR endpoint to create a job description.
    """
    try:
        created = await hr_recruitment.create_job(current_user, job.model_dump(exclude={"id"}))
    except DatabaseUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database persistence is currently unavailable.",
        ) from exc
    return {"success": True, "job_id": created["id"]}


@app.get(
    f"{settings.API_V1_STR}/jobs",
    response_model=List[Job],
    status_code=status.HTTP_200_OK,
    tags=["Jobs Management"]
)
async def get_jobs(current_user: AuthenticatedPrincipal = Depends(get_hr_user)):
    """
    Manager/HR endpoint to fetch all active job descriptions.
    """
    result = await hr_service_call(hr_recruitment.list_jobs(current_user, {}))
    return [Job(**item) for item in result.get("jobs", [])]


@app.get(
    f"{settings.API_V1_STR}/candidate/jobs",
    response_model=CandidateJobsResponse,
    status_code=status.HTTP_200_OK,
    tags=["Candidate Jobs"],
)
async def get_candidate_jobs(current_user: AuthenticatedPrincipal = Depends(get_candidate_user)):
    jobs = await db_service.get_jobs()
    visible_jobs = [JobPublic(**job.model_dump(exclude={"ranking"})) for job in jobs if is_candidate_visible_job(job)]
    return CandidateJobsResponse(jobs=visible_jobs)


@app.get(
    f"{settings.API_V1_STR}/jobs/{{job_id}}/candidates",
    status_code=status.HTTP_200_OK,
    tags=["Jobs Management"]
)
async def get_job_candidates(job_id: str, current_user: dict = Depends(get_hr_user)):
    """
    Manager/HR endpoint to fetch the ranked leaderboard of candidates for a specific job.
    """
    candidates = await db_service.get_candidates_for_job(job_id)
    return {"job_id": job_id, "leaderboard": candidates}


@app.post(
    f"{settings.API_V1_STR}/recruitment/evaluate",
    response_model=EvaluationResponse,
    status_code=status.HTTP_200_OK,
    tags=["Recruitment Workflow"]
)
async def evaluate_candidate(
    job_id: Optional[str] = Form(None, description="Target Job posting identifier."),
    custom_job_description: Optional[str] = Form(None, description="Playground mode: custom job description text."),
    candidate_id: Optional[str] = Form(None, description="Optional Candidate ID if pre-existing in database."),
    pending_evaluation_id: Optional[str] = Form(None, description="Pending resume evaluation to resume after Google OAuth."),
    frontend_return_path: Optional[str] = Form(None, description="Existing frontend route to return to after Google OAuth."),
    file: Optional[UploadFile] = File(None, description="Candidate resume file (PDF)."),
    current_user: AuthenticatedPrincipal = Depends(get_candidate_user)
):
    """
    Starts the full LangGraph recruitment workflow.
    If custom_job_description is provided instead of job_id, runs in Playground mode (no DB saves).
    """
    logger.info("[RESUME] Evaluation request received.")
    evaluation_started_at = asyncio.get_running_loop().time()
    candidate_settings: Optional[CandidateSettingsPublic] = None
    application_identity: Optional[Dict[str, Any]] = None
    application_resume_snapshot: Optional[Dict[str, Any]] = None
    pending_record: Optional[Dict[str, Any]] = None
    upload_filename = file.filename if file else "resume.pdf"
    upload_content_type = file.content_type if file else "application/pdf"
    tmp_path = ""

    if pending_evaluation_id:
        try:
            pending_record = load_pending_evaluation(pending_evaluation_id, owner_user_id=current_user.uid)
        except PendingEvaluationNotFound:
            raise safe_error(status.HTTP_404_NOT_FOUND, "PENDING_EVALUATION_NOT_FOUND", "Pending resume evaluation was not found.")
        except PendingEvaluationExpired:
            raise safe_error(status.HTTP_410_GONE, "PENDING_EVALUATION_EXPIRED", "Pending resume evaluation expired. Please upload the resume again.")
        except PendingEvaluationForbidden:
            raise safe_error(status.HTTP_403_FORBIDDEN, "PENDING_EVALUATION_FORBIDDEN", "Pending resume evaluation belongs to another user.")
        job_id = pending_record.get("job_id")
        custom_job_description = pending_record.get("custom_job_description")
        candidate_id = pending_record.get("candidate_id")
        upload_filename = pending_record.get("upload_filename") or upload_filename
        upload_content_type = pending_record.get("content_type") or upload_content_type
        logger.info("[RESUME] Pending evaluation resumed.")
    
    # Fetch job from database or use custom
    if job_id:
        job = await db_service.get_job(job_id)
        if not job:
            raise safe_error(status.HTTP_404_NOT_FOUND, "JOB_NOT_FOUND", "Selected job was not found.")
        if not is_candidate_visible_job(job):
            raise safe_error(status.HTTP_409_CONFLICT, "JOB_NOT_OPEN", "Selected job is no longer open for applications.")
        try:
            candidate_settings = await db_service.get_candidate_settings(current_user.uid)
        except DatabaseUnavailableError:
            raise safe_error(status.HTTP_503_SERVICE_UNAVAILABLE, "DATABASE_UNAVAILABLE", "Candidate settings are currently unavailable.")
        except LookupError:
            raise safe_error(status.HTTP_409_CONFLICT, "PROFILE_INCOMPLETE", "Complete your profile before applying for this role.")
        application_identity = _candidate_application_identity(current_user, candidate_settings)
        upload_name = sanitize_filename(upload_filename or "")
        upload_type = (upload_content_type or "").lower()
        if Path(upload_name).suffix.lower() != ".pdf" or upload_type not in {"application/pdf", "application/octet-stream", ""}:
            raise safe_error(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "UNSUPPORTED_FILE_TYPE", "Please upload a PDF resume.")
        job_description = job.job_description
    elif custom_job_description:
        job = Job(title="Custom Role (Playground)", job_description=custom_job_description, required_skills=[], preferred_skills=[], experience_required_years=0)
        job_description = custom_job_description
    else:
        raise HTTPException(status_code=400, detail="Must provide either job_id or custom_job_description.")
    
    # Save file to temp location
    raw_resume_text = ""
    pdf_result: Dict[str, Any] = {}
    if pending_record:
        tmp_path = pending_record.get("resume_file_path") or ""
        if not tmp_path or not Path(tmp_path).exists():
            raise safe_error(status.HTTP_410_GONE, "PENDING_RESUME_MISSING", "Pending resume file expired. Please upload the resume again.")
        content = Path(tmp_path).read_bytes()
        _validate_pdf_bytes(content)
    else:
        if file is None:
            raise safe_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "RESUME_FILE_REQUIRED", "Please upload a PDF resume.")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            content = await file.read()
            if job_id and len(content) > settings.CANDIDATE_RESUME_MAX_MB * 1024 * 1024:
                raise safe_error(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "FILE_TOO_LARGE", "Uploaded file is too large.")
            _validate_pdf_bytes(content)
            tmp.write(content)
            tmp_path = tmp.name

    logger.info("[GOOGLE_AUTH] Token check started.")
    oauth_status = get_google_oauth_status(refresh_if_possible=True)
    if oauth_status.get("authorization_required"):
        logger.info("[GOOGLE_AUTH] Authorization required: token missing or invalid.")
        if pending_record is None:
            pending_record = create_pending_evaluation(
                owner_user_id=current_user.uid,
                job_id=job_id,
                custom_job_description=custom_job_description,
                candidate_id=candidate_id,
                upload_filename=upload_filename or "resume.pdf",
                content_type=upload_content_type or "application/pdf",
                source_file_path=tmp_path,
                frontend_return_path=frontend_return_path or ("/candidate/playground" if custom_job_description else "/candidate/apply"),
            )
            logger.info("[RESUME] Pending evaluation created: %s", pending_record["pending_evaluation_id"])
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
        return google_authorization_required_payload(pending_record, oauth_status)

    if pending_record:
        try:
            pending_record = mark_pending_in_progress(pending_record["pending_evaluation_id"], owner_user_id=current_user.uid)
        except PendingEvaluationAlreadyUsed as exc:
            raise safe_error(status.HTTP_409_CONFLICT, "PENDING_EVALUATION_ALREADY_USED", str(exc))

    try:
        if job_id:
            pending_extraction = _resume_extraction_payload("", ["Resume extraction has not completed yet."])
            pending_extraction["extraction_status"] = "EXTRACTING"
            pending_extraction["parsed_status"] = "EXTRACTING"
            application_resume_snapshot = _store_application_resume_snapshot(
                current_user.uid,
                upload_filename or "application-resume.pdf",
                tmp_path,
                upload_content_type or "application/pdf",
                len(content),
                pending_extraction,
            )
        pdf_tool = PDFTool()
        pdf_result = await asyncio.wait_for(
            pdf_tool.run(file_path=tmp_path),
            timeout=max(settings.RESUME_EVALUATION_PDF_TIMEOUT_SECONDS, 1),
        )
        raw_resume_text = _normalize_resume_text(pdf_result.get("extracted_text", ""))
        if not raw_resume_text or raw_resume_text == "Failed to parse PDF.":
            if not job_id or application_resume_snapshot is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Failed to extract text from the provided PDF resume."
                )
            failed_extraction = _resume_extraction_payload("", ["Parser returned no readable text."])
            failed_extraction["extraction_status"] = "FAILED"
            failed_extraction["parsed_status"] = "FAILED"
            application_resume_snapshot.update(failed_extraction)
        if job_id and raw_resume_text:
            application_resume_snapshot.update(_resume_extraction_payload(raw_resume_text))
    except asyncio.TimeoutError:
        if not job_id or application_resume_snapshot is None:
            raise safe_error(status.HTTP_504_GATEWAY_TIMEOUT, "PDF_PARSE_TIMEOUT", "Resume parsing took too long. Please retry with a smaller or cleaner PDF.")
        failed_extraction = _resume_extraction_payload("", ["Resume extraction timed out."])
        failed_extraction["extraction_status"] = "FAILED"
        failed_extraction["parsed_status"] = "FAILED"
        application_resume_snapshot.update(failed_extraction)
    except Exception as exc:
        if not job_id or application_resume_snapshot is None:
            raise
        failed_extraction = _resume_extraction_payload("", [f"Resume extraction failed: {type(exc).__name__}."])
        failed_extraction["extraction_status"] = "FAILED"
        failed_extraction["parsed_status"] = "FAILED"
        application_resume_snapshot.update(failed_extraction)
    finally:
        if tmp_path and not pending_record and os.path.exists(tmp_path):
            os.remove(tmp_path)
    
    if (not raw_resume_text or raw_resume_text == "Failed to parse PDF.") and not job_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to extract text from the provided PDF resume."
        )
    resume_extraction_warnings = list((application_resume_snapshot or {}).get("extraction_warnings") or [])

    # Initialize state for LangGraph execution
    initial_state = {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "job_description": job_description,
        "raw_resume_text": raw_resume_text,
        "pdf_result": pdf_result,
        "candidate": None,
        "job": job,
        "extracted_links": [],
        "classified_links": [],
        "resume_intelligence": None,
        "verification_tasks": [],
        "tool_results": [],
        "tool_evidence": [],
        "evidence": None,
        "technical_evaluation": None,
        "verification_evaluation": None,
        "job_match_evaluation": None,
        "ranking": None,
        "scoring": None,
        "score_mode": None,
        "fallback_reason": None,
        "report": None,
        "google_doc_status": None,
        "email_status": None,
        "chat_history": [],
        "next_action": "parse",
        "errors": []
    }
    
    def remaining_evaluation_timeout() -> float:
        elapsed = asyncio.get_running_loop().time() - evaluation_started_at
        return max(1.0, settings.RESUME_EVALUATION_TOTAL_TIMEOUT_SECONDS - elapsed)

    result_state = None
    fallback_warnings: List[str] = list(resume_extraction_warnings)
    try:
        # Run graph workflow asynchronously
        graph_timeout = min(max(settings.RESUME_EVALUATION_GRAPH_TIMEOUT_SECONDS, 1), remaining_evaluation_timeout())
        result_state = await asyncio.wait_for(app_graph.ainvoke(initial_state), timeout=graph_timeout)
        result_state = await asyncio.wait_for(ensure_scored_state(result_state), timeout=remaining_evaluation_timeout())
        try:
            score_payload = public_resume_score_payload(result_state)
        except HTTPException as score_error:
            fallback_warnings.append(score_error.detail.get("message", "AI workflow did not generate a score.") if isinstance(score_error.detail, dict) else str(score_error.detail))
            result_state = await deterministic_resume_score_state(raw_resume_text, job_description, fallback_warnings)
            score_payload = public_resume_score_payload(result_state)
    except asyncio.TimeoutError:
        fallback_warnings.append("AI evaluation timed out. Deterministic fallback was used.")
        result_state = await deterministic_resume_score_state(raw_resume_text, job_description, fallback_warnings)
        score_payload = public_resume_score_payload(result_state)
    except Exception as graph_error:
        logger.warning("AI evaluation failed; deterministic fallback will be used: %s", graph_error)
        fallback_warnings.append(f"AI evaluation failed: {type(graph_error).__name__}. Deterministic fallback was used.")
        result_state = await deterministic_resume_score_state(raw_resume_text, job_description, fallback_warnings)
        score_payload = public_resume_score_payload(result_state)
    score_payload["warnings"] = list(dict.fromkeys([*(score_payload.get("warnings") or []), *resume_extraction_warnings]))

    try:
        
        # Save candidate profile to MongoDB to generate/retrieve a valid candidate_id (ONLY if job_id is provided)
        candidate = result_state.get("candidate")
        if candidate and job_id:
            candidate.name = application_identity["name"]
            candidate.email = application_identity["email"]
            candidate.phone = application_identity.get("phone")
            candidate.evaluations = {
                "technical": result_state.get("technical_evaluation").model_dump() if result_state.get("technical_evaluation") else None,
                "verification": result_state.get("verification_evaluation").model_dump() if result_state.get("verification_evaluation") else None,
                "job_match": result_state.get("job_match_evaluation").model_dump() if result_state.get("job_match_evaluation") else None,
            }
            saved_id = await db_service.save_candidate(candidate)
            result_state["candidate_id"] = saved_id
            candidate.id = saved_id
            
        # Save evaluation ranking to MongoDB in background or synchronously (ONLY if job_id is provided)
        if result_state.get("ranking") and result_state.get("candidate_id") and job_id:
            await db_service.save_ranking(
                candidate_id=result_state["candidate_id"],
                job_id=job_id,
                ranking=result_state["ranking"]
            )
            application_id = await hr_recruitment.create_application_from_evaluation(
                job_id=job_id,
                candidate_id=result_state["candidate_id"],
                ranking=result_state["ranking"],
                result_state=result_state,
                resume_filename=upload_filename or "",
                principal=current_user,
                candidate_settings=candidate_settings,
                application_resume=application_resume_snapshot,
            )
        else:
            application_id = None

        if pending_record:
            complete_pending_evaluation(pending_record["pending_evaluation_id"])
            logger.info("[RESUME] Evaluation completed.")
            
        return EvaluationResponse(
            success=True,
            candidate=result_state.get("candidate"),
            ranking=result_state.get("ranking"),
            reason=score_payload["feedback"],
            application={
                "id": application_id,
                "candidate_name": application_identity.get("name") if application_identity else None,
                "candidate_email": application_identity.get("email") if application_identity else None,
                "job_id": job_id,
                "job_title": job.title if job_id else None,
                "public_job_id": getattr(job, "public_job_id", None) if job_id else None,
                "resume_filename": (application_resume_snapshot or {}).get("original_filename"),
                "submitted_at": (application_resume_snapshot or {}).get("submitted_at"),
            } if application_id else None,
            **score_payload,
        )
    except Exception as e:
        if pending_record:
            fail_pending_evaluation(pending_record["pending_evaluation_id"], type(e).__name__)
        logger.error(f"Error during evaluation response handling: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evaluation failed: {str(e)}"
        )
 
 
@app.post(
    f"{settings.API_V1_STR}/recruitment/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    tags=["Recruitment Workflow"]
)
async def recruiter_chat(
    payload: ChatRequest,
    current_user: dict = Depends(get_hr_user)
):
    """
    Handles recruiter Q&A on top of candidate audit outcomes.
    Routes to the recruiter chat node within the LangGraph structure.
    """
    logger.info(f"Interacting with chat session: {payload.session_id}")
    
    candidate = await db_service.get_candidate(payload.candidate_id)
    if not candidate:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Candidate with ID {payload.candidate_id} not found."
        )

    job = await db_service.get_job(payload.job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job with ID {payload.job_id} not found."
        )

    evals = candidate.evaluations or {}
    ranking = await db_service.get_ranking(payload.candidate_id, payload.job_id)

    # Append user's new message to the chat history
    input_history = payload.history + [{"role": "user", "content": payload.message}]

    initial_state = {
        "candidate_id": candidate.id,
        "job_id": job.id,
        "job_description": job.job_description,
        "raw_resume_text": candidate.resume_text,
        "candidate": candidate,
        "job": job,
        "evidence": [],
        "technical_evaluation": evals.get("technical"),
        "verification_evaluation": evals.get("verification"),
        "job_match_evaluation": evals.get("job_match"),
        "ranking": ranking,
        "chat_history": input_history,
        "next_action": "recruiter_chat",
        "errors": []
    }

    try:
        from backend.graph.workflow import recruiter_chat_node
        
        # Run just the chat node directly to bypass the supervisor evaluation
        result_state = await recruiter_chat_node(initial_state)
        updated_history = result_state.get("chat_history", [])
        
        # Get the assistant's last message
        assistant_reply = ""
        if updated_history and updated_history[-1]["role"] == "assistant":
            assistant_reply = updated_history[-1]["content"]
        else:
            assistant_reply = "Sorry, I couldn't process that properly."
            updated_history.append({"role": "assistant", "content": assistant_reply})
            
        return ChatResponse(
            response=assistant_reply,
            updated_history=updated_history
        )
    except Exception as e:
        logger.error(f"Error during chat graph execution: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Chat graph execution failed: {str(e)}"
        )


if __name__ == "__main__":
    import os
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "127.0.0.1")
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)

