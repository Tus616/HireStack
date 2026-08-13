import uuid
from datetime import datetime, timezone
from pydantic import BaseModel, Field, EmailStr
from typing import List, Dict, Any, Optional, Literal

UserRole = Literal["candidate", "hr", "admin"]


class AuthenticatedPrincipal(BaseModel):
    uid: str
    email: Optional[EmailStr] = None
    email_verified: bool = False
    display_name: Optional[str] = None
    photo_url: Optional[str] = None
    role: UserRole = "candidate"
    provider: Optional[str] = None
    firebase_claims: Dict[str, Any] = Field(default_factory=dict, exclude=True)
    onboarding_completed: bool = False


class AppUser(BaseModel):
    id: Optional[str] = None
    firebase_uid: str
    email: Optional[EmailStr] = None
    normalized_email: Optional[str] = None
    display_name: Optional[str] = None
    photo_url: Optional[str] = None
    role: UserRole = "candidate"
    email_verified: bool = False
    phone_verified: bool = False
    signup_status: str = "pending_verification"
    phone_verified: bool = False
    signup_status: str = "pending_verification"
    phone_verified: bool = False
    signup_status: str = "pending_verification"
    auth_provider: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_login_at: Optional[datetime] = None
    is_active: bool = True
    legacy_candidate_session_ids: List[str] = Field(default_factory=list)
    onboarding_completed: bool = False


class AuthenticatedUserPublic(BaseModel):
    uid: str
    email: Optional[EmailStr] = None
    display_name: Optional[str] = None
    photo_url: Optional[str] = None
    role: UserRole = "candidate"
    email_verified: bool = False
    phone_verified: bool = False
    signup_status: str = "pending_verification"
    onboarding_completed: bool = False


class CandidateProfileSettings(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    display_name: Optional[str] = Field(default=None, max_length=80)
    professional_headline: Optional[str] = Field(default=None, max_length=160)
    bio: Optional[str] = Field(default=None, max_length=2000)
    location: Optional[str] = Field(default=None, max_length=120)
    phone_number: Optional[str] = Field(default=None, max_length=40)
    college_university: Optional[str] = Field(default=None, max_length=160)
    degree: Optional[str] = Field(default=None, max_length=160)
    graduation_year: Optional[int] = Field(default=None, ge=1950, le=2100)
    current_role_status: Optional[str] = Field(default=None, max_length=120)
    skills: List[str] = Field(default_factory=list, max_length=100)
    github_url: Optional[str] = Field(default=None, max_length=300)
    linkedin_url: Optional[str] = Field(default=None, max_length=300)
    portfolio_url: Optional[str] = Field(default=None, max_length=300)


class CandidatePreferencesSettings(BaseModel):
    preferred_interview_difficulty: str = "INTERMEDIATE"
    preferred_interview_type: str = "TECHNICAL"
    preferred_target_role: Optional[str] = Field(default=None, max_length=120)
    preferred_topics: List[str] = Field(default_factory=list, max_length=100)
    default_project_mentor_mode: str = "DEFAULT"
    default_project_interview_focus: str = "FULL_PROJECT"
    default_mock_interview_mode: Literal["TEXT", "VOICE", "VIDEO"] = "TEXT"
    mock_interview_auto_read_questions: bool = False
    mock_interview_speech_rate: float = Field(default=1.0, ge=0.5, le=1.5)
    mock_interview_speech_pitch: float = Field(default=1.0, ge=0.5, le=2.0)
    mock_interview_speech_volume: float = Field(default=1.0, ge=0.0, le=1.0)
    mock_interview_voice_name: Optional[str] = Field(default=None, max_length=160)
    mock_interview_transcript_language: str = Field(default="en-US", max_length=20)
    mock_interview_answer_time_limit_seconds: Optional[int] = Field(default=None, ge=30, le=1800)
    mock_interview_save_recordings: bool = False
    mock_interview_camera_quality: Literal["AUTO", "LOW", "MEDIUM", "HIGH"] = "AUTO"
    learning_reminders_enabled: bool = False
    auto_open_last_project: bool = False


class CandidateAppearanceSettings(BaseModel):
    theme: Literal["system", "light", "dark"] = "dark"
    density: Literal["compact", "comfortable"] = "comfortable"
    sidebar_default: Literal["expanded", "collapsed"] = "expanded"
    reduced_motion: bool = False


class CandidateStoredFilePublic(BaseModel):
    original_filename: str
    content_type: str
    size_bytes: int = Field(ge=0)
    uploaded_at: datetime
    storage_key: str = Field(exclude=True)
    public_url: Optional[str] = None
    parsed_status: Optional[str] = None
    extracted_skills: List[str] = Field(default_factory=list)
    summary: Optional[str] = None


class CandidateAccountInfoPublic(BaseModel):
    email: Optional[EmailStr] = None
    role: UserRole = "candidate"
    email_verified: bool = False
    phone_verified: bool = False
    signup_status: str = "pending_verification"
    phone_verified: bool = False
    signup_status: str = "pending_verification"
    auth_provider: Optional[str] = None
    created_at: Optional[datetime] = None


class CandidateSettingsPublic(BaseModel):
    profile: CandidateProfileSettings = Field(default_factory=CandidateProfileSettings)
    preferences: CandidatePreferencesSettings = Field(default_factory=CandidatePreferencesSettings)
    appearance: CandidateAppearanceSettings = Field(default_factory=CandidateAppearanceSettings)
    profile_picture: Optional[CandidateStoredFilePublic] = None
    resume: Optional[CandidateStoredFilePublic] = None
    account: CandidateAccountInfoPublic = Field(default_factory=CandidateAccountInfoPublic)
    onboarding_completed: bool = False
    profile_completed: bool = False


class CandidateOnboardingStatus(BaseModel):
    onboarding_completed: bool
    profile_completed: bool


class GeneralMentorMessage(BaseModel):
    id: str = Field(default_factory=lambda: f"message-{uuid.uuid4().hex}")
    role: Literal["user", "assistant"] = "user"
    content: str = Field(max_length=12000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    provider: str = "ai"
    stopped: bool = False


class GeneralMentorConversation(BaseModel):
    id: Optional[str] = None
    owner_uid: str
    title: str = "New Chat"
    messages: List[GeneralMentorMessage] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GeneralMentorConversationSummary(BaseModel):
    id: str
    title: str
    last_message_preview: str = ""
    message_count: int = 0
    updated_at: datetime


class GeneralMentorConversationPublic(BaseModel):
    id: str
    title: str
    messages: List[GeneralMentorMessage] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class GeneralMentorRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=4000)


class GeneralMentorResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message: GeneralMentorMessage
    assistant_message: GeneralMentorMessage


class AnonymousMigrationResult(BaseModel):
    migrated: bool
    already_migrated: bool = False
    counts: Dict[str, int] = Field(default_factory=dict)


class CandidateProjectExtracted(BaseModel):
    name: str = ""
    description: str = ""
    technologies: List[str] = Field(default_factory=list)
    project_url: Optional[str] = None
    repository_url: Optional[str] = None
    impact: Optional[str] = None


class Candidate(BaseModel):
    """
    Candidate model defining the core profile details of an applicant.
    """
    id: Optional[str] = Field(default=None, description="Unique identifier for the candidate, typically MongoDB ObjectId.")
    name: str = Field(..., description="Full name of the candidate.")
    email: EmailStr = Field(..., description="Contact email address.")
    phone: Optional[str] = Field(default=None, description="Contact phone number.")
    github_url: Optional[str] = Field(default=None, description="Link to candidate's GitHub profile.")
    portfolio_url: Optional[str] = Field(default=None, description="Link to candidate's personal portfolio or website.")
    linkedin_url: Optional[str] = Field(default=None, description="Link to candidate's LinkedIn profile.")
    extra_urls: List[str] = Field(default_factory=list, description="Other relevant URLs found in the resume (e.g. certificates, hackathons, coding platforms).")
    resume_text: str = Field(..., description="Raw text parsed from the candidate's resume.")
    skills: List[str] = Field(default_factory=list, description="List of skills extracted from the resume.")
    experience_years: float = Field(default=0.0, description="Total years of professional experience.")
    work_history: List[Dict[str, Any]] = Field(default_factory=list, description="Employment details (company, role, timeline).")
    education: List[Dict[str, Any]] = Field(default_factory=list, description="Education details (degree, major, school, year).")
    projects: List[CandidateProjectExtracted] = Field(default_factory=list, description="List of projects extracted from the resume.")
    evaluations: Optional[Dict[str, Any]] = Field(default=None, description="Detailed AI evaluations attached to this candidate.")


class Job(BaseModel):
    """
    Job model representing the hiring requirements and description.
    """
    id: Optional[str] = Field(default=None, description="Unique identifier for the job posting.")
    public_job_id: Optional[str] = Field(default=None, description="Readable immutable job identifier shown to HR and candidates.")
    title: str = Field(..., description="Job title.")
    job_description: str = Field(..., description="Raw text of the job description.")
    required_skills: List[str] = Field(..., description="List of mandatory technical and soft skills.")
    preferred_skills: List[str] = Field(default_factory=list, description="List of nice-to-have skills.")
    experience_required_years: float = Field(..., description="Minimum years of experience required.")
    status: str = Field(default="OPEN", description="Publication status for candidate visibility.")
    company: Optional[str] = Field(default=None, max_length=160)
    department: Optional[str] = Field(default=None, max_length=120)
    location: Optional[str] = Field(default=None, max_length=160)
    work_mode: Optional[str] = Field(default=None, max_length=40)
    employment_type: Optional[str] = Field(default=None, max_length=80)
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    currency: Optional[str] = Field(default=None, max_length=12)
    openings_count: Optional[int] = None
    application_deadline: Optional[datetime] = None
    hiring_manager: Optional[str] = Field(default=None, max_length=160)
    education_requirements: Optional[str] = Field(default=None, max_length=1000)
    max_experience_years: Optional[float] = None
    owner_hr_uid: Optional[str] = Field(default=None, exclude=True)
    owner_company: Optional[str] = Field(default=None, max_length=160)
    status_history: List[Dict[str, Any]] = Field(default_factory=list, exclude=True)
    updated_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    published_at: Optional[datetime] = None
    ranking: Optional["Ranking"] = Field(default=None, description="The final consensus ranking tier and decision.")


class JobPublic(BaseModel):
    id: Optional[str] = Field(default=None, description="Unique identifier for the job posting.")
    public_job_id: Optional[str] = None
    title: str
    job_description: str
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    experience_required_years: float
    status: str = "OPEN"
    company: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None
    created_at: Optional[datetime] = None
    published_at: Optional[datetime] = None


class CandidateJobsResponse(BaseModel):
    jobs: List[JobPublic] = Field(default_factory=list)


class Evidence(BaseModel):
    """
    Evidence model representing verified files, portfolios, or external records
    gathered by the system during verification tasks.
    """
    id: Optional[str] = Field(default=None, description="Unique identifier for this evidence record.")
    evidence_type: str = Field(..., description="Type of evidence: e.g., 'GitHub', 'DriveFile', 'WebsiteContent', 'YouTubeVideo', 'PDF', 'OCRText', 'Certificate'.")
    source_url: str = Field(..., description="Source URL or path where evidence was collected.")
    verification_status: str = Field(..., description="Verification status: e.g., 'verified_active', 'broken_link', 'failed_ocr', 'unverified'.")
    content_summary: str = Field(..., description="Brief summary of what was found or parsed from this source.")
    extracted_metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata captured (e.g., certificate issue date, github stars, video length).")


class CandidateProject(BaseModel):
    """
    Candidate-owned project intake record.
    The owner_session_id is prototype-only isolation and is not secure authentication.
    """
    id: Optional[str] = Field(default=None, description="Unique identifier for this project.")
    owner_session_id: str = Field(..., description="Anonymous candidate session UUID.")
    owner_uid: Optional[str] = Field(default=None, description="Verified Firebase UID owner.")
    name: str = Field(..., description="Display name for the imported project.")
    description: Optional[str] = Field(default=None, description="Candidate-provided or repository description.")
    source_type: Literal["github", "zip"] = Field(..., description="Project source type.")
    github_url: Optional[str] = Field(default=None, description="Normalized public GitHub repository URL.")
    github_owner: Optional[str] = Field(default=None, description="GitHub repository owner.")
    github_repo: Optional[str] = Field(default=None, description="GitHub repository name.")
    github_default_branch: Optional[str] = Field(default=None, description="GitHub default branch.")
    original_filename: Optional[str] = Field(default=None, description="Sanitized original ZIP filename.")
    storage_key: str = Field(..., description="Internal storage key, never an absolute path.")
    status: Literal["IMPORTING", "READY_FOR_ANALYSIS", "FAILED", "ANALYZING", "ANALYZED", "ANALYSIS_FAILED"] = Field(default="IMPORTING")
    file_count: int = Field(default=0, ge=0)
    total_size_bytes: int = Field(default=0, ge=0)
    primary_language: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: Optional[str] = Field(default=None)


class CandidateProjectPublic(BaseModel):
    """
    Public API shape for candidate projects.
    Excludes owner_session_id, storage_key, and filesystem details.
    """
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    source_type: Literal["github", "zip"]
    github_url: Optional[str] = None
    github_owner: Optional[str] = None
    github_repo: Optional[str] = None
    github_default_branch: Optional[str] = None
    original_filename: Optional[str] = None
    status: Literal["IMPORTING", "READY_FOR_ANALYSIS", "FAILED", "ANALYZING", "ANALYZED", "ANALYSIS_FAILED"]
    file_count: int = 0
    total_size_bytes: int = 0
    primary_language: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    error_message: Optional[str] = None


ProjectAnalysisStatus = Literal["QUEUED", "ANALYZING", "COMPLETED", "COMPLETED_WITHOUT_AI", "FAILED"]
AnalysisConfidence = Literal["HIGH", "MEDIUM", "LOW"]


class ProjectFileNode(BaseModel):
    name: str
    relative_path: str
    node_type: Literal["file", "folder"]
    file_category: Optional[str] = None
    extension: Optional[str] = None
    important: bool = False
    reason: Optional[str] = None
    children: List["ProjectFileNode"] = Field(default_factory=list)


class DetectedTechnology(BaseModel):
    name: str
    category: str
    confidence: AnalysisConfidence
    evidence_paths: List[str] = Field(default_factory=list)
    reason: str


class DetectedEntryPoint(BaseModel):
    relative_path: str
    component_type: str
    explanation: str
    confidence: AnalysisConfidence


class DetectedApiEndpoint(BaseModel):
    method: str
    route: str
    source_file: str
    handler: Optional[str] = None
    authentication: Optional[str] = None
    confidence: AnalysisConfidence = "MEDIUM"


class ArchitectureComponent(BaseModel):
    id: str
    name: str
    category: str
    description: str
    detected_technologies: List[str] = Field(default_factory=list)
    evidence_paths: List[str] = Field(default_factory=list)
    connects_to: List[str] = Field(default_factory=list)


class ProjectFeatureFlow(BaseModel):
    name: str
    confidence: AnalysisConfidence
    steps: List[str] = Field(default_factory=list)


class ProjectAnalysisNarrative(BaseModel):
    overview: str
    problem_solved: str
    target_users: str
    architecture_explanation: str
    main_module_explanations: List[str] = Field(default_factory=list)
    key_feature_explanations: List[str] = Field(default_factory=list)
    important_technical_decisions: List[str] = Field(default_factory=list)
    likely_interview_talking_points: List[str] = Field(default_factory=list)
    project_limitations: List[str] = Field(default_factory=list)
    recommended_learning_order: List[str] = Field(default_factory=list)


class CandidateProjectAnalysis(BaseModel):
    id: Optional[str] = None
    project_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    status: ProjectAnalysisStatus = "QUEUED"
    analysis_version: str = "project-analysis-v1"
    source_fingerprint: Optional[str] = None
    project_name: str
    project_type: str = "unknown"
    project_type_confidence: AnalysisConfidence = "LOW"
    project_summary: str = ""
    primary_language: Optional[str] = None
    languages: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    technologies: List[DetectedTechnology] = Field(default_factory=list)
    important_files: List[Dict[str, str]] = Field(default_factory=list)
    entry_points: List[DetectedEntryPoint] = Field(default_factory=list)
    api_endpoints: List[DetectedApiEndpoint] = Field(default_factory=list)
    database_technologies: List[str] = Field(default_factory=list)
    external_services: List[str] = Field(default_factory=list)
    architecture_components: List[ArchitectureComponent] = Field(default_factory=list)
    feature_flows: List[ProjectFeatureFlow] = Field(default_factory=list)
    file_tree: List[ProjectFileNode] = Field(default_factory=list)
    statistics: Dict[str, Any] = Field(default_factory=dict)
    ai_narrative: Optional[ProjectAnalysisNarrative] = None
    warnings: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None


class CandidateProjectAnalysisPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    status: ProjectAnalysisStatus
    analysis_version: str
    source_fingerprint: Optional[str] = None
    project_name: str
    project_type: str
    project_type_confidence: AnalysisConfidence = "LOW"
    project_summary: str = ""
    primary_language: Optional[str] = None
    languages: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    technologies: List[DetectedTechnology] = Field(default_factory=list)
    important_files: List[Dict[str, str]] = Field(default_factory=list)
    entry_points: List[DetectedEntryPoint] = Field(default_factory=list)
    api_endpoints: List[DetectedApiEndpoint] = Field(default_factory=list)
    database_technologies: List[str] = Field(default_factory=list)
    external_services: List[str] = Field(default_factory=list)
    architecture_components: List[ArchitectureComponent] = Field(default_factory=list)
    feature_flows: List[ProjectFeatureFlow] = Field(default_factory=list)
    file_tree: List[ProjectFileNode] = Field(default_factory=list)
    statistics: Dict[str, Any] = Field(default_factory=dict)
    ai_narrative: Optional[ProjectAnalysisNarrative] = None
    warnings: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None


class AnalysisStartResponse(BaseModel):
    analysis_id: str
    project_id: str
    status: ProjectAnalysisStatus
    message: str


ArchitectureDiagramType = Literal[
    "OVERALL_SYSTEM",
    "FRONTEND_BACKEND_DATABASE",
    "API_REQUEST_FLOW",
    "AUTHENTICATION_FLOW",
    "FEATURE_FLOW",
    "EXTERNAL_INTEGRATIONS",
    "DATA_MODEL_RELATIONSHIPS",
]
ArchitectureGenerationStatus = Literal["READY", "FAILED"]


class ArchitectureEvidence(BaseModel):
    source_type: str
    relative_path: Optional[str] = None
    label: str
    confidence: AnalysisConfidence = "MEDIUM"


class ArchitectureNode(BaseModel):
    id: str
    label: str
    node_type: str
    description: str
    related_paths: List[str] = Field(default_factory=list)
    confidence: AnalysisConfidence = "MEDIUM"
    evidence: List[ArchitectureEvidence] = Field(default_factory=list)


class ArchitectureEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    description: Optional[str] = None
    confidence: AnalysisConfidence = "MEDIUM"
    evidence: List[ArchitectureEvidence] = Field(default_factory=list)


class ArchitectureDiagram(BaseModel):
    diagram_type: ArchitectureDiagramType
    title: str
    description: str
    status: ArchitectureGenerationStatus = "READY"
    nodes: List[ArchitectureNode] = Field(default_factory=list)
    edges: List[ArchitectureEdge] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ArchitectureDiagramSet(BaseModel):
    id: Optional[str] = None
    project_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    source_analysis_id: str
    version: str = "architecture-diagram-v1"
    status: ArchitectureGenerationStatus = "READY"
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    diagrams: List[ArchitectureDiagram] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ArchitectureDiagramSetPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    source_analysis_id: str
    version: str
    status: ArchitectureGenerationStatus
    generated_at: datetime
    diagrams: List[ArchitectureDiagram]
    warnings: List[str] = Field(default_factory=list)


CodebaseSearchIntent = Literal[
    "FIND_IMPLEMENTATION",
    "EXPLAIN_FLOW",
    "FIND_API",
    "FIND_DATABASE_MODEL",
    "FIND_CONFIG",
    "EXPLAIN_ARCHITECTURE",
    "FIND_ENTRY_POINT",
    "FIND_ERROR_HANDLING",
    "FIND_SECURITY_LOGIC",
    "FIND_DEPENDENCY_USAGE",
    "GENERAL_PROJECT_QUESTION",
]


class CodebaseSearchRequest(BaseModel):
    question: str = Field(..., min_length=1)
    conversation_id: Optional[str] = None


class CodebaseSearchEvidence(BaseModel):
    relative_path: Optional[str] = None
    evidence_type: str
    symbol: Optional[str] = None
    snippet: Optional[str] = None
    summary: str
    relevance_score: float = Field(default=0, ge=0, le=100)
    explanation: str


class CodebaseSearchSuggestion(BaseModel):
    question: str
    reason: str


class CodebaseSearchResponse(BaseModel):
    conversation_id: str
    answer: str
    intent: CodebaseSearchIntent
    confidence: AnalysisConfidence = "LOW"
    evidence: List[CodebaseSearchEvidence] = Field(default_factory=list)
    related_files: List[str] = Field(default_factory=list)
    related_symbols: List[str] = Field(default_factory=list)
    related_apis: List[str] = Field(default_factory=list)
    related_architecture_nodes: List[str] = Field(default_factory=list)
    follow_up_suggestions: List[CodebaseSearchSuggestion] = Field(default_factory=list)
    provider_used: str = "deterministic"
    fallback_used: bool = True
    warnings: List[str] = Field(default_factory=list)


class CodebaseSearchMessage(BaseModel):
    id: str = Field(default_factory=lambda: f"msg-{uuid.uuid4().hex}")
    role: Literal["user", "assistant"]
    content: str
    response: Optional[CodebaseSearchResponse] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CodebaseSearchConversation(BaseModel):
    id: Optional[str] = None
    project_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    title: str
    messages: List[CodebaseSearchMessage] = Field(default_factory=list)
    provider_used: str = "deterministic"
    fallback_used: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CodebaseSearchConversationSummary(BaseModel):
    id: str
    title: str
    last_message_preview: Optional[str] = None
    updated_at: datetime


class CodebaseSearchConversationPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    title: str
    messages: List[CodebaseSearchMessage] = Field(default_factory=list)
    provider_used: str = "deterministic"
    fallback_used: bool = True
    created_at: datetime
    updated_at: datetime


class CodebaseSearchFeedback(BaseModel):
    conversation_id: str
    message_id: Optional[str] = None
    rating: Literal["HELPFUL", "NOT_HELPFUL"]


ProjectQuestionCategory = Literal[
    "PROJECT_OVERVIEW",
    "ARCHITECTURE",
    "FRONTEND",
    "BACKEND",
    "APIS",
    "DATABASE",
    "AUTHENTICATION_SECURITY",
    "FEATURE_FLOWS",
    "ERROR_HANDLING",
    "SCALABILITY",
    "TESTING",
    "DEBUGGING",
    "DESIGN_DECISIONS",
    "DEPLOYMENT_READINESS",
    "PROJECT_IMPROVEMENTS",
]
ProjectQuestionDifficulty = Literal["EASY", "MEDIUM", "HARD", "FOLLOW_UP"]
ProjectQuestionStyle = Literal[
    "CONCEPTUAL",
    "EXPLAIN_THE_FLOW",
    "WHY_DID_YOU_CHOOSE",
    "DEBUGGING_SCENARIO",
    "TRADE_OFF_QUESTION",
    "SCALABILITY_QUESTION",
    "SECURITY_QUESTION",
    "FILE_MODULE_SPECIFIC",
    "API_SPECIFIC",
    "DATABASE_SPECIFIC",
]
ProjectQuestionPreset = Literal[
    "CUSTOM",
    "QUICK_PROJECT_REVISION",
    "ARCHITECTURE_ROUND",
    "BACKEND_DEEP_DIVE",
    "SECURITY_AND_AUTHENTICATION",
    "FULL_TECHNICAL_ROUND",
    "HARD_FOLLOW_UP_ROUND",
]


class ProjectQuestionEvidence(BaseModel):
    relative_path: Optional[str] = None
    evidence_type: str
    symbol: Optional[str] = None
    api_route: Optional[str] = None
    architecture_node: Optional[str] = None
    feature_flow: Optional[str] = None
    confidence: AnalysisConfidence = "MEDIUM"
    summary: str = Field(default="", max_length=500)


class ProjectInterviewPracticeQuestion(BaseModel):
    id: str = Field(default_factory=lambda: f"pq-{uuid.uuid4().hex}")
    question_text: str
    category: ProjectQuestionCategory
    difficulty: ProjectQuestionDifficulty
    style: ProjectQuestionStyle
    related_area_label: Optional[str] = None
    evidence: List[ProjectQuestionEvidence] = Field(default_factory=list)
    expected_concepts: List[str] = Field(default_factory=list)
    model_answer: Optional[str] = None
    answered: bool = False
    bookmarked: bool = False


class ProjectInterviewPracticeQuestionPublic(BaseModel):
    id: str
    question_text: str
    category: ProjectQuestionCategory
    difficulty: ProjectQuestionDifficulty
    style: ProjectQuestionStyle
    related_area_label: Optional[str] = None
    evidence_available: bool = True
    evidence: List[ProjectQuestionEvidence] = Field(default_factory=list)
    answered: bool = False
    bookmarked: bool = False


class ProjectQuestionGenerationRequest(BaseModel):
    categories: List[ProjectQuestionCategory] = Field(default_factory=list)
    difficulty: ProjectQuestionDifficulty = "MEDIUM"
    question_count: int = 5
    include_followups: bool = False
    focus_area: Optional[str] = Field(default=None, max_length=160)
    interview_style: ProjectQuestionStyle = "CONCEPTUAL"
    preset: ProjectQuestionPreset = "CUSTOM"
    force: bool = False


class ProjectQuestionSet(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    title: str
    config_hash: str
    preset: ProjectQuestionPreset = "CUSTOM"
    categories: List[ProjectQuestionCategory] = Field(default_factory=list)
    difficulty: ProjectQuestionDifficulty = "MEDIUM"
    question_count: int = 5
    include_followups: bool = False
    focus_area: Optional[str] = None
    interview_style: ProjectQuestionStyle = "CONCEPTUAL"
    questions: List[ProjectInterviewPracticeQuestion] = Field(default_factory=list)
    provider_used: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectQuestionSetSummary(BaseModel):
    id: str
    title: str
    preset: ProjectQuestionPreset
    difficulty: ProjectQuestionDifficulty
    question_count: int
    answered_count: int = 0
    bookmarked_count: int = 0
    provider_used: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    created_at: datetime
    updated_at: datetime


class ProjectQuestionSetResponse(BaseModel):
    id: str
    project_id: str
    analysis_id: str
    title: str
    preset: ProjectQuestionPreset
    categories: List[ProjectQuestionCategory] = Field(default_factory=list)
    difficulty: ProjectQuestionDifficulty
    question_count: int
    include_followups: bool = False
    focus_area: Optional[str] = None
    interview_style: ProjectQuestionStyle
    questions: List[ProjectInterviewPracticeQuestionPublic] = Field(default_factory=list)
    provider_used: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    created_at: datetime
    updated_at: datetime


class ProjectQuestionAnswerRequest(BaseModel):
    question_id: str
    answer: str = Field(..., min_length=1, max_length=8000)


class ProjectQuestionEvaluation(BaseModel):
    question_id: str
    score: float = Field(ge=0, le=100)
    strengths: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)
    clarity_feedback: str = ""
    technical_grounding: str = ""
    better_answer_structure: str = ""
    related_learning_lesson: Optional[str] = None
    related_codebase_search_suggestion: Optional[str] = None
    related_mentor_question: Optional[str] = None
    model_answer: Optional[str] = None
    provider_used: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True


class ProjectQuestionAttempt(BaseModel):
    id: Optional[str] = None
    project_id: str
    question_set_id: str
    question_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    answer: str
    evaluation: ProjectQuestionEvaluation
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectQuestionAttemptPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    question_set_id: str
    question_id: str
    answer: str
    evaluation: ProjectQuestionEvaluation
    created_at: datetime


class ProjectQuestionAnswerResponse(BaseModel):
    question_set: ProjectQuestionSetResponse
    attempt: ProjectQuestionAttemptPublic
    evaluation: ProjectQuestionEvaluation


class ProjectQuestionBookmarkRequest(BaseModel):
    question_id: str
    bookmarked: bool = True


ResumeProjectBulletPreset = Literal[
    "TWO_CONCISE",
    "THREE_BALANCED",
    "FOUR_DETAILED",
    "TECHNICAL_INTERNSHIP",
    "PRODUCT_IMPACT",
    "BACKEND_FOCUSED",
    "FRONTEND_FOCUSED",
    "FULL_STACK_FOCUSED",
    "AI_ML_FOCUSED",
]
ResumeProjectStatus = Literal["ACADEMIC", "PERSONAL", "HACKATHON", "INTERNSHIP", "PRODUCTION"]
ResumeProjectExportFormat = Literal["TEXT", "MARKDOWN", "JSON"]


class CandidateProjectMetric(BaseModel):
    id: str = Field(default_factory=lambda: f"metric-{uuid.uuid4().hex}")
    name: str = Field(..., min_length=1, max_length=80)
    value: str = Field(..., min_length=1, max_length=80)
    unit: Optional[str] = Field(default=None, max_length=40)
    explanation: str = Field(default="", max_length=300)
    evidence_note: str = Field(default="", max_length=300)
    candidate_confirmed: bool = False
    candidate_provided: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ResumeProjectContribution(BaseModel):
    project_type: Literal["INDIVIDUAL", "TEAM"] = "INDIVIDUAL"
    role: Optional[str] = Field(default=None, max_length=120)
    implemented_features: List[str] = Field(default_factory=list, max_length=20)
    technologies_used: List[str] = Field(default_factory=list, max_length=30)
    responsibilities: List[str] = Field(default_factory=list, max_length=20)
    duration: Optional[str] = Field(default=None, max_length=80)
    project_status: ResumeProjectStatus = "PERSONAL"
    github_url: Optional[str] = Field(default=None, max_length=300)
    live_demo_url: Optional[str] = Field(default=None, max_length=300)
    portfolio_url: Optional[str] = Field(default=None, max_length=300)


class ResumeProjectEvidence(BaseModel):
    relative_path: Optional[str] = None
    evidence_type: str
    symbol: Optional[str] = None
    api_route: Optional[str] = None
    feature_flow: Optional[str] = None
    architecture_node: Optional[str] = None
    technology: Optional[str] = None
    confidence: AnalysisConfidence = "MEDIUM"
    summary: str = Field(default="", max_length=500)


class ResumeProjectBullet(BaseModel):
    id: str = Field(default_factory=lambda: f"bullet-{uuid.uuid4().hex}")
    text: str
    style: ResumeProjectBulletPreset = "THREE_BALANCED"
    evidence: List[ResumeProjectEvidence] = Field(default_factory=list)
    uses_candidate_metric_ids: List[str] = Field(default_factory=list)


class ResumeProjectATSQuality(BaseModel):
    score: float = Field(ge=0, le=100)
    strengths: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    recommended_edits: List[str] = Field(default_factory=list)


class ResumeProjectDraft(BaseModel):
    one_line_summary: str = ""
    short_description: str = ""
    bullets: List[ResumeProjectBullet] = Field(default_factory=list)
    tech_stack_line: str = ""
    hr_friendly_explanation: str = ""
    technical_interviewer_explanation: str = ""
    github_readme_summary: str = ""
    talking_points: List[str] = Field(default_factory=list)
    title_suggestions: List[str] = Field(default_factory=list)
    improvement_suggestions: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    quality: ResumeProjectATSQuality = Field(default_factory=lambda: ResumeProjectATSQuality(score=0))


class ResumeProjectOptimizationRequest(BaseModel):
    bullet_preset: ResumeProjectBulletPreset = "THREE_BALANCED"
    contribution: ResumeProjectContribution = Field(default_factory=ResumeProjectContribution)
    metric_ids: List[str] = Field(default_factory=list)
    focus_area: Optional[str] = Field(default=None, max_length=160)
    force: bool = False


class ResumeProjectVersion(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    title: str
    config_hash: str
    bullet_preset: ResumeProjectBulletPreset = "THREE_BALANCED"
    contribution: ResumeProjectContribution = Field(default_factory=ResumeProjectContribution)
    metrics: List[CandidateProjectMetric] = Field(default_factory=list)
    draft: ResumeProjectDraft
    provider_used: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ResumeProjectVersionSummary(BaseModel):
    id: str
    title: str
    bullet_preset: ResumeProjectBulletPreset
    bullet_count: int = 0
    quality_score: float = 0
    provider_used: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    created_at: datetime
    updated_at: datetime


class ResumeProjectOptimizationResponse(BaseModel):
    id: str
    project_id: str
    analysis_id: str
    title: str
    bullet_preset: ResumeProjectBulletPreset
    contribution: ResumeProjectContribution
    metrics: List[CandidateProjectMetric] = Field(default_factory=list)
    draft: ResumeProjectDraft
    provider_used: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    created_at: datetime
    updated_at: datetime


class ResumeProjectVersionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    draft: ResumeProjectDraft


class ResumeProjectMetricRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    value: str = Field(..., min_length=1, max_length=80)
    unit: Optional[str] = Field(default=None, max_length=40)
    explanation: str = Field(default="", max_length=300)
    evidence_note: str = Field(default="", max_length=300)
    candidate_confirmed: bool = False


class ResumeProjectExportRequest(BaseModel):
    version_id: str
    export_format: ResumeProjectExportFormat = "MARKDOWN"
    include_metrics: bool = True


class ResumeProjectExportResponse(BaseModel):
    filename: str
    content_type: str
    content: str


LearningPathStatus = Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]
LessonStatus = Literal["LOCKED", "AVAILABLE", "IN_PROGRESS", "COMPLETED"]
LessonQuestionType = Literal["single-choice", "multiple-choice", "true/false", "short-answer"]


class LessonQuestion(BaseModel):
    id: str
    question_type: LessonQuestionType
    prompt: str
    options: List[str] = Field(default_factory=list)
    correct_answers: List[str] = Field(default_factory=list)
    expected_keywords: List[str] = Field(default_factory=list)
    explanation: str = ""
    review_section: Optional[str] = None


class LessonQuestionPublic(BaseModel):
    id: str
    question_type: LessonQuestionType
    prompt: str
    options: List[str] = Field(default_factory=list)


class LessonKnowledgeCheck(BaseModel):
    questions: List[LessonQuestion] = Field(default_factory=list)


class LessonKnowledgeCheckPublic(BaseModel):
    questions: List[LessonQuestionPublic] = Field(default_factory=list)


class LessonSection(BaseModel):
    title: str
    body: str
    flow_steps: List[str] = Field(default_factory=list)
    takeaways: List[str] = Field(default_factory=list)


class ProjectLesson(BaseModel):
    id: str
    module_id: str
    order: int
    title: str
    objective: str
    estimated_minutes: int = Field(default=8, ge=1, le=45)
    difficulty: Literal["Beginner", "Intermediate", "Advanced"] = "Beginner"
    sections: List[LessonSection] = Field(default_factory=list)
    important_files: List[Dict[str, str]] = Field(default_factory=list)
    technologies: List[str] = Field(default_factory=list)
    feature_flows: List[str] = Field(default_factory=list)
    interview_takeaways: List[str] = Field(default_factory=list)
    knowledge_check: LessonKnowledgeCheck = Field(default_factory=LessonKnowledgeCheck)
    fallback_content_used: bool = False


class ProjectLessonPublic(BaseModel):
    id: str
    module_id: str
    order: int
    title: str
    objective: str
    estimated_minutes: int
    difficulty: Literal["Beginner", "Intermediate", "Advanced"]
    sections: List[LessonSection] = Field(default_factory=list)
    important_files: List[Dict[str, str]] = Field(default_factory=list)
    technologies: List[str] = Field(default_factory=list)
    feature_flows: List[str] = Field(default_factory=list)
    interview_takeaways: List[str] = Field(default_factory=list)
    knowledge_check: LessonKnowledgeCheckPublic = Field(default_factory=LessonKnowledgeCheckPublic)
    fallback_content_used: bool = False


class ProjectLearningModule(BaseModel):
    id: str
    order: int
    title: str
    description: str
    lessons: List[ProjectLesson] = Field(default_factory=list)


class ProjectLearningModulePublic(BaseModel):
    id: str
    order: int
    title: str
    description: str
    lessons: List[ProjectLessonPublic] = Field(default_factory=list)


class ProjectLearningPath(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    learning_version: str = "project-learning-v1"
    analysis_version: str = "project-analysis-v1"
    source_fingerprint: Optional[str] = None
    title: str
    description: str
    modules: List[ProjectLearningModule] = Field(default_factory=list)
    total_lessons: int = 0
    generated_with_ai: bool = False
    status: LearningPathStatus = "NOT_STARTED"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectLearningPathPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    learning_version: str
    analysis_version: str
    source_fingerprint: Optional[str] = None
    title: str
    description: str
    modules: List[ProjectLearningModulePublic] = Field(default_factory=list)
    total_lessons: int = 0
    generated_with_ai: bool = False
    status: LearningPathStatus = "NOT_STARTED"
    created_at: datetime
    updated_at: datetime


class LessonProgress(BaseModel):
    lesson_id: str
    status: LessonStatus = "AVAILABLE"
    best_score: Optional[float] = None
    attempts: int = 0
    completed_at: Optional[datetime] = None


class ProjectLearningProgress(BaseModel):
    id: Optional[str] = None
    project_id: str
    learning_path_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    completed_lesson_ids: List[str] = Field(default_factory=list)
    current_lesson_id: Optional[str] = None
    lesson_scores: Dict[str, float] = Field(default_factory=dict)
    lesson_progress: Dict[str, LessonProgress] = Field(default_factory=dict)
    module_progress: Dict[str, float] = Field(default_factory=dict)
    overall_progress_percent: float = 0.0
    status: LearningPathStatus = "NOT_STARTED"
    last_activity_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class ProjectLearningProgressPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    learning_path_id: str
    completed_lesson_ids: List[str] = Field(default_factory=list)
    current_lesson_id: Optional[str] = None
    lesson_scores: Dict[str, float] = Field(default_factory=dict)
    lesson_progress: Dict[str, LessonProgress] = Field(default_factory=dict)
    module_progress: Dict[str, float] = Field(default_factory=dict)
    overall_progress_percent: float = 0.0
    status: LearningPathStatus = "NOT_STARTED"
    last_activity_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class LessonAnswerSubmission(BaseModel):
    question_id: str
    answer: Any


class LessonSubmitRequest(BaseModel):
    answers: List[LessonAnswerSubmission] = Field(default_factory=list)


class LessonQuestionResult(BaseModel):
    question_id: str
    correct: Optional[bool] = None
    score: float = 0.0
    feedback: str
    review_section: Optional[str] = None


class LessonAttempt(BaseModel):
    id: Optional[str] = None
    project_id: str
    learning_path_id: str
    lesson_id: str
    owner_session_id: str
    owner_uid: Optional[str] = None
    submitted_answers: List[LessonAnswerSubmission] = Field(default_factory=list)
    question_results: List[LessonQuestionResult] = Field(default_factory=list)
    score: float = 0.0
    feedback: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LessonAttemptPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    learning_path_id: str
    lesson_id: str
    submitted_answers: List[LessonAnswerSubmission] = Field(default_factory=list)
    question_results: List[LessonQuestionResult] = Field(default_factory=list)
    score: float = 0.0
    feedback: str = ""
    created_at: datetime


class LessonReflection(BaseModel):
    lesson_id: str
    prompt: str
    response: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


ProjectMentorMode = Literal["DEFAULT", "EXPLAIN_SIMPLY", "VISUAL_FLOW", "REAL_WORLD_ANALOGY", "INTERVIEW_VIEW", "DEEP_DIVE"]
ProjectMentorQuestionCategory = Literal[
    "PROJECT_OVERVIEW", "ARCHITECTURE", "FRONTEND", "BACKEND", "DATABASE",
    "AUTHENTICATION", "API_FLOW", "FEATURE_FLOW", "AI_ML", "DEPLOYMENT",
    "SECURITY", "SCALABILITY", "FILE_EXPLANATION", "INTERVIEW_EXPLANATION",
    "DEBUGGING_OR_LIMITATION", "UNKNOWN",
]
ProjectMentorConfidence = Literal["HIGH", "MEDIUM", "LOW"]


class ProjectMentorSourceReference(BaseModel):
    relative_path: Optional[str] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    snippet: Optional[str] = None
    reason: str
    confidence: ProjectMentorConfidence = "MEDIUM"


class ProjectMentorEvidence(BaseModel):
    evidence_type: str
    title: str
    detail: str
    source_references: List[ProjectMentorSourceReference] = Field(default_factory=list)
    confidence: ProjectMentorConfidence = "MEDIUM"


class ProjectMentorSuggestedQuestion(BaseModel):
    question: str
    mode: ProjectMentorMode = "DEFAULT"


class ProjectMentorFeedback(BaseModel):
    rating: Literal["HELPFUL", "NOT_HELPFUL"]
    note: Optional[str] = Field(default=None, max_length=1000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectMentorAnswer(BaseModel):
    answer: str
    mode: ProjectMentorMode = "DEFAULT"
    question_category: ProjectMentorQuestionCategory = "UNKNOWN"
    confidence: ProjectMentorConfidence = "LOW"
    evidence: List[ProjectMentorEvidence] = Field(default_factory=list)
    key_takeaways: List[str] = Field(default_factory=list)
    suggested_questions: List[ProjectMentorSuggestedQuestion] = Field(default_factory=list)
    related_lesson_id: Optional[str] = None
    related_lesson_title: Optional[str] = None
    fallback_used: bool = True
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"


class ProjectMentorMessage(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    mode: ProjectMentorMode = "DEFAULT"
    question_category: Optional[ProjectMentorQuestionCategory] = None
    source_references: List[ProjectMentorSourceReference] = Field(default_factory=list)
    evidence: List[ProjectMentorEvidence] = Field(default_factory=list)
    key_takeaways: List[str] = Field(default_factory=list)
    suggested_questions: List[ProjectMentorSuggestedQuestion] = Field(default_factory=list)
    provider: Optional[Literal["gemini", "groq", "deterministic"]] = None
    fallback_used: bool = False
    feedback: Optional[ProjectMentorFeedback] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectMentorConversation(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    learning_path_id: Optional[str] = None
    owner_session_id: str
    owner_uid: Optional[str] = None
    title: str
    messages: List[ProjectMentorMessage] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_message_at: Optional[datetime] = None


class ProjectMentorConversationPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    learning_path_id: Optional[str] = None
    title: str
    messages: List[ProjectMentorMessage] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    last_message_at: Optional[datetime] = None


class ProjectMentorConversationSummary(BaseModel):
    id: Optional[str] = None
    title: str
    last_message_preview: str = ""
    message_count: int = 0
    updated_at: datetime
    last_message_at: Optional[datetime] = None


class ProjectMentorRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str
    mode: ProjectMentorMode = "DEFAULT"


class ProjectMentorResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message: ProjectMentorMessage
    assistant_message: ProjectMentorMessage
    response: ProjectMentorAnswer


class ProjectMentorFeedbackRequest(BaseModel):
    rating: Literal["HELPFUL", "NOT_HELPFUL"]
    note: Optional[str] = Field(default=None, max_length=1000)


ProjectInterviewStatus = Literal["CREATED", "IN_PROGRESS", "COMPLETED", "ABANDONED", "FAILED"]
ProjectInterviewDifficulty = Literal["BEGINNER", "INTERMEDIATE", "ADVANCED"]
ProjectInterviewFocusArea = Literal["FULL_PROJECT", "ARCHITECTURE", "FRONTEND", "BACKEND", "DATABASE", "SECURITY", "AI_ML", "DEPLOYMENT", "INTERVIEW_WEAK_AREAS"]
ProjectInterviewQuestionType = Literal[
    "PROJECT_OVERVIEW", "ARCHITECTURE", "FRONTEND", "BACKEND", "DATABASE",
    "AUTHENTICATION", "API_FLOW", "FEATURE_FLOW", "AI_ML", "SECURITY",
    "DEPLOYMENT", "SCALABILITY", "TRADE_OFF", "DEBUGGING", "LIMITATION",
    "FILE_EXPLANATION", "DESIGN_DECISION", "FOLLOW_UP",
]
ProjectInterviewStyle = Literal["BALANCED", "TECHNICAL_DEEP_DIVE", "INTERVIEW_FRIENDLY", "CHALLENGING"]


class ProjectInterviewConfig(BaseModel):
    difficulty: ProjectInterviewDifficulty = "INTERMEDIATE"
    focus_area: ProjectInterviewFocusArea = "FULL_PROJECT"
    question_count: int = 5
    style: ProjectInterviewStyle = "BALANCED"


class ProjectInterviewSourceReference(ProjectMentorSourceReference):
    pass


class ProjectInterviewQuestion(BaseModel):
    id: str
    question_text: str
    question_type: ProjectInterviewQuestionType
    difficulty: ProjectInterviewDifficulty
    context: Optional[str] = None
    evidence_references: List[ProjectInterviewSourceReference] = Field(default_factory=list)
    expected_concepts: List[str] = Field(default_factory=list)
    warning_signs: List[str] = Field(default_factory=list)
    follow_up_topics: List[str] = Field(default_factory=list)
    follow_up_count: int = 0
    max_follow_ups: int = 2
    is_follow_up: bool = False
    parent_question_id: Optional[str] = None
    primary_index: Optional[int] = None


class ProjectInterviewQuestionPublic(BaseModel):
    id: str
    question_text: str
    question_type: ProjectInterviewQuestionType
    difficulty: ProjectInterviewDifficulty
    context: Optional[str] = None
    evidence_references: List[ProjectInterviewSourceReference] = Field(default_factory=list)
    is_follow_up: bool = False
    parent_question_id: Optional[str] = None
    primary_index: Optional[int] = None


class ProjectInterviewAnswer(BaseModel):
    question_id: str
    answer: str
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProjectInterviewAnswerRequest(BaseModel):
    question_id: str
    answer: str


class ProjectInterviewEvaluation(BaseModel):
    overall_score: float = 0.0
    technical_correctness: float = 0.0
    project_grounding: float = 0.0
    completeness: float = 0.0
    architecture_flow: float = 0.0
    tradeoff_reasoning: float = 0.0
    communication_clarity: float = 0.0
    strengths: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)
    inaccuracies: List[str] = Field(default_factory=list)
    improvement_feedback: str = ""
    related_evidence: List[ProjectInterviewSourceReference] = Field(default_factory=list)
    follow_up_required: bool = False
    follow_up_question: Optional[ProjectInterviewQuestion] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True


class ProjectInterviewEvaluationPublic(BaseModel):
    overall_score: float = 0.0
    technical_correctness: float = 0.0
    project_grounding: float = 0.0
    completeness: float = 0.0
    architecture_flow: float = 0.0
    tradeoff_reasoning: float = 0.0
    communication_clarity: float = 0.0
    strengths: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)
    inaccuracies: List[str] = Field(default_factory=list)
    improvement_feedback: str = ""
    related_evidence: List[ProjectInterviewSourceReference] = Field(default_factory=list)
    follow_up_required: bool = False
    follow_up_question: Optional[ProjectInterviewQuestionPublic] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True


class ProjectInterviewTurn(BaseModel):
    question: ProjectInterviewQuestion
    answer: Optional[ProjectInterviewAnswer] = None
    evaluation: Optional[ProjectInterviewEvaluation] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    answered_at: Optional[datetime] = None


class ProjectInterviewTurnPublic(BaseModel):
    question: ProjectInterviewQuestionPublic
    answer: Optional[ProjectInterviewAnswer] = None
    evaluation: Optional[ProjectInterviewEvaluationPublic] = None
    created_at: datetime
    answered_at: Optional[datetime] = None


class ProjectInterviewScoreBreakdown(BaseModel):
    overall_score: float = 0.0
    technical_correctness: float = 0.0
    project_specific_grounding: float = 0.0
    completeness: float = 0.0
    architecture_flow_understanding: float = 0.0
    tradeoff_reasoning: float = 0.0
    communication_clarity: float = 0.0
    applicable_dimensions: List[str] = Field(default_factory=list)


class ProjectInterviewRecommendation(BaseModel):
    recommendation_type: Literal["lesson", "mentor_question"]
    title: str
    detail: str
    lesson_id: Optional[str] = None
    mentor_question: Optional[str] = None


class ProjectInterviewReport(BaseModel):
    overall_score: float = 0.0
    score_breakdown: ProjectInterviewScoreBreakdown = Field(default_factory=ProjectInterviewScoreBreakdown)
    strongest_areas: List[str] = Field(default_factory=list)
    weak_areas: List[str] = Field(default_factory=list)
    missed_concepts: List[str] = Field(default_factory=list)
    recurring_inaccuracies: List[str] = Field(default_factory=list)
    recommendations: List[ProjectInterviewRecommendation] = Field(default_factory=list)
    recommended_next_difficulty: ProjectInterviewDifficulty = "INTERMEDIATE"
    summary: str = ""
    generated_with_ai: bool = False


class ProjectInterviewSession(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    learning_path_id: Optional[str] = None
    owner_session_id: str
    owner_uid: Optional[str] = None
    status: ProjectInterviewStatus = "CREATED"
    config: ProjectInterviewConfig = Field(default_factory=ProjectInterviewConfig)
    turns: List[ProjectInterviewTurn] = Field(default_factory=list)
    question_plan: List[ProjectInterviewQuestion] = Field(default_factory=list)
    current_question: Optional[ProjectInterviewQuestion] = None
    question_count: int = 5
    answered_count: int = 0
    completed_primary_count: int = 0
    current_difficulty: ProjectInterviewDifficulty = "INTERMEDIATE"
    score_breakdown: Optional[ProjectInterviewScoreBreakdown] = None
    final_report: Optional[ProjectInterviewReport] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None


class ProjectInterviewSessionPublic(BaseModel):
    id: Optional[str] = None
    project_id: str
    analysis_id: str
    learning_path_id: Optional[str] = None
    status: ProjectInterviewStatus
    config: ProjectInterviewConfig
    turns: List[ProjectInterviewTurnPublic] = Field(default_factory=list)
    current_question: Optional[ProjectInterviewQuestionPublic] = None
    question_count: int = 5
    answered_count: int = 0
    completed_primary_count: int = 0
    current_difficulty: ProjectInterviewDifficulty
    score_breakdown: Optional[ProjectInterviewScoreBreakdown] = None
    final_report: Optional[ProjectInterviewReport] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    started_at: datetime
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class ProjectInterviewSessionSummary(BaseModel):
    id: Optional[str] = None
    status: ProjectInterviewStatus
    difficulty: ProjectInterviewDifficulty
    focus_area: ProjectInterviewFocusArea
    question_count: int
    answered_count: int
    completed_primary_count: int
    overall_score: Optional[float] = None
    created_at: datetime
    updated_at: datetime


class ProjectInterviewAnswerResponse(BaseModel):
    session: ProjectInterviewSessionPublic
    evaluation: ProjectInterviewEvaluationPublic
    next_question: Optional[ProjectInterviewQuestionPublic] = None
    final_report: Optional[ProjectInterviewReport] = None


GeneralInterviewStatus = Literal["CREATED", "IN_PROGRESS", "COMPLETED", "ABANDONED", "FAILED"]
GeneralInterviewType = Literal["TECHNICAL", "HR", "BEHAVIOURAL", "RESUME_BASED", "CORE_CS", "ROLE_SPECIFIC", "MIXED"]
GeneralInterviewMode = Literal["TEXT", "VOICE", "VIDEO"]
GeneralInterviewDifficulty = Literal["BEGINNER", "INTERMEDIATE", "ADVANCED"]
GeneralInterviewStyle = Literal["SUPPORTIVE", "BALANCED", "REALISTIC", "CHALLENGING"]
GeneralInterviewRole = Literal[
    "SOFTWARE_ENGINEER", "FRONTEND_DEVELOPER", "BACKEND_DEVELOPER", "FULL_STACK_DEVELOPER",
    "JAVA_DEVELOPER", "PYTHON_DEVELOPER", "DATA_ANALYST", "MACHINE_LEARNING_ENGINEER",
    "DEVOPS_ENGINEER", "MOBILE_DEVELOPER",
]
GeneralInterviewTopic = Literal[
    "INTRODUCTION", "PROGRAMMING", "APIS", "DATABASES", "WEB_DEVELOPMENT", "FRONTEND",
    "BACKEND", "DEBUGGING", "SYSTEM_DESIGN", "OPERATING_SYSTEMS", "DBMS",
    "COMPUTER_NETWORKS", "OOP", "DSA", "TEAMWORK", "CONFLICT", "LEADERSHIP",
    "FAILURE", "DEADLINE_PRESSURE", "LEARNING", "OWNERSHIP", "COMMUNICATION",
    "MOTIVATION", "STRENGTHS", "WEAKNESS", "CAREER_GOALS", "RESUME_PROJECTS",
    "RESUME_EXPERIENCE", "RESUME_SKILLS", "ROLE_FIT", "TRADE_OFFS",
]
GeneralInterviewQuestionCategory = Literal[
    "INTRODUCTION", "TECHNICAL_CONCEPT", "PRACTICAL_IMPLEMENTATION", "DEBUGGING",
    "SYSTEM_DESIGN", "CORE_CS", "HR", "BEHAVIOURAL", "RESUME_EXPERIENCE",
    "RESUME_PROJECT", "ROLE_SPECIFIC", "TRADE_OFF", "CLOSING", "FOLLOW_UP",
]
GeneralInterviewExperienceLevel = Literal["FRESHER", "INTERNSHIP", "ENTRY_LEVEL", "ONE_TO_THREE", "THREE_TO_FIVE", "FIVE_PLUS"]


class GeneralInterviewResumeContext(BaseModel):
    summary: str = ""
    candidate_name: Optional[str] = None
    education: List[str] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    experience: List[str] = Field(default_factory=list)
    projects: List[str] = Field(default_factory=list)
    internships: List[str] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)


class GeneralInterviewConfig(BaseModel):
    interview_mode: GeneralInterviewMode = "TEXT"
    interview_type: GeneralInterviewType = "TECHNICAL"
    role: GeneralInterviewRole = "SOFTWARE_ENGINEER"
    difficulty: GeneralInterviewDifficulty = "INTERMEDIATE"
    style: GeneralInterviewStyle = "BALANCED"
    question_count: int = 5
    experience_level: GeneralInterviewExperienceLevel = "FRESHER"
    topics: List[GeneralInterviewTopic] = Field(default_factory=list)
    job_description: Optional[str] = None
    resume_text: Optional[str] = None
    auto_read_questions: bool = False
    speech_rate: float = Field(default=1.0, ge=0.5, le=1.5)
    speech_pitch: float = Field(default=1.0, ge=0.5, le=2.0)
    speech_volume: float = Field(default=1.0, ge=0.0, le=1.0)
    voice_name: Optional[str] = Field(default=None, max_length=160)
    answer_time_limit_seconds: Optional[int] = Field(default=None, ge=30, le=1800)
    save_recording: bool = False
    transcript_language: str = Field(default="en-US", max_length=20)
    video_quality: Literal["AUTO", "LOW", "MEDIUM", "HIGH"] = "AUTO"


class GeneralInterviewMediaMetadata(BaseModel):
    media_id: str = Field(default_factory=lambda: f"media-{uuid.uuid4().hex}")
    question_id: Optional[str] = None
    media_kind: Literal["AUDIO", "VIDEO"] = "AUDIO"
    mime_type: str = ""
    size_bytes: int = 0
    duration_seconds: Optional[float] = None
    recording_saved: bool = False
    transcription_status: Literal["NOT_REQUESTED", "UNAVAILABLE", "COMPLETED", "FAILED"] = "NOT_REQUESTED"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GeneralInterviewDeliveryObservations(BaseModel):
    answer_duration_seconds: Optional[float] = None
    estimated_words_per_minute: Optional[float] = None
    filler_words: Dict[str, int] = Field(default_factory=dict)
    repeated_phrases: List[str] = Field(default_factory=list)
    long_pause_count: Optional[int] = None
    audio_quality_note: Optional[str] = None
    video_framing_note: Optional[str] = None
    lighting_note: Optional[str] = None
    transcription_limitations: List[str] = Field(default_factory=list)


class GeneralInterviewTranscriptionResponse(BaseModel):
    transcript: str = ""
    transcription_status: Literal["UNAVAILABLE", "COMPLETED", "FAILED"] = "UNAVAILABLE"
    message: str = ""
    media_metadata: GeneralInterviewMediaMetadata


class GeneralInterviewQuestion(BaseModel):
    id: str
    question_text: str
    category: GeneralInterviewQuestionCategory
    topic: Optional[GeneralInterviewTopic] = None
    difficulty: GeneralInterviewDifficulty
    context: Optional[str] = None
    expected_concepts: List[str] = Field(default_factory=list)
    weak_answer_signals: List[str] = Field(default_factory=list)
    follow_up_topics: List[str] = Field(default_factory=list)
    max_follow_ups: int = 2
    follow_up_count: int = 0
    is_follow_up: bool = False
    parent_question_id: Optional[str] = None
    primary_index: Optional[int] = None
    resume_evidence_reference: Optional[str] = None


class GeneralInterviewQuestionPublic(BaseModel):
    id: str
    question_text: str
    category: GeneralInterviewQuestionCategory
    topic: Optional[GeneralInterviewTopic] = None
    difficulty: GeneralInterviewDifficulty
    context: Optional[str] = None
    is_follow_up: bool = False
    parent_question_id: Optional[str] = None
    primary_index: Optional[int] = None


class GeneralInterviewAnswer(BaseModel):
    question_id: str
    answer: str
    transcript: Optional[str] = None
    media_metadata: Optional[GeneralInterviewMediaMetadata] = None
    delivery_observations: Optional[GeneralInterviewDeliveryObservations] = None
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GeneralInterviewAnswerRequest(BaseModel):
    question_id: str
    answer: str
    transcript: Optional[str] = None
    media_metadata: Optional[GeneralInterviewMediaMetadata] = None
    delivery_observations: Optional[GeneralInterviewDeliveryObservations] = None


class GeneralInterviewEvaluation(BaseModel):
    overall_score: float = 0.0
    technical_correctness: Optional[float] = None
    relevance: float = 0.0
    completeness: float = 0.0
    clarity: float = 0.0
    communication: float = 0.0
    practical_understanding: Optional[float] = None
    tradeoff_awareness: Optional[float] = None
    structured_answering: Optional[float] = None
    star_structure: Optional[float] = None
    resume_consistency: Optional[float] = None
    hr_response_quality: Optional[float] = None
    strengths: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)
    inaccuracies: List[str] = Field(default_factory=list)
    communication_feedback: str = ""
    improved_answer_guidance: str = ""
    star_feedback: Optional[str] = None
    follow_up_required: bool = False
    follow_up_question: Optional[GeneralInterviewQuestion] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True


class GeneralInterviewEvaluationPublic(BaseModel):
    overall_score: float = 0.0
    technical_correctness: Optional[float] = None
    relevance: float = 0.0
    completeness: float = 0.0
    clarity: float = 0.0
    communication: float = 0.0
    practical_understanding: Optional[float] = None
    tradeoff_awareness: Optional[float] = None
    structured_answering: Optional[float] = None
    star_structure: Optional[float] = None
    resume_consistency: Optional[float] = None
    hr_response_quality: Optional[float] = None
    strengths: List[str] = Field(default_factory=list)
    missing_points: List[str] = Field(default_factory=list)
    inaccuracies: List[str] = Field(default_factory=list)
    communication_feedback: str = ""
    improved_answer_guidance: str = ""
    star_feedback: Optional[str] = None
    follow_up_required: bool = False
    follow_up_question: Optional[GeneralInterviewQuestionPublic] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True


class GeneralInterviewTurn(BaseModel):
    question: GeneralInterviewQuestion
    answer: Optional[GeneralInterviewAnswer] = None
    evaluation: Optional[GeneralInterviewEvaluation] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    answered_at: Optional[datetime] = None


class GeneralInterviewTurnPublic(BaseModel):
    question: GeneralInterviewQuestionPublic
    answer: Optional[GeneralInterviewAnswer] = None
    evaluation: Optional[GeneralInterviewEvaluationPublic] = None
    created_at: datetime
    answered_at: Optional[datetime] = None


class GeneralInterviewScoreBreakdown(BaseModel):
    overall_score: float = 0.0
    interview_type_score: float = 0.0
    technical_score: Optional[float] = None
    communication_score: float = 0.0
    clarity_score: float = 0.0
    practical_understanding_score: Optional[float] = None
    behavioural_star_score: Optional[float] = None
    hr_response_quality_score: Optional[float] = None
    resume_explanation_score: Optional[float] = None
    applicable_dimensions: List[str] = Field(default_factory=list)


class GeneralInterviewRecommendation(BaseModel):
    topic: str
    reason: str
    priority: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"


class GeneralInterviewReport(BaseModel):
    overall_score: float = 0.0
    score_breakdown: GeneralInterviewScoreBreakdown = Field(default_factory=GeneralInterviewScoreBreakdown)
    strongest_areas: List[str] = Field(default_factory=list)
    weak_areas: List[str] = Field(default_factory=list)
    recurring_mistakes: List[str] = Field(default_factory=list)
    missed_concepts: List[str] = Field(default_factory=list)
    recommended_topics: List[GeneralInterviewRecommendation] = Field(default_factory=list)
    recommended_next_interview_type: GeneralInterviewType = "MIXED"
    recommended_next_difficulty: GeneralInterviewDifficulty = "INTERMEDIATE"
    improved_answer_guidance: List[str] = Field(default_factory=list)
    summary: str = ""
    preparation_feedback_notice: str = "This report is preparation feedback, not a hiring decision."
    generated_with_ai: bool = False
    interview_mode: GeneralInterviewMode = "TEXT"
    delivery_observations: Optional[GeneralInterviewDeliveryObservations] = None


class GeneralInterviewSession(BaseModel):
    id: Optional[str] = None
    owner_session_id: str
    owner_uid: Optional[str] = None
    status: GeneralInterviewStatus = "CREATED"
    config: GeneralInterviewConfig = Field(default_factory=GeneralInterviewConfig)
    interview_mode: GeneralInterviewMode = "TEXT"
    turns: List[GeneralInterviewTurn] = Field(default_factory=list)
    question_plan: List[GeneralInterviewQuestion] = Field(default_factory=list)
    current_question: Optional[GeneralInterviewQuestion] = None
    primary_question_count: int = 5
    answered_primary_questions: int = 0
    answered_count: int = 0
    current_difficulty: GeneralInterviewDifficulty = "INTERMEDIATE"
    score_breakdown: Optional[GeneralInterviewScoreBreakdown] = None
    final_report: Optional[GeneralInterviewReport] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    resume_context: Optional[GeneralInterviewResumeContext] = None
    media_metadata: List[GeneralInterviewMediaMetadata] = Field(default_factory=list)
    recording_saved: bool = False
    transcription_status: Literal["NOT_REQUESTED", "UNAVAILABLE", "COMPLETED", "FAILED"] = "NOT_REQUESTED"
    delivery_observations: Optional[GeneralInterviewDeliveryObservations] = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None


class GeneralInterviewSessionPublic(BaseModel):
    id: Optional[str] = None
    status: GeneralInterviewStatus
    config: GeneralInterviewConfig
    interview_mode: GeneralInterviewMode = "TEXT"
    turns: List[GeneralInterviewTurnPublic] = Field(default_factory=list)
    current_question: Optional[GeneralInterviewQuestionPublic] = None
    primary_question_count: int
    answered_primary_questions: int = 0
    answered_count: int = 0
    current_difficulty: GeneralInterviewDifficulty
    score_breakdown: Optional[GeneralInterviewScoreBreakdown] = None
    final_report: Optional[GeneralInterviewReport] = None
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"
    fallback_used: bool = True
    resume_context: Optional[GeneralInterviewResumeContext] = None
    media_metadata: List[GeneralInterviewMediaMetadata] = Field(default_factory=list)
    recording_saved: bool = False
    transcription_status: Literal["NOT_REQUESTED", "UNAVAILABLE", "COMPLETED", "FAILED"] = "NOT_REQUESTED"
    delivery_observations: Optional[GeneralInterviewDeliveryObservations] = None
    started_at: datetime
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class GeneralInterviewSessionSummary(BaseModel):
    id: Optional[str] = None
    status: GeneralInterviewStatus
    interview_type: GeneralInterviewType
    interview_mode: GeneralInterviewMode = "TEXT"
    role: GeneralInterviewRole
    difficulty: GeneralInterviewDifficulty
    primary_question_count: int
    answered_primary_questions: int
    overall_score: Optional[float] = None
    created_at: datetime
    updated_at: datetime


class GeneralInterviewAnswerResponse(BaseModel):
    session: GeneralInterviewSessionPublic
    evaluation: GeneralInterviewEvaluationPublic
    next_question: Optional[GeneralInterviewQuestionPublic] = None
    final_report: Optional[GeneralInterviewReport] = None


InterviewPerformanceRange = Literal["ALL_TIME", "LAST_7_DAYS", "LAST_30_DAYS", "LAST_90_DAYS"]
InterviewReadinessLevel = Literal["NOT_ENOUGH_DATA", "FOUNDATION", "DEVELOPING", "INTERVIEW_READY", "STRONG"]
InterviewReadinessConfidence = Literal["NONE", "LOW", "MEDIUM", "HIGH"]
InterviewPerformancePriority = Literal["HIGH", "MEDIUM", "LOW"]
InterviewPerformanceActionType = Literal[
    "START_GENERAL_INTERVIEW", "START_PROJECT_INTERVIEW", "REVIEW_LESSON",
    "ASK_MENTOR", "CONTINUE_INTERVIEW", "REVIEW_INTERVIEW", "OPEN_PROJECT",
]


class InterviewPerformanceFilter(BaseModel):
    range: InterviewPerformanceRange = "ALL_TIME"
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None


class InterviewPerformanceOverview(BaseModel):
    total_sessions: int = 0
    completed_sessions: int = 0
    active_sessions: int = 0
    abandoned_sessions: int = 0
    failed_sessions: int = 0
    project_interview_count: int = 0
    general_interview_count: int = 0
    average_score: Optional[float] = None
    latest_score: Optional[float] = None
    best_score: Optional[float] = None
    lowest_score: Optional[float] = None
    score_change: Optional[float] = None


class InterviewPerformanceTrendPoint(BaseModel):
    session_id: str
    date: datetime
    session_type: Literal["PROJECT", "GENERAL"]
    interview_type: str
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    role: Optional[str] = None
    difficulty: str
    score: float


class InterviewPerformanceCategory(BaseModel):
    name: str
    average_score: float
    contributing_sessions: int
    confidence: InterviewReadinessConfidence = "LOW"
    trend: Optional[float] = None


class InterviewPerformanceStrength(BaseModel):
    name: str
    score: float
    supporting_session_count: int
    evidence_summary: str
    confidence: InterviewReadinessConfidence = "LOW"
    reason: str


class InterviewPerformanceWeakArea(BaseModel):
    topic: str
    average_score: Optional[float] = None
    occurrence_count: int = 0
    supporting_sessions: int = 0
    recurring_issue_summary: str
    confidence: InterviewReadinessConfidence = "LOW"
    recommended_action: str
    related_lessons: List[Dict[str, Any]] = Field(default_factory=list)
    suggested_mentor_question: Optional[str] = None
    mentor_project_id: Optional[str] = None
    suggested_interview_type: Optional[str] = None


class InterviewPerformanceRecurringMistake(BaseModel):
    label: str
    occurrence_count: int
    explanation: str
    recommended_practice_action: str


class InterviewPerformanceRecommendation(BaseModel):
    title: str
    reason: str
    priority: InterviewPerformancePriority = "MEDIUM"
    action_type: InterviewPerformanceActionType
    route: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    expected_benefit: str


class InterviewPerformanceRecentSession(BaseModel):
    session_id: str
    session_type: Literal["PROJECT", "GENERAL"]
    interview_type: str
    title: str
    difficulty: str
    status: str
    score: Optional[float] = None
    date: datetime
    route: str
    action_label: str


class InterviewPerformanceComparison(BaseModel):
    project_completed_count: int = 0
    project_average_score: Optional[float] = None
    project_latest_score: Optional[float] = None
    project_strongest_area: Optional[str] = None
    project_weakest_area: Optional[str] = None
    general_completed_count: int = 0
    general_average_score: Optional[float] = None
    general_latest_score: Optional[float] = None
    general_strongest_area: Optional[str] = None
    general_weakest_area: Optional[str] = None


class InterviewPerformanceReadiness(BaseModel):
    score: Optional[float] = None
    level: InterviewReadinessLevel = "NOT_ENOUGH_DATA"
    confidence: InterviewReadinessConfidence = "NONE"
    explanation: str = "Complete an interview to unlock readiness guidance."
    disclaimer: str = "Interview readiness is based only on your practice-session performance and is not a hiring prediction."
    consistency_score: Optional[float] = None


class InterviewPerformanceActivity(BaseModel):
    completed_in_range: int = 0
    active_in_range: int = 0
    abandoned_in_range: int = 0
    first_completed_at: Optional[datetime] = None
    latest_completed_at: Optional[datetime] = None


class InterviewPerformanceProject(BaseModel):
    project_id: str
    project_name: str
    completed_interview_count: int = 0
    average_score: Optional[float] = None
    latest_score: Optional[float] = None
    strongest_area: Optional[str] = None
    weak_area: Optional[str] = None
    learning_progress_percent: Optional[float] = None
    actions: Dict[str, str] = Field(default_factory=dict)


class InterviewPerformanceLearningConnection(BaseModel):
    project_id: str
    project_name: str
    lesson_id: str
    lesson_title: str
    completion_state: str
    score: Optional[float] = None
    reason: str
    route: str


class InterviewPerformanceAiSummary(BaseModel):
    summary: str = ""
    generated_with_ai: bool = False
    provider: Literal["gemini", "groq", "deterministic"] = "deterministic"


class InterviewPerformanceDashboard(BaseModel):
    filters: InterviewPerformanceFilter = Field(default_factory=InterviewPerformanceFilter)
    overview: InterviewPerformanceOverview = Field(default_factory=InterviewPerformanceOverview)
    readiness: InterviewPerformanceReadiness = Field(default_factory=InterviewPerformanceReadiness)
    score_trend: List[InterviewPerformanceTrendPoint] = Field(default_factory=list)
    category_breakdown: List[InterviewPerformanceCategory] = Field(default_factory=list)
    topic_breakdown: List[InterviewPerformanceCategory] = Field(default_factory=list)
    interview_type_breakdown: List[InterviewPerformanceCategory] = Field(default_factory=list)
    difficulty_breakdown: List[InterviewPerformanceCategory] = Field(default_factory=list)
    strengths: List[InterviewPerformanceStrength] = Field(default_factory=list)
    weak_areas: List[InterviewPerformanceWeakArea] = Field(default_factory=list)
    recurring_mistakes: List[InterviewPerformanceRecurringMistake] = Field(default_factory=list)
    recommended_actions: List[InterviewPerformanceRecommendation] = Field(default_factory=list)
    recent_sessions: List[InterviewPerformanceRecentSession] = Field(default_factory=list)
    project_vs_general_comparison: InterviewPerformanceComparison = Field(default_factory=InterviewPerformanceComparison)
    project_performance: List[InterviewPerformanceProject] = Field(default_factory=list)
    learning_connections: List[InterviewPerformanceLearningConnection] = Field(default_factory=list)
    activity: InterviewPerformanceActivity = Field(default_factory=InterviewPerformanceActivity)
    ai_summary: InterviewPerformanceAiSummary = Field(default_factory=InterviewPerformanceAiSummary)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TechnicalEvaluation(BaseModel):
    """
    Evaluation model generated by the Technical Evaluator node.
    Focuses on hard technical capabilities, depth, open source contributions, and coding performance.
    """
    skills: List[str] = Field(..., description="Verified technical skills.")
    projects: List[Dict[str, Any]] = Field(..., description="Key projects verified, along with technical complexity rating.")
    technical_depth: str = Field(..., description="Detailed textual assessment of candidate's engineering depth.")
    github: Dict[str, Any] = Field(..., description="Assessment of repository activity, code quality, and star count.")
    coding_profiles: List[Dict[str, Any]] = Field(..., description="Analysis of coding platform profiles (LeetCode, HackerRank, Codeforces).")
    research: List[str] = Field(..., description="Academic publications, research papers, or patents.")
    open_source: List[str] = Field(..., description="Analysis of contributions to public/open-source projects.")
    technical_strengths: List[str] = Field(..., description="Top 3-5 technical strengths identified.")


class VerificationEvaluation(BaseModel):
    """
    Evaluation model generated by the Verification Evaluator node.
    Acts as an auditor checking timeline consistency, authenticity, and broken links.
    """
    evidence_audited: List[Dict[str, Any]] = Field(..., description="Detailed audit status of each evidence item.")
    portfolio_authenticity: str = Field(..., description="Assessment of personal portfolio quality and authenticity.")
    certificates_verified: List[Dict[str, Any]] = Field(..., description="List of certificates validated against issuing authorities or records.")
    github_authenticity: str = Field(..., description="Audit of GitHub activity to detect bot patterns, purchased accounts, or simple forks.")
    timeline_consistency: str = Field(..., description="Detailed analysis of employment/education timeline consistency, flag overlaps or unexplained gaps.")
    broken_links: List[str] = Field(..., description="List of non-functional URLs from the profile/resume.")
    confidence_score: float = Field(..., description="A float score (0.0 to 1.0) representing the overall audit confidence.")


class SkillMatch(BaseModel):
    """
    Sub-model for strict validation of skill matches.
    """
    skill: str = Field(..., description="The name of the skill.")
    matched: bool = Field(..., description="True if the candidate possesses this skill, False otherwise.")
    evidence: str = Field(default="", description="Evidence or context for this match.")


class JobMatchEvaluation(BaseModel):
    """
    Evaluation model generated by the Job Matching Evaluator node.
    Acts like a hiring manager, mapping candidate strengths against the job description.
    """
    job_id: str = Field(..., description="Reference ID of the job description.")
    required_skills_match: List[SkillMatch] = Field(..., description="Mapping of required skills indicating match status and evidence.")
    preferred_skills_match: List[SkillMatch] = Field(..., description="Mapping of preferred skills indicating match status and evidence.")
    experience_match: str = Field(..., description="Narrative analysis comparing candidate's experience level with the job's minimum requirement.")
    industry_match: str = Field(..., description="Evaluation of domain/industry alignment (e.g. Fintech, Medtech, AI/ML).")
    skill_gap: List[str] = Field(..., description="List of critical required skills missing in the candidate's profile.")


class AgentAction(BaseModel):
    """
    Model for Recruiter Chatbot to decide whether to use a tool or reply to the user.
    """
    tool_name: Optional[str] = Field(default=None, description="The name of the tool to execute (e.g., 'EmailTool'). Leave null if answering conversationally.")
    tool_args: Optional[Dict[str, str]] = Field(default=None, description="Arguments to pass to the tool, such as 'to_email', 'subject', and 'body' for EmailTool.")
    reply: Optional[str] = Field(default=None, description="Conversational reply to the recruiter if no tool is used, or to provide context.")


class Ranking(BaseModel):
    """
    The final score and ranking generated by the Consensus Node.
    Constructed using deterministic Python code logic based on evaluation nodes.
    """
    final_score: float = Field(..., description="A deterministic score (0.0 to 100.0) combining tech, verification, and match scores.")
    rank_tier: str = Field(..., description="Assigned tier: e.g., 'Tier 1 - Strong Fit', 'Tier 2 - Good Fit', 'Tier 3 - Not Recommended'.")
    confidence: float = Field(..., description="Combined evaluation confidence score.")
    reason: str = Field(..., description="Detailed, step-by-step reason for this score calculation, making the decision transparent.")

class SupervisorDecision(BaseModel):
    """
    Model used by the LLM Supervisor to route the graph execution dynamically.
    """
    reasoning: str = Field(..., description="The logic and rationale behind choosing the next action.")
    next_action: str = Field(..., description="The exact name of the next node to trigger (e.g., 'parse', 'intelligence', 'tools', 'evaluate', 'consensus', 'report_generator', 'recruiter_chat', '__end__').")
