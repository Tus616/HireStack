import logging
import asyncio
import re
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from urllib.parse import urlsplit
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ConfigurationError, DuplicateKeyError, InvalidURI, OperationFailure, PyMongoError, ServerSelectionTimeoutError
from bson import ObjectId
from backend.config import settings
from backend.models import (
    AppUser,
    ArchitectureDiagramSet,
    AuthenticatedPrincipal,
    Candidate,
    CandidateAppearanceSettings,
    CandidatePreferencesSettings,
    CandidateProfileSettings,
    CandidateSettingsPublic,
    CandidateStoredFilePublic,
    CandidateAccountInfoPublic,
    CandidateProject,
    CandidateProjectAnalysis,
    CandidateProjectMetric,
    CodebaseSearchConversation,
    CodebaseSearchFeedback,
    Evidence,
    GeneralMentorConversation,
    GeneralMentorConversationSummary,
    GeneralInterviewSession,
    Job,
    LessonAttempt,
    ProjectLearningPath,
    ProjectLearningProgress,
    ProjectInterviewSession,
    ProjectQuestionAttempt,
    ProjectQuestionSet,
    ResumeProjectVersion,
    ProjectMentorConversation,
    Ranking,
)

logger = logging.getLogger(__name__)


class DatabaseUnavailableError(RuntimeError):
    """Raised when persistence is required but MongoDB is not reachable."""


class DatabaseService:
    """
    Service layer class handling all database interactions with MongoDB.
    Uses 'motor' for asynchronous driver capabilities.
    """
    def __init__(self):
        self.client: Optional[AsyncIOMotorClient] = None
        self.db = None
        self.client_initialized = False
        self.database_configured = bool(settings.MONGODB_URI)
        self.database_reachable = False
        self.database_authenticated = False
        self.database_indexes_ready = False
        self.last_error_category: Optional[str] = None
        self.last_error_type: Optional[str] = None
        self.last_safe_error_message: Optional[str] = None
        self.mongodb_scheme: Optional[str] = self._uri_scheme(settings.MONGODB_URI)
        self.database_name_configured = bool(settings.MONGODB_DB_NAME)

    async def connect(self) -> None:
        """
        Establishes connection to the MongoDB server using configured URI.
        """
        self._reset_state_for_connect()
        logger.info(
            "MongoDB configuration present: uri=%s scheme=%s database_name=%s",
            "yes" if self.database_configured else "no",
            self.mongodb_scheme or "missing",
            "yes" if self.database_name_configured else "no",
        )
        if not self.database_configured or not self.database_name_configured:
            self.last_error_category = "missing_mongodb_configuration"
            self.last_error_type = "MissingMongoConfiguration"
            self.last_safe_error_message = "MongoDB URI and database name must both be configured."
            logger.error("MongoDB startup skipped: %s", self.last_safe_error_message)
            return
        if self.mongodb_scheme not in {"mongodb", "mongodb+srv"}:
            self.last_error_category = "malformed_mongodb_uri"
            self.last_error_type = "InvalidMongoDBScheme"
            self.last_safe_error_message = "MongoDB URI must use mongodb or mongodb+srv scheme."
            logger.error("MongoDB startup skipped: %s", self.last_safe_error_message)
            return
        if self.mongodb_scheme == "mongodb+srv":
            try:
                self._configure_srv_dns_resolver()
            except Exception as e:
                self._record_failure("dns_or_srv_lookup_failure", e)
                logger.error("MongoDB SRV support is unavailable: %s", self.last_safe_error_message)
                return
        logger.info("Connecting to MongoDB using configured URI.")
        try:
            await self._connect_client()
        except OperationFailure as e:
            self._record_failure("authentication_or_authorization_failure", e)
            logger.error("MongoDB authentication or authorization failed during startup: %s", self.last_safe_error_message)
            self.db = None
        except (ConfigurationError, InvalidURI) as e:
            self._record_failure(self._classify_error(e), e)
            logger.error("MongoDB configuration or DNS resolution failed during startup: %s", self.last_safe_error_message)
            self.db = None
        except ServerSelectionTimeoutError as e:
            self._record_failure("server_selection_timeout", e)
            logger.error("MongoDB server selection timed out during startup: %s", self.last_safe_error_message)
            self.db = None
        except Exception as e:
            self._record_failure(self._classify_error(e), e)
            logger.error("MongoDB startup verification failed: %s", self.last_safe_error_message)
            self.db = None

    def _reset_state_for_connect(self) -> None:
        self.database_configured = bool(settings.MONGODB_URI)
        self.database_name_configured = bool(settings.MONGODB_DB_NAME)
        self.mongodb_scheme = self._uri_scheme(settings.MONGODB_URI)
        self.database_reachable = False
        self.database_authenticated = False
        self.database_indexes_ready = False
        self.last_error_category = None
        self.last_error_type = None
        self.last_safe_error_message = None

    def _configure_srv_dns_resolver(self) -> None:
        import dns.resolver

        nameservers = [
            item.strip()
            for item in (settings.MONGODB_DNS_NAMESERVERS or "").split(",")
            if item.strip()
        ]
        if not nameservers:
            return
        resolver = dns.resolver.Resolver(configure=False)
        resolver.nameservers = nameservers
        resolver.timeout = max(settings.MONGODB_CONNECT_TIMEOUT_MS / 1000, 1)
        resolver.lifetime = max(settings.MONGODB_SERVER_SELECTION_TIMEOUT_MS / 1000, 1)
        dns.resolver.default_resolver = resolver
        logger.info("MongoDB SRV DNS resolver configured with %d nameserver(s).", len(nameservers))

    async def _connect_client(self) -> None:
        """Create the shared MongoDB client and verify connectivity before indexes."""
        uri = settings.mongodb_effective_uri
        if uri != settings.MONGODB_URI:
            logger.info("MongoDB using direct seed-list URI fallback to avoid SRV DNS lookup.")
        self.client = AsyncIOMotorClient(
            uri,
            serverSelectionTimeoutMS=settings.MONGODB_SERVER_SELECTION_TIMEOUT_MS,
            connectTimeoutMS=settings.MONGODB_CONNECT_TIMEOUT_MS,
            socketTimeoutMS=settings.MONGODB_SOCKET_TIMEOUT_MS,
        )
        self.client_initialized = True
        self.db = self.client[settings.MONGODB_DB_NAME]
        await self.ping()
        self.database_reachable = True
        self.database_authenticated = True
        logger.info("MongoDB ping succeeded for configured database.")
        await self._ensure_indexes()

    async def ping(self) -> bool:
        """Perform a safe MongoDB ping without exposing connection details."""
        if self.client is None:
            raise DatabaseUnavailableError("Database client is not initialized.")
        await self.client.admin.command("ping")
        return True

    async def verify_connection(self) -> Dict[str, Any]:
        """Refresh and return safe MongoDB health state."""
        self.database_configured = bool(settings.MONGODB_URI)
        self.database_name_configured = bool(settings.MONGODB_DB_NAME)
        self.mongodb_scheme = self._uri_scheme(settings.MONGODB_URI)
        if not self.database_configured or not self.database_name_configured:
            self.client_initialized = False
            self.database_reachable = False
            self.database_authenticated = False
            self.database_indexes_ready = False
            self.last_error_category = "missing_mongodb_configuration"
            self.last_error_type = "MissingMongoConfiguration"
            self.last_safe_error_message = "MongoDB URI and database name must both be configured."
            return self.health_status()
        if self.client is None:
            if self.mongodb_scheme in {"mongodb", "mongodb+srv"}:
                try:
                    await self._connect_client()
                    self.last_error_category = None
                    self.last_error_type = None
                    self.last_safe_error_message = None
                    return self.health_status()
                except OperationFailure as e:
                    self._record_unreachable("authentication_or_authorization_failure", e)
                except (ConfigurationError, InvalidURI) as e:
                    self._record_unreachable(self._classify_error(e), e)
                except ServerSelectionTimeoutError as e:
                    self._record_unreachable("server_selection_timeout", e)
                except Exception as e:
                    self._record_unreachable(self._classify_error(e), e)
            else:
                self.client_initialized = False
                self.database_reachable = False
                self.database_authenticated = False
                self.database_indexes_ready = False
                self.last_error_category = "client_not_initialized"
                self.last_error_type = "DatabaseUnavailableError"
                self.last_safe_error_message = "Database client is not initialized."
            return self.health_status()
        try:
            await asyncio.wait_for(
                self.ping(),
                timeout=max(settings.MONGODB_HEALTH_CHECK_TIMEOUT_MS, 1) / 1000,
            )
            if self.db is None:
                self.db = self.client[settings.MONGODB_DB_NAME]
            self.database_reachable = True
            self.database_authenticated = True
            self.last_error_category = None
            self.last_error_type = None
            self.last_safe_error_message = None
            if not self.database_indexes_ready:
                await self._ensure_indexes()
        except asyncio.TimeoutError as e:
            self._record_unreachable("server_selection_timeout", e)
        except OperationFailure as e:
            self._record_unreachable("authentication_or_authorization_failure", e)
        except (ConfigurationError, InvalidURI) as e:
            self._record_unreachable(self._classify_error(e), e)
        except ServerSelectionTimeoutError as e:
            self._record_unreachable("server_selection_timeout", e)
        except Exception as e:
            self._record_unreachable(self._classify_error(e), e)
        return self.health_status()

    def health_status(self) -> Dict[str, Any]:
        return {
            "database_configured": self.database_configured,
            "database_name_configured": self.database_name_configured,
            "mongodb_scheme": self.mongodb_scheme,
            "database_client_initialized": self.client_initialized,
            "database_reachable": self.database_reachable,
            "database_authenticated": self.database_authenticated,
            "database_indexes_ready": self.database_indexes_ready,
            "database_error_category": self.last_error_category,
            "database_error_type": self.last_error_type,
            "database_error_message": self.last_safe_error_message,
        }

    def is_ready(self) -> bool:
        return bool(self.db is not None and self.database_reachable and self.database_authenticated)

    def require_ready(self) -> None:
        if not self.is_ready():
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")

    @staticmethod
    def _uri_scheme(uri: str) -> Optional[str]:
        return urlsplit(uri).scheme if uri else None

    def _record_unreachable(self, category: str, error: Exception) -> None:
        self.database_reachable = False
        self.database_authenticated = False
        self.database_indexes_ready = False
        self._record_failure(category, error)

    def _record_failure(self, category: str, error: Exception) -> None:
        self.last_error_category = category
        self.last_error_type = error.__class__.__name__
        self.last_safe_error_message = self._sanitize_error(error)

    @staticmethod
    def _sanitize_error(error: Exception) -> str:
        text = str(error)
        uri = settings.MONGODB_URI or ""
        effective_uri = settings.mongodb_effective_uri or ""
        parts = urlsplit(uri)
        effective_parts = urlsplit(effective_uri)
        for value in (
            uri,
            effective_uri,
            parts.netloc,
            effective_parts.netloc,
            parts.hostname,
            effective_parts.hostname,
            parts.username,
            effective_parts.username,
            parts.password,
            effective_parts.password,
        ):
            if value:
                text = text.replace(value, "<redacted>")
        text = re.sub(r"mongodb(?:\+srv)?://[^\s,;]+", "mongodb://<redacted>", text)
        text = re.sub(r"(?i)_mongodb\._tcp\.[a-z0-9.-]+", "_mongodb._tcp.<redacted>", text)
        text = re.sub(r"(?i)\b[a-z0-9.-]+\.mongodb\.net\b", "<redacted>", text)
        text = re.sub(r"(?i)(password|passwd|pwd)=([^&\s,;]+)", r"\1=<redacted>", text)
        return text[:700]

    @staticmethod
    def _classify_error(error: Exception) -> str:
        name = error.__class__.__name__.lower()
        text = str(error).lower()
        if "invaliduri" in name or "invalid uri" in text or "scheme" in text:
            return "malformed_mongodb_uri"
        if "auth" in name or "auth" in text or "bad auth" in text:
            return "authentication_or_authorization_failure"
        if "dns" in text or "srv" in text or "resolution" in text or "resolver" in text:
            return "dns_or_srv_lookup_failure"
        if "timeout" in text or "serverselection" in name:
            return "server_selection_timeout"
        if "configuration" in name or "configuration" in text:
            return "configuration_failure"
        if "network" in text or "unreachable" in text:
            return "network_unreachable"
        return "unknown_mongodb_failure"

    async def _ensure_indexes(self) -> None:
        """Create required indexes if they do not exist."""
        if self.db is not None:
            try:
                await self.db.app_users.create_index("firebase_uid", unique=True)
                await self.db.app_users.create_index("normalized_email")
                await self.db.app_users.create_index([("firebase_uid", 1), ("candidate_settings.resume.storage_key", 1)])
                await self.db.email_otps.create_index([("email", 1), ("purpose", 1), ("created_at", -1)])
                await self.db.email_otps.create_index("expires_at", expireAfterSeconds=3600)
                await self.db.legacy_candidate_session_claims.create_index("legacy_session_id", unique=True)
                # Candidates: Unique index on email
                await self.db.candidates.create_index("email", unique=True)
                # Rankings: Compound unique index on candidate_id and job_id
                await self.db.rankings.create_index(
                    [("candidate_id", 1), ("job_id", 1)], unique=True
                )
                await self.db.jobs.create_index([("owner_hr_uid", 1), ("status", 1), ("updated_at", -1)])
                await self.db.jobs.create_index("public_job_id", unique=True, sparse=True)
                await self.db.hr_settings.create_index("owner_hr_uid", unique=True)
                await self.db.recruitment_applications.create_index([("owner_hr_uid", 1), ("job_id", 1), ("stage", 1), ("updated_at", -1)])
                await self.db.recruitment_applications.create_index([("candidate_owner_uid", 1), ("updated_at", -1)])
                await self.db.recruitment_applications.create_index([("job_id", 1), ("candidate_owner_uid", 1)])
                await self.db.recruitment_applications.create_index([("job_id", 1), ("candidate_id", 1)], unique=True)
                await self.db.recruitment_stage_history.create_index([("application_id", 1), ("changed_at", -1)])
                await self.db.recruitment_activity_log.create_index([("owner_hr_uid", 1), ("job_id", 1), ("created_at", -1)])
                await self.db.recruitment_interviews.create_index([("owner_hr_uid", 1), ("scheduled_start", 1), ("status", 1)])
                await self.db.recruitment_interview_feedback.create_index([("interview_id", 1), ("created_at", -1)])
                await self.db.recruitment_messages.create_index([("owner_hr_uid", 1), ("application_id", 1), ("created_at", -1)])
                await self.db.recruitment_messages.create_index([("candidate_owner_uid", 1), ("created_at", -1)])
                await self.db.recruitment_message_templates.create_index([("owner_hr_uid", 1), ("updated_at", -1)])
                await self.db.recruitment_offers.create_index([("owner_hr_uid", 1), ("status", 1), ("updated_at", -1)])
                await self.db.recruitment_offers.create_index([("candidate_owner_uid", 1), ("status", 1), ("updated_at", -1)])
                await self.db.recruitment_offer_versions.create_index([("offer_id", 1), ("version", -1)])
                await self.db.candidate_notifications.create_index([("owner_uid", 1), ("created_at", -1)])
                await self.db.candidate_notifications.create_index([("owner_uid", 1), ("read_at", 1)])
                await self.db.candidate_notifications.create_index([("owner_uid", 1), ("category", 1), ("created_at", -1)])
                await self.db.candidate_notifications.create_index([("owner_uid", 1), ("event_key", 1)], unique=True)
                await self.db.hr_notifications.create_index([("owner_hr_uid", 1), ("created_at", -1)])
                await self.db.hr_notifications.create_index([("owner_hr_uid", 1), ("read_at", 1)])
                await self.db.hr_notifications.create_index([("owner_hr_uid", 1), ("category", 1), ("created_at", -1)])
                await self.db.hr_notifications.create_index([("owner_hr_uid", 1), ("event_key", 1)], unique=True)
                await self.db.candidate_projects.create_index(
                    [("owner_session_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_projects.create_index(
                    [("owner_uid", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_analyses.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_analyses.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_architecture_diagrams.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("source_analysis_id", 1)]
                )
                await self.db.candidate_project_architecture_diagrams.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("source_analysis_id", 1)]
                )
                await self.db.candidate_project_codebase_search_conversations.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_codebase_search_conversations.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_codebase_search_feedback.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("conversation_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_codebase_search_feedback.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("conversation_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_general_mentor_conversations.create_index(
                    [("owner_uid", 1), ("scope", 1), ("updated_at", -1)]
                )
                await self.db.hr_general_mentor_conversations.create_index(
                    [("owner_uid", 1), ("scope", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_learning_paths.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("analysis_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_learning_paths.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("analysis_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_learning_progress.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("learning_path_id", 1)]
                )
                await self.db.candidate_project_learning_progress.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("learning_path_id", 1)]
                )
                await self.db.candidate_project_lesson_attempts.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("learning_path_id", 1), ("lesson_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_lesson_attempts.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("learning_path_id", 1), ("lesson_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_mentor_conversations.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_mentor_conversations.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_mentor_conversations.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_interview_sessions.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("status", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_interview_sessions.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("status", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_interview_sessions.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_question_sets.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_question_sets.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_question_sets.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("analysis_id", 1), ("config_hash", 1)]
                )
                await self.db.candidate_project_question_attempts.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("question_set_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_question_attempts.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("question_set_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_resume_optimizations.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_resume_optimizations.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("updated_at", -1)]
                )
                await self.db.candidate_project_resume_optimizations.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("analysis_id", 1), ("config_hash", 1)]
                )
                await self.db.candidate_project_confirmed_metrics.create_index(
                    [("owner_session_id", 1), ("project_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_project_confirmed_metrics.create_index(
                    [("owner_uid", 1), ("project_id", 1), ("created_at", -1)]
                )
                await self.db.candidate_general_interview_sessions.create_index(
                    [("owner_session_id", 1), ("status", 1), ("config.interview_type", 1), ("updated_at", -1)]
                )
                await self.db.candidate_general_interview_sessions.create_index(
                    [("owner_uid", 1), ("status", 1), ("config.interview_type", 1), ("updated_at", -1)]
                )
                await self.db.candidate_general_interview_sessions.create_index(
                    [("owner_session_id", 1), ("created_at", -1)]
                )
                self.database_indexes_ready = True
                logger.info("MongoDB indexes verified.")
            except Exception as e:
                self.database_indexes_ready = False
                self.last_error_category = self._classify_error(e)
                logger.error("MongoDB index verification failed.")

    async def disconnect(self) -> None:
        """
        Gracefully closes the database connection.
        """
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed.")
        self.client = None
        self.db = None
        self.client_initialized = False
        self.database_reachable = False
        self.database_authenticated = False
        self.database_indexes_ready = False

    def owner_query(self, owner_id: str) -> Dict[str, Any]:
        try:
            uuid.UUID(owner_id)
            return {"owner_session_id": owner_id}
        except (TypeError, ValueError):
            pass
        return {"$or": [{"owner_uid": owner_id}, {"owner_session_id": owner_id}]}

    def owner_scoped_query(self, owner_id: str, extra: Dict[str, Any]) -> Dict[str, Any]:
        owner = self.owner_query(owner_id)
        if "$or" not in owner:
            return {**owner, **extra}
        return {"$and": [owner, extra]}

    async def get_app_user_by_firebase_uid(self, firebase_uid: str) -> Optional[AppUser]:
        self.require_ready()
        doc = await self.db.app_users.find_one({"firebase_uid": firebase_uid})
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return AppUser(**doc)

    async def app_user_email_exists(self, email: str) -> bool:
        self.require_ready()
        normalized_email = email.lower() if email else ""
        return bool(await self.db.app_users.find_one({"normalized_email": normalized_email}, {"_id": 1}))

    async def create_app_user_after_email_otp(
        self,
        *,
        firebase_uid: str,
        email: str,
        display_name: Optional[str],
        role: str = "candidate",
        hr_profile: Optional[Dict[str, Any]] = None,
    ) -> AppUser:
        self.require_ready()
        now = datetime.now(timezone.utc)
        normalized_email = email.lower() if email else None
        if await self.db.app_users.find_one({"$or": [{"firebase_uid": firebase_uid}, {"normalized_email": normalized_email}]}):
            raise ValueError("Account already exists.")
        safe_role = role if role in {"candidate", "hr", "admin"} else "candidate"
        user = AppUser(
            firebase_uid=firebase_uid,
            email=email,
            normalized_email=normalized_email,
            display_name=display_name or normalized_email,
            role=safe_role,
            email_verified=True,
            signup_status="active",
            auth_provider="password",
            created_at=now,
            updated_at=now,
            last_login_at=now,
            onboarding_completed=bool(safe_role in {"hr", "admin"}),
        )
        data = user.model_dump(exclude={"id"})
        if hr_profile:
            data["hr_profile"] = hr_profile
        try:
            result = await self.db.app_users.insert_one(data)
            user.id = str(result.inserted_id)
            return user
        except DuplicateKeyError as exc:
            logger.info("Post-OTP app user creation hit duplicate key.")
            raise ValueError("Account already exists.") from exc

    async def sync_app_user(self, principal: AuthenticatedPrincipal) -> AppUser:
        self.require_ready()
        now = datetime.now(timezone.utc)
        normalized_email = principal.email.lower() if principal.email else None
        existing = await self.db.app_users.find_one({"firebase_uid": principal.uid})
        if existing:
            existing["id"] = str(existing["_id"])
            role = existing.get("role", "candidate")
            existing_profile = (existing.get("candidate_settings") or {}).get("profile") or {}
            display_name = existing_profile.get("display_name") or existing_profile.get("full_name") or principal.display_name or existing.get("display_name")
            photo_url = principal.photo_url or existing.get("photo_url")
            if role in {"hr", "admin"} and "/hr/settings/profile-picture/view" in str(existing.get("photo_url") or ""):
                hr_settings = await self.db.hr_settings.find_one(
                    {"owner_hr_uid": principal.uid},
                    {"profile_picture.storage_key": 1},
                )
                has_hr_picture = bool(((hr_settings or {}).get("profile_picture") or {}).get("storage_key"))
                photo_url = existing.get("photo_url") if has_hr_picture else (principal.photo_url or "")
            provider_verified = bool(principal.email_verified and principal.provider in {"google.com", "oidc.google"})
            email_verified = bool(existing.get("email_verified") or provider_verified)
            update = {
                "email": principal.email,
                "normalized_email": normalized_email,
                "display_name": display_name,
                "photo_url": photo_url,
                "email_verified": email_verified,
                "signup_status": "active" if email_verified else existing.get("signup_status", "pending_verification"),
                "auth_provider": principal.provider,
                "last_login_at": now,
                "updated_at": now,
            }
            await self.db.app_users.update_one({"firebase_uid": principal.uid}, {"$set": update})
            existing.update(update)
            existing["role"] = role
            return AppUser(**existing)

        role = self.resolve_initial_role(principal)
        provider_verified = bool(principal.email_verified and principal.provider in {"google.com", "oidc.google"})
        user = AppUser(
            firebase_uid=principal.uid,
            email=principal.email,
            normalized_email=normalized_email,
            display_name=principal.display_name,
            photo_url=principal.photo_url,
            role=role,
            email_verified=provider_verified,
            signup_status="active" if provider_verified else "pending_verification",
            auth_provider=principal.provider,
            created_at=now,
            updated_at=now,
            last_login_at=now,
        )
        data = user.model_dump(exclude={"id"})
        try:
            result = await self.db.app_users.insert_one(data)
            user.id = str(result.inserted_id)
            return user
        except DuplicateKeyError:
            logger.info("App user sync hit duplicate key; loading existing app user.")
            existing = await self.db.app_users.find_one({"firebase_uid": principal.uid})
            if not existing and normalized_email:
                existing = await self.db.app_users.find_one({"normalized_email": normalized_email})
            if not existing:
                raise
            existing["id"] = str(existing["_id"])
            return AppUser(**existing)

    def resolve_initial_role(self, principal: AuthenticatedPrincipal) -> str:
        claim_role = principal.firebase_claims.get("role") or principal.role
        if claim_role in {"hr", "admin"}:
            return claim_role
        if principal.email and principal.email_verified and principal.email.lower() in settings.firebase_hr_emails:
            return "hr"
        return "candidate"

    async def register_hr_user(self, principal: AuthenticatedPrincipal, full_name: str, company: str, title: str) -> AppUser:
        self.require_ready()
        now = datetime.now(timezone.utc)
        normalized_email = principal.email.lower() if principal.email else None
        display_name = full_name.strip() or principal.display_name or normalized_email
        existing = await self.db.app_users.find_one({"firebase_uid": principal.uid})
        role = "admin" if existing and existing.get("role") == "admin" else "hr"
        update = {
            "firebase_uid": principal.uid,
            "email": principal.email,
            "normalized_email": normalized_email,
            "display_name": display_name,
            "photo_url": principal.photo_url,
            "role": role,
            "email_verified": bool(principal.email_verified and principal.provider in {"google.com", "oidc.google"}),
            "signup_status": "active" if bool(principal.email_verified and principal.provider in {"google.com", "oidc.google"}) else "pending_verification",
            "auth_provider": principal.provider,
            "last_login_at": now,
            "updated_at": now,
            "is_active": True,
            "onboarding_completed": True,
            "hr_profile": {
                "full_name": full_name.strip(),
                "company": company.strip(),
                "title": title.strip(),
            },
        }
        result = await self.db.app_users.update_one(
            {"firebase_uid": principal.uid},
            {
                "$set": update,
                "$setOnInsert": {
                    "created_at": now,
                    "legacy_candidate_session_ids": [],
                },
            },
            upsert=True,
        )
        doc = await self.db.app_users.find_one({"firebase_uid": principal.uid})
        if not doc:
            raise RuntimeError("HR user registration did not persist.")
        doc["id"] = str(doc["_id"])
        return AppUser(**doc)

    async def migrate_legacy_candidate_session(self, firebase_uid: str, legacy_session_id: str) -> Dict[str, Any]:
        self.require_ready()
        existing_claim = await self.db.legacy_candidate_session_claims.find_one({"legacy_session_id": legacy_session_id})
        collections = [
            "candidate_projects",
            "candidate_project_analyses",
            "candidate_project_learning_paths",
            "candidate_project_learning_progress",
            "candidate_project_lesson_attempts",
            "candidate_project_mentor_conversations",
            "candidate_project_interview_sessions",
            "candidate_general_interview_sessions",
        ]
        if existing_claim and existing_claim.get("firebase_uid") != firebase_uid:
            raise PermissionError("Legacy candidate session has already been migrated.")
        counts: Dict[str, int] = {}
        for collection_name in collections:
            collection = getattr(self.db, collection_name)
            result = await collection.update_many(
                {"owner_session_id": legacy_session_id, "$or": [{"owner_uid": {"$exists": False}}, {"owner_uid": None}]},
                {"$set": {"owner_uid": firebase_uid}},
            )
            counts[collection_name] = result.modified_count
        await self.db.legacy_candidate_session_claims.update_one(
            {"legacy_session_id": legacy_session_id},
            {"$setOnInsert": {"legacy_session_id": legacy_session_id, "firebase_uid": firebase_uid, "created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
        await self.db.app_users.update_one(
            {"firebase_uid": firebase_uid},
            {"$addToSet": {"legacy_candidate_session_ids": legacy_session_id}, "$set": {"updated_at": datetime.now(timezone.utc)}},
        )
        return {"migrated": any(counts.values()), "already_migrated": bool(existing_claim), "counts": counts}

    def _public_candidate_settings(self, doc: Dict[str, Any]) -> CandidateSettingsPublic:
        settings_doc = doc.get("candidate_settings") or {}
        profile = CandidateProfileSettings(**(settings_doc.get("profile") or {}))
        profile_completed = self._profile_completed(profile)
        return CandidateSettingsPublic(
            profile=profile,
            preferences=CandidatePreferencesSettings(**(settings_doc.get("preferences") or {})),
            appearance=CandidateAppearanceSettings(**(settings_doc.get("appearance") or {})),
            profile_picture=CandidateStoredFilePublic(**settings_doc["profile_picture"]) if settings_doc.get("profile_picture") else None,
            resume=CandidateStoredFilePublic(**settings_doc["resume"]) if settings_doc.get("resume") else None,
            account=CandidateAccountInfoPublic(
                email=doc.get("email"),
                role=doc.get("role", "candidate"),
                email_verified=bool(doc.get("email_verified", False)),
                phone_verified=bool(doc.get("phone_verified", False)),
                signup_status=doc.get("signup_status", "pending_verification"),
                auth_provider=doc.get("auth_provider"),
                created_at=doc.get("created_at"),
            ),
            onboarding_completed=bool(doc.get("onboarding_completed", False)),
            profile_completed=profile_completed,
        )

    @staticmethod
    def _profile_completed(profile: CandidateProfileSettings) -> bool:
        return bool(
            (profile.display_name or profile.full_name)
            and profile.professional_headline
            and profile.location
            and (profile.college_university or profile.degree)
            and profile.skills
        )

    async def get_candidate_settings(self, firebase_uid: str) -> CandidateSettingsPublic:
        self.require_ready()
        doc = await self.db.app_users.find_one({"firebase_uid": firebase_uid})
        if not doc:
            raise LookupError("Candidate settings not found.")
        return self._public_candidate_settings(doc)

    async def update_candidate_profile_settings(self, firebase_uid: str, profile: CandidateProfileSettings) -> CandidateSettingsPublic:
        self.require_ready()
        now = datetime.now(timezone.utc)
        profile_completed = self._profile_completed(profile)
        result = await self.db.app_users.update_one(
            {"firebase_uid": firebase_uid, "role": "candidate"},
            {
                "$set": {
                    "candidate_settings.profile": profile.model_dump(),
                    "display_name": profile.display_name or profile.full_name,
                    "onboarding_completed": profile_completed,
                    "updated_at": now,
                }
            },
        )
        if result.matched_count == 0:
            raise LookupError("Candidate settings not found.")
        return await self.get_candidate_settings(firebase_uid)

    async def complete_candidate_onboarding(self, firebase_uid: str) -> CandidateSettingsPublic:
        self.require_ready()
        doc = await self.db.app_users.find_one({"firebase_uid": firebase_uid, "role": "candidate"})
        if not doc:
            raise LookupError("Candidate settings not found.")
        profile = CandidateProfileSettings(**((doc.get("candidate_settings") or {}).get("profile") or {}))
        if not self._profile_completed(profile):
            raise ValueError("Complete required profile fields first.")
        await self.db.app_users.update_one(
            {"firebase_uid": firebase_uid, "role": "candidate"},
            {"$set": {"onboarding_completed": True, "updated_at": datetime.now(timezone.utc)}},
        )
        return await self.get_candidate_settings(firebase_uid)

    async def update_candidate_preferences_settings(self, firebase_uid: str, preferences: CandidatePreferencesSettings) -> CandidateSettingsPublic:
        self.require_ready()
        result = await self.db.app_users.update_one(
            {"firebase_uid": firebase_uid, "role": "candidate"},
            {"$set": {"candidate_settings.preferences": preferences.model_dump(), "updated_at": datetime.now(timezone.utc)}},
        )
        if result.matched_count == 0:
            raise LookupError("Candidate settings not found.")
        return await self.get_candidate_settings(firebase_uid)

    async def update_candidate_appearance_settings(self, firebase_uid: str, appearance: CandidateAppearanceSettings) -> CandidateSettingsPublic:
        self.require_ready()
        result = await self.db.app_users.update_one(
            {"firebase_uid": firebase_uid, "role": "candidate"},
            {"$set": {"candidate_settings.appearance": appearance.model_dump(), "updated_at": datetime.now(timezone.utc)}},
        )
        if result.matched_count == 0:
            raise LookupError("Candidate settings not found.")
        return await self.get_candidate_settings(firebase_uid)

    async def update_candidate_settings_file(self, firebase_uid: str, field: str, metadata: Optional[CandidateStoredFilePublic]) -> CandidateSettingsPublic:
        self.require_ready()
        update: Dict[str, Any]
        if metadata is None:
            update = {"$unset": {f"candidate_settings.{field}": ""}, "$set": {"updated_at": datetime.now(timezone.utc)}}
        else:
            data = metadata.model_dump()
            data["storage_key"] = metadata.storage_key
            update = {"$set": {f"candidate_settings.{field}": data, "updated_at": datetime.now(timezone.utc)}}
        result = await self.db.app_users.update_one({"firebase_uid": firebase_uid, "role": "candidate"}, update)
        if result.matched_count == 0:
            raise LookupError("Candidate settings not found.")
        return await self.get_candidate_settings(firebase_uid)

    async def get_candidate(self, candidate_id: str) -> Optional[Candidate]:
        """
        Fetch a candidate record by its unique ID.
        """
        logger.debug(f"Fetching candidate {candidate_id}")
        if self.db is not None:
            try:
                query = {"_id": ObjectId(candidate_id) if ObjectId.is_valid(candidate_id) else candidate_id}
                doc = await self.db.candidates.find_one(query)
                if doc:
                    doc["id"] = str(doc["_id"])
                    return Candidate(**doc)
            except Exception as e:
                logger.error(f"Error fetching candidate {candidate_id}: {e}")
        return None

    async def save_candidate(self, candidate: Candidate) -> str:
        """
        Insert or update a candidate record in the database.
        """
        logger.debug(f"Saving candidate {candidate.name}")
        self.require_ready()
        if self.db is not None:
            try:
                candidate_data = candidate.model_dump(exclude={"id"})
                if candidate.id:
                    query = {"_id": ObjectId(candidate.id) if ObjectId.is_valid(candidate.id) else candidate.id}
                    await self.db.candidates.replace_one(query, candidate_data, upsert=True)
                    return candidate.id
                else:
                    if candidate_data.get("email"):
                        query = {"email": candidate_data["email"]}
                        result = await self.db.candidates.update_one(query, {"$set": candidate_data}, upsert=True)
                        if result.upserted_id:
                            return str(result.upserted_id)
                        else:
                            existing = await self.db.candidates.find_one(query)
                            if not existing:
                                raise DatabaseUnavailableError("Candidate upsert did not return a persisted record.")
                            return str(existing["_id"])
                    else:
                        result = await self.db.candidates.insert_one(candidate_data)
                        return str(result.inserted_id)
            except Exception as e:
                logger.error("Error saving candidate.")
                raise
        raise DatabaseUnavailableError("Database persistence is currently unavailable.")

    async def get_job(self, job_id: str) -> Optional[Job]:
        """
        Fetch a job description by ID.
        """
        logger.debug(f"Fetching job {job_id}")
        if self.db is not None:
            try:
                query = {"_id": ObjectId(job_id) if ObjectId.is_valid(job_id) else job_id}
                doc = await self.db.jobs.find_one(query)
                if doc:
                    doc["id"] = str(doc["_id"])
                    return Job(**doc)
            except Exception as e:
                logger.error(f"Error fetching job {job_id}: {e}")
        return None

    async def get_job_document(self, job_id: str) -> Optional[Dict[str, Any]]:
        self.require_ready()
        query = {"_id": ObjectId(job_id) if ObjectId.is_valid(job_id) else job_id}
        doc = await self.db.jobs.find_one(query)
        if doc:
            doc["id"] = str(doc["_id"])
        return doc

    async def get_jobs(self, owner_hr_uid: Optional[str] = None) -> List[Job]:
        """
        Fetch all job records.
        """
        logger.debug("Fetching all jobs")
        jobs = []
        if self.db is not None:
            try:
                query = {"owner_hr_uid": owner_hr_uid} if owner_hr_uid else {}
                cursor = self.db.jobs.find(query)
                async for doc in cursor:
                    doc["id"] = str(doc["_id"])
                    jobs.append(Job(**doc))
            except Exception as e:
                logger.error(f"Error fetching jobs: {e}")
        return jobs

    async def save_job(self, job: Job, owner_hr_uid: Optional[str] = None) -> str:
        """
        Insert or update a job record in the database.
        """
        logger.debug(f"Saving job {job.title}")
        self.require_ready()
        if self.db is not None:
            try:
                job_data = job.model_dump(exclude={"id"})
                now = datetime.now(timezone.utc)
                if owner_hr_uid:
                    job_data["owner_hr_uid"] = owner_hr_uid
                job_data["updated_at"] = now
                if not job_data.get("created_at"):
                    job_data["created_at"] = now
                if (job_data.get("status") or "").upper() in {"OPEN", "ACTIVE", "PUBLISHED"} and not job_data.get("published_at"):
                    job_data["published_at"] = now
                if job.id:
                    query = {"_id": ObjectId(job.id) if ObjectId.is_valid(job.id) else job.id}
                    if owner_hr_uid:
                        query["owner_hr_uid"] = owner_hr_uid
                    await self.db.jobs.replace_one(query, job_data, upsert=True)
                    return job.id
                else:
                    result = await self.db.jobs.insert_one(job_data)
                    return str(result.inserted_id)
            except Exception as e:
                logger.error("Error saving job.")
                raise
        raise DatabaseUnavailableError("Database persistence is currently unavailable.")

    async def save_evidence(self, evidence: Evidence) -> str:
        """
        Insert or update an evidence record.
        """
        logger.debug(f"Saving evidence type: {evidence.evidence_type}")
        self.require_ready()
        if self.db is not None:
            try:
                evidence_data = evidence.model_dump(exclude={"id"})
                if evidence.id:
                    query = {"_id": ObjectId(evidence.id) if ObjectId.is_valid(evidence.id) else evidence.id}
                    await self.db.evidence.replace_one(query, evidence_data, upsert=True)
                    return evidence.id
                else:
                    result = await self.db.evidence.insert_one(evidence_data)
                    return str(result.inserted_id)
            except Exception as e:
                logger.error("Error saving evidence.")
                raise
        raise DatabaseUnavailableError("Database persistence is currently unavailable.")

    async def save_ranking(self, candidate_id: str, job_id: str, ranking: Ranking) -> bool:
        """
        Save the final consensus score and ranking for a candidate matching a job.
        """
        logger.debug(f"Saving ranking for candidate {candidate_id} and job {job_id}")
        self.require_ready()
        if self.db is not None:
            try:
                ranking_data = {
                    "candidate_id": candidate_id,
                    "job_id": job_id,
                    "ranking": ranking.model_dump()
                }
                await self.db.rankings.update_one(
                    {"candidate_id": candidate_id, "job_id": job_id},
                    {"$set": ranking_data},
                    upsert=True
                )
                return True
            except Exception as e:
                logger.error("Error saving ranking.")
                raise
        raise DatabaseUnavailableError("Database persistence is currently unavailable.")

    async def get_ranking(self, candidate_id: str, job_id: str) -> Optional[Ranking]:
        """
        Fetch the ranking for a specific candidate and job.
        """
        if self.db is not None:
            try:
                doc = await self.db.rankings.find_one({"candidate_id": candidate_id, "job_id": job_id})
                if doc and "ranking" in doc:
                    return Ranking(**doc["ranking"])
            except Exception as e:
                logger.error(f"Error fetching ranking: {e}")
        return None

    async def get_candidates_for_job(self, job_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all rankings for a given job and join with candidate info.
        """
        logger.debug(f"Fetching candidates for job {job_id}")
        results = []
        if self.db is not None:
            try:
                cursor = self.db.rankings.find({"job_id": job_id})
                async for ranking_doc in cursor:
                    candidate_id = ranking_doc.get("candidate_id")
                    if candidate_id:
                        candidate_doc = await self.db.candidates.find_one({"_id": ObjectId(candidate_id) if ObjectId.is_valid(candidate_id) else candidate_id})
                        if candidate_doc:
                            candidate_doc["id"] = str(candidate_doc["_id"])
                            results.append({
                                "candidate": Candidate(**candidate_doc).model_dump(mode='json'),
                                "ranking": ranking_doc.get("ranking", {})
                            })
            except Exception as e:
                logger.error(f"Error fetching candidates for job {job_id}: {e}")
        # Sort by final_score descending
        results.sort(key=lambda x: x.get("ranking", {}).get("final_score", 0), reverse=True)
        return results

    async def save_candidate_project(self, project: CandidateProject) -> str:
        """
        Insert or update a candidate project record.
        """
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            project_data = project.model_dump(exclude={"id"})
            if project.id:
                query = {
                    "_id": ObjectId(project.id) if ObjectId.is_valid(project.id) else project.id,
                    **({"owner_uid": project.owner_uid} if project.owner_uid else {"owner_session_id": project.owner_session_id}),
                }
                await self.db.candidate_projects.replace_one(query, project_data, upsert=True)
                return project.id
            result = await self.db.candidate_projects.insert_one(project_data)
            return str(result.inserted_id)
        except Exception as e:
            logger.error("Error saving candidate project: %s", e)
            raise

    async def get_candidate_projects(self, owner_session_id: str) -> List[CandidateProject]:
        """
        Fetch all projects for a candidate session, newest first.
        """
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        projects: List[CandidateProject] = []
        try:
            cursor = self.db.candidate_projects.find(self.owner_query(owner_session_id)).sort("created_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                projects.append(CandidateProject(**doc))
            return projects
        except Exception as e:
            logger.error("Error fetching candidate projects: %s", e)
            raise

    async def get_candidate_project(self, owner_session_id: str, project_id: str) -> Optional[CandidateProject]:
        """
        Fetch one project while enforcing prototype owner-session isolation.
        """
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {"_id": ObjectId(project_id) if ObjectId.is_valid(project_id) else project_id})
            doc = await self.db.candidate_projects.find_one(query)
            if doc:
                doc["id"] = str(doc["_id"])
                return CandidateProject(**doc)
            return None
        except Exception as e:
            logger.error("Error fetching candidate project: %s", e)
            raise

    async def update_candidate_project(self, owner_session_id: str, project: CandidateProject) -> bool:
        """
        Update a project while enforcing prototype owner-session isolation.
        """
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        if not project.id:
            return False
        try:
            query = {
                "_id": ObjectId(project.id) if ObjectId.is_valid(project.id) else project.id,
                **self.owner_query(owner_session_id),
            }
            result = await self.db.candidate_projects.replace_one(
                query,
                project.model_dump(exclude={"id"}),
                upsert=False,
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error("Error updating candidate project: %s", e)
            raise

    async def delete_candidate_project(self, owner_session_id: str, project_id: str) -> Optional[CandidateProject]:
        """
        Delete one project while enforcing prototype owner-session isolation.
        Returns the deleted project metadata when found.
        """
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {"_id": ObjectId(project_id) if ObjectId.is_valid(project_id) else project_id})
            doc = await self.db.candidate_projects.find_one(query)
            if not doc:
                return None
            result = await self.db.candidate_projects.delete_one(query)
            if result.deleted_count != 1:
                return None
            await self.db.candidate_project_analyses.delete_many({
                **self.owner_query(owner_session_id),
                "project_id": project_id,
            })
            await self.delete_project_architecture_diagrams_for_project(owner_session_id, project_id)
            await self.delete_codebase_search_conversations_for_project(owner_session_id, project_id)
            await self.delete_project_learning_for_project(owner_session_id, project_id)
            await self.delete_mentor_conversations_for_project(owner_session_id, project_id)
            await self.delete_project_interviews_for_project(owner_session_id, project_id)
            await self.delete_question_sets_for_project(owner_session_id, project_id)
            await self.delete_resume_optimizations_for_project(owner_session_id, project_id)
            doc["id"] = str(doc["_id"])
            return CandidateProject(**doc)
        except Exception as e:
            logger.error("Error deleting candidate project: %s", e)
            raise

    async def create_project_analysis(self, analysis: CandidateProjectAnalysis) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_analyses.insert_one(
                analysis.model_dump(exclude={"id"})
            )
            return str(result.inserted_id)
        except Exception as e:
            logger.error("Error creating candidate project analysis: %s", e)
            raise

    async def get_project_analysis(
        self,
        owner_session_id: str,
        project_id: str,
        analysis_id: str,
    ) -> Optional[CandidateProjectAnalysis]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(analysis_id) if ObjectId.is_valid(analysis_id) else analysis_id,
                "project_id": project_id,
            })
            doc = await self.db.candidate_project_analyses.find_one(query)
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return CandidateProjectAnalysis(**doc)
        except Exception as e:
            logger.error("Error fetching candidate project analysis: %s", e)
            raise

    async def get_latest_project_analysis(
        self,
        owner_session_id: str,
        project_id: str,
    ) -> Optional[CandidateProjectAnalysis]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            doc = await self.db.candidate_project_analyses.find_one(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
                sort=[("created_at", -1)],
            )
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return CandidateProjectAnalysis(**doc)
        except Exception as e:
            logger.error("Error fetching latest candidate project analysis: %s", e)
            raise

    async def update_project_analysis(self, analysis: CandidateProjectAnalysis) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        if not analysis.id:
            return False
        try:
            result = await self.db.candidate_project_analyses.replace_one(
                {
                    "_id": ObjectId(analysis.id) if ObjectId.is_valid(analysis.id) else analysis.id,
                    **({"owner_uid": analysis.owner_uid} if analysis.owner_uid else {"owner_session_id": analysis.owner_session_id}),
                    "project_id": analysis.project_id,
                },
                analysis.model_dump(exclude={"id"}),
                upsert=False,
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error("Error updating candidate project analysis: %s", e)
            raise

    async def delete_project_analyses_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_analyses.delete_many(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id})
            )
            return result.deleted_count
        except Exception as e:
            logger.error("Error deleting candidate project analyses: %s", e)
            raise

    async def get_architecture_diagram_set(
        self,
        owner_session_id: str,
        project_id: str,
        source_analysis_id: str,
    ) -> Optional[ArchitectureDiagramSet]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_project_architecture_diagrams.find_one(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id, "source_analysis_id": source_analysis_id}),
            sort=[("generated_at", -1)],
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return ArchitectureDiagramSet(**doc)

    async def get_latest_architecture_diagram_set(
        self,
        owner_session_id: str,
        project_id: str,
    ) -> Optional[ArchitectureDiagramSet]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_project_architecture_diagrams.find_one(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
            sort=[("generated_at", -1)],
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return ArchitectureDiagramSet(**doc)

    async def upsert_architecture_diagram_set(self, diagram_set: ArchitectureDiagramSet) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        query = self.owner_scoped_query(
            diagram_set.owner_uid or diagram_set.owner_session_id,
            {"project_id": diagram_set.project_id, "source_analysis_id": diagram_set.source_analysis_id},
        )
        data = diagram_set.model_dump(exclude={"id"})
        result = await self.db.candidate_project_architecture_diagrams.replace_one(query, data, upsert=True)
        if result.upserted_id:
            return str(result.upserted_id)
        existing = await self.db.candidate_project_architecture_diagrams.find_one(query)
        if not existing:
            raise RuntimeError("Architecture diagram upsert did not return a record.")
        return str(existing["_id"])

    async def delete_project_architecture_diagrams_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        collection = getattr(self.db, "candidate_project_architecture_diagrams", None)
        if collection is None:
            return 0
        result = await collection.delete_many(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id})
        )
        return result.deleted_count

    async def save_codebase_search_conversation(self, conversation: CodebaseSearchConversation) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        data = conversation.model_dump(exclude={"id"})
        if conversation.id:
            query = self.owner_scoped_query(
                conversation.owner_uid or conversation.owner_session_id,
                {"_id": ObjectId(conversation.id) if ObjectId.is_valid(conversation.id) else conversation.id, "project_id": conversation.project_id},
            )
            await self.db.candidate_project_codebase_search_conversations.replace_one(query, data, upsert=False)
            return conversation.id
        result = await self.db.candidate_project_codebase_search_conversations.insert_one(data)
        return str(result.inserted_id)

    async def list_codebase_search_conversations(self, owner_session_id: str, project_id: str) -> List[CodebaseSearchConversation]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        conversations: List[CodebaseSearchConversation] = []
        cursor = self.db.candidate_project_codebase_search_conversations.find(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
            sort=[("updated_at", -1)],
            limit=25,
        )
        async for doc in cursor:
            doc["id"] = str(doc["_id"])
            conversations.append(CodebaseSearchConversation(**doc))
        return conversations

    async def get_codebase_search_conversation(self, owner_session_id: str, project_id: str, conversation_id: str) -> Optional[CodebaseSearchConversation]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_project_codebase_search_conversations.find_one(
            self.owner_scoped_query(owner_session_id, {"_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id, "project_id": project_id})
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return CodebaseSearchConversation(**doc)

    async def delete_codebase_search_conversation(self, owner_session_id: str, project_id: str, conversation_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        result = await self.db.candidate_project_codebase_search_conversations.delete_one(
            self.owner_scoped_query(owner_session_id, {"_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id, "project_id": project_id})
        )
        if result.deleted_count == 1:
            await self.db.candidate_project_codebase_search_feedback.delete_many(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id, "conversation_id": conversation_id})
            )
        return result.deleted_count == 1

    async def delete_codebase_search_conversations_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        collection = getattr(self.db, "candidate_project_codebase_search_conversations", None)
        if collection is None:
            return 0
        result = await collection.delete_many(self.owner_scoped_query(owner_session_id, {"project_id": project_id}))
        await self.db.candidate_project_codebase_search_feedback.delete_many(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id})
        )
        return result.deleted_count

    async def save_codebase_search_feedback(
        self,
        owner_session_id: str,
        project_id: str,
        feedback: CodebaseSearchFeedback,
    ) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        now = datetime.now(timezone.utc)
        doc = {
            "owner_session_id": owner_session_id,
            "owner_uid": owner_session_id,
            "project_id": project_id,
            "conversation_id": feedback.conversation_id,
            "message_id": feedback.message_id,
            "rating": feedback.rating,
            "created_at": now,
        }
        result = await self.db.candidate_project_codebase_search_feedback.insert_one(doc)
        return str(result.inserted_id)

    async def save_general_mentor_conversation(self, conversation: GeneralMentorConversation) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        data = conversation.model_dump(exclude={"id"})
        data["scope"] = "CANDIDATE_GENERAL_MENTOR"
        if conversation.id:
            await self.db.candidate_general_mentor_conversations.replace_one(
                {"_id": ObjectId(conversation.id) if ObjectId.is_valid(conversation.id) else conversation.id, "owner_uid": conversation.owner_uid, "scope": "CANDIDATE_GENERAL_MENTOR"},
                data,
                upsert=False,
            )
            return conversation.id
        result = await self.db.candidate_general_mentor_conversations.insert_one(data)
        return str(result.inserted_id)

    async def list_general_mentor_conversations(self, owner_uid: str) -> List[GeneralMentorConversationSummary]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        summaries: List[GeneralMentorConversationSummary] = []
        cursor = self.db.candidate_general_mentor_conversations.find(
            {"owner_uid": owner_uid, "scope": "CANDIDATE_GENERAL_MENTOR"},
            sort=[("updated_at", -1)],
            limit=50,
        )
        async for doc in cursor:
            messages = doc.get("messages") or []
            last = next((message for message in reversed(messages) if message.get("role") == "assistant"), messages[-1] if messages else {})
            summaries.append(GeneralMentorConversationSummary(
                id=str(doc["_id"]),
                title=doc.get("title") or "New Chat",
                last_message_preview=(last.get("content") or "")[:160],
                message_count=len(messages),
                updated_at=doc.get("updated_at") or doc.get("created_at") or datetime.now(timezone.utc),
            ))
        return summaries

    async def get_general_mentor_conversation(self, owner_uid: str, conversation_id: str) -> Optional[GeneralMentorConversation]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_general_mentor_conversations.find_one(
            {"_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id, "owner_uid": owner_uid, "scope": "CANDIDATE_GENERAL_MENTOR"}
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return GeneralMentorConversation(**doc)

    async def delete_general_mentor_conversation(self, owner_uid: str, conversation_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        result = await self.db.candidate_general_mentor_conversations.delete_one(
            {"_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id, "owner_uid": owner_uid, "scope": "CANDIDATE_GENERAL_MENTOR"}
        )
        return result.deleted_count == 1

    async def save_hr_general_mentor_conversation(self, conversation: GeneralMentorConversation) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        data = conversation.model_dump(exclude={"id"})
        data["scope"] = "HR_RECRUITMENT_MENTOR"
        if conversation.id:
            await self.db.hr_general_mentor_conversations.replace_one(
                {"_id": ObjectId(conversation.id) if ObjectId.is_valid(conversation.id) else conversation.id, "owner_uid": conversation.owner_uid, "scope": "HR_RECRUITMENT_MENTOR"},
                data,
                upsert=False,
            )
            return conversation.id
        result = await self.db.hr_general_mentor_conversations.insert_one(data)
        return str(result.inserted_id)

    async def list_hr_general_mentor_conversations(self, owner_uid: str) -> List[GeneralMentorConversationSummary]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        summaries: List[GeneralMentorConversationSummary] = []
        cursor = self.db.hr_general_mentor_conversations.find(
            {"owner_uid": owner_uid, "scope": "HR_RECRUITMENT_MENTOR"},
            sort=[("updated_at", -1)],
            limit=50,
        )
        async for doc in cursor:
            messages = doc.get("messages") or []
            last = next((message for message in reversed(messages) if message.get("role") == "assistant"), messages[-1] if messages else {})
            summaries.append(GeneralMentorConversationSummary(
                id=str(doc["_id"]),
                title=doc.get("title") or "New Chat",
                last_message_preview=(last.get("content") or "")[:160],
                message_count=len(messages),
                updated_at=doc.get("updated_at") or doc.get("created_at") or datetime.now(timezone.utc),
            ))
        return summaries

    async def get_hr_general_mentor_conversation(self, owner_uid: str, conversation_id: str) -> Optional[GeneralMentorConversation]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.hr_general_mentor_conversations.find_one(
            {"_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id, "owner_uid": owner_uid, "scope": "HR_RECRUITMENT_MENTOR"}
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return GeneralMentorConversation(**doc)

    async def delete_hr_general_mentor_conversation(self, owner_uid: str, conversation_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        result = await self.db.hr_general_mentor_conversations.delete_one(
            {"_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id, "owner_uid": owner_uid, "scope": "HR_RECRUITMENT_MENTOR"}
        )
        return result.deleted_count == 1

    async def save_question_set(self, question_set: ProjectQuestionSet) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        data = question_set.model_dump(exclude={"id"})
        if question_set.id:
            query = self.owner_scoped_query(
                question_set.owner_uid or question_set.owner_session_id,
                {"_id": ObjectId(question_set.id) if ObjectId.is_valid(question_set.id) else question_set.id, "project_id": question_set.project_id},
            )
            await self.db.candidate_project_question_sets.replace_one(query, data, upsert=False)
            return question_set.id
        result = await self.db.candidate_project_question_sets.insert_one(data)
        return str(result.inserted_id)

    async def find_question_set_by_config(self, owner_session_id: str, project_id: str, analysis_id: str, config_hash: str) -> Optional[ProjectQuestionSet]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_project_question_sets.find_one(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id, "analysis_id": analysis_id, "config_hash": config_hash}),
            sort=[("updated_at", -1)],
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return ProjectQuestionSet(**doc)

    async def list_question_sets(self, owner_session_id: str, project_id: str) -> List[ProjectQuestionSet]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        sets: List[ProjectQuestionSet] = []
        cursor = self.db.candidate_project_question_sets.find(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
            sort=[("updated_at", -1)],
            limit=25,
        )
        async for doc in cursor:
            doc["id"] = str(doc["_id"])
            sets.append(ProjectQuestionSet(**doc))
        return sets

    async def get_question_set(self, owner_session_id: str, project_id: str, question_set_id: str) -> Optional[ProjectQuestionSet]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_project_question_sets.find_one(
            self.owner_scoped_query(owner_session_id, {"_id": ObjectId(question_set_id) if ObjectId.is_valid(question_set_id) else question_set_id, "project_id": project_id})
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return ProjectQuestionSet(**doc)

    async def delete_question_set(self, owner_session_id: str, project_id: str, question_set_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        query = self.owner_scoped_query(owner_session_id, {"_id": ObjectId(question_set_id) if ObjectId.is_valid(question_set_id) else question_set_id, "project_id": project_id})
        result = await self.db.candidate_project_question_sets.delete_one(query)
        if result.deleted_count == 1:
            await self.db.candidate_project_question_attempts.delete_many(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id, "question_set_id": question_set_id})
            )
            return True
        return False

    async def save_question_attempt(self, attempt: ProjectQuestionAttempt) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        result = await self.db.candidate_project_question_attempts.insert_one(
            attempt.model_dump(exclude={"id"})
        )
        return str(result.inserted_id)

    async def prune_question_sets(self, owner_session_id: str, project_id: str, keep: int = 10) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        cursor = self.db.candidate_project_question_sets.find(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
            sort=[("updated_at", -1)],
            skip=keep,
        )
        ids = []
        async for doc in cursor:
            ids.append(doc["_id"])
        if not ids:
            return 0
        result = await self.db.candidate_project_question_sets.delete_many({"_id": {"$in": ids}})
        await self.db.candidate_project_question_attempts.delete_many(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id, "question_set_id": {"$in": [str(item) for item in ids]}})
        )
        return result.deleted_count

    async def delete_question_sets_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        sets_collection = getattr(self.db, "candidate_project_question_sets", None)
        attempts_collection = getattr(self.db, "candidate_project_question_attempts", None)
        if sets_collection is None:
            return 0
        result = await sets_collection.delete_many(self.owner_scoped_query(owner_session_id, {"project_id": project_id}))
        if attempts_collection is not None:
            await attempts_collection.delete_many(self.owner_scoped_query(owner_session_id, {"project_id": project_id}))
        return result.deleted_count

    async def save_resume_optimization(self, version: ResumeProjectVersion) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        data = version.model_dump(exclude={"id"})
        if version.id:
            query = self.owner_scoped_query(
                version.owner_uid or version.owner_session_id,
                {"_id": ObjectId(version.id) if ObjectId.is_valid(version.id) else version.id, "project_id": version.project_id},
            )
            await self.db.candidate_project_resume_optimizations.replace_one(query, data, upsert=False)
            return version.id
        result = await self.db.candidate_project_resume_optimizations.insert_one(data)
        return str(result.inserted_id)

    async def find_resume_optimization_by_config(self, owner_session_id: str, project_id: str, analysis_id: str, config_hash: str) -> Optional[ResumeProjectVersion]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_project_resume_optimizations.find_one(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id, "analysis_id": analysis_id, "config_hash": config_hash}),
            sort=[("updated_at", -1)],
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return ResumeProjectVersion(**doc)

    async def list_resume_optimizations(self, owner_session_id: str, project_id: str) -> List[ResumeProjectVersion]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        versions: List[ResumeProjectVersion] = []
        cursor = self.db.candidate_project_resume_optimizations.find(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
            sort=[("updated_at", -1)],
            limit=25,
        )
        async for doc in cursor:
            doc["id"] = str(doc["_id"])
            versions.append(ResumeProjectVersion(**doc))
        return versions

    async def get_resume_optimization(self, owner_session_id: str, project_id: str, version_id: str) -> Optional[ResumeProjectVersion]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        doc = await self.db.candidate_project_resume_optimizations.find_one(
            self.owner_scoped_query(owner_session_id, {"_id": ObjectId(version_id) if ObjectId.is_valid(version_id) else version_id, "project_id": project_id})
        )
        if not doc:
            return None
        doc["id"] = str(doc["_id"])
        return ResumeProjectVersion(**doc)

    async def delete_resume_optimization(self, owner_session_id: str, project_id: str, version_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        result = await self.db.candidate_project_resume_optimizations.delete_one(
            self.owner_scoped_query(owner_session_id, {"_id": ObjectId(version_id) if ObjectId.is_valid(version_id) else version_id, "project_id": project_id})
        )
        return result.deleted_count == 1

    async def prune_resume_optimizations(self, owner_session_id: str, project_id: str, keep: int = 10) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        cursor = self.db.candidate_project_resume_optimizations.find(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
            sort=[("updated_at", -1)],
            skip=keep,
        )
        ids = []
        async for doc in cursor:
            ids.append(doc["_id"])
        if not ids:
            return 0
        result = await self.db.candidate_project_resume_optimizations.delete_many({"_id": {"$in": ids}})
        return result.deleted_count

    async def add_project_metric(self, owner_session_id: str, project_id: str, metric: CandidateProjectMetric) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        data = metric.model_dump()
        data.update({"project_id": project_id, **self.owner_query(owner_session_id)})
        result = await self.db.candidate_project_confirmed_metrics.insert_one(data)
        return metric.id or str(result.inserted_id)

    async def list_project_metrics(self, owner_session_id: str, project_id: str) -> List[CandidateProjectMetric]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        metrics: List[CandidateProjectMetric] = []
        cursor = self.db.candidate_project_confirmed_metrics.find(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
            sort=[("created_at", -1)],
            limit=50,
        )
        async for doc in cursor:
            metrics.append(CandidateProjectMetric(**doc))
        return metrics

    async def delete_project_metric(self, owner_session_id: str, project_id: str, metric_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        result = await self.db.candidate_project_confirmed_metrics.delete_one(
            self.owner_scoped_query(owner_session_id, {"project_id": project_id, "id": metric_id})
        )
        return result.deleted_count == 1

    async def delete_resume_optimizations_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        versions_collection = getattr(self.db, "candidate_project_resume_optimizations", None)
        metrics_collection = getattr(self.db, "candidate_project_confirmed_metrics", None)
        deleted = 0
        if versions_collection is not None:
            result = await versions_collection.delete_many(self.owner_scoped_query(owner_session_id, {"project_id": project_id}))
            deleted = result.deleted_count
        if metrics_collection is not None:
            await metrics_collection.delete_many(self.owner_scoped_query(owner_session_id, {"project_id": project_id}))
        return deleted

    async def create_learning_path(self, path: ProjectLearningPath) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_learning_paths.insert_one(
                path.model_dump(exclude={"id"})
            )
            return str(result.inserted_id)
        except Exception as e:
            logger.error("Error creating project learning path: %s", e)
            raise

    async def get_learning_path(
        self,
        owner_session_id: str,
        project_id: str,
        learning_path_id: str,
    ) -> Optional[ProjectLearningPath]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(learning_path_id) if ObjectId.is_valid(learning_path_id) else learning_path_id,
                "project_id": project_id,
            })
            doc = await self.db.candidate_project_learning_paths.find_one(query)
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return ProjectLearningPath(**doc)
        except Exception as e:
            logger.error("Error fetching project learning path: %s", e)
            raise

    async def get_latest_learning_path(
        self,
        owner_session_id: str,
        project_id: str,
    ) -> Optional[ProjectLearningPath]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            doc = await self.db.candidate_project_learning_paths.find_one(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id}),
                sort=[("created_at", -1)],
            )
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return ProjectLearningPath(**doc)
        except Exception as e:
            logger.error("Error fetching latest project learning path: %s", e)
            raise

    async def update_learning_path(self, path: ProjectLearningPath) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        if not path.id:
            return False
        try:
            result = await self.db.candidate_project_learning_paths.replace_one(
                {
                    "_id": ObjectId(path.id) if ObjectId.is_valid(path.id) else path.id,
                    **({"owner_uid": path.owner_uid} if path.owner_uid else {"owner_session_id": path.owner_session_id}),
                    "project_id": path.project_id,
                },
                path.model_dump(exclude={"id"}),
                upsert=False,
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error("Error updating project learning path: %s", e)
            raise

    async def create_or_update_learning_progress(self, progress: ProjectLearningProgress) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            progress_data = progress.model_dump(exclude={"id"})
            query = {
                **({"owner_uid": progress.owner_uid} if progress.owner_uid else {"owner_session_id": progress.owner_session_id}),
                "project_id": progress.project_id,
                "learning_path_id": progress.learning_path_id,
            }
            if progress.id:
                query["_id"] = ObjectId(progress.id) if ObjectId.is_valid(progress.id) else progress.id
                await self.db.candidate_project_learning_progress.replace_one(query, progress_data, upsert=False)
                return progress.id
            result = await self.db.candidate_project_learning_progress.update_one(
                query,
                {"$set": progress_data},
                upsert=True,
            )
            if result.upserted_id:
                return str(result.upserted_id)
            existing = await self.db.candidate_project_learning_progress.find_one(query)
            if not existing:
                raise RuntimeError("Learning progress upsert failed")
            return str(existing["_id"])
        except Exception as e:
            logger.error("Error saving project learning progress: %s", e)
            raise

    async def get_learning_progress(
        self,
        owner_session_id: str,
        project_id: str,
        learning_path_id: Optional[str] = None,
    ) -> Optional[ProjectLearningProgress]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            extra = {"project_id": project_id}
            if learning_path_id:
                extra["learning_path_id"] = learning_path_id
            query = self.owner_scoped_query(owner_session_id, extra)
            doc = await self.db.candidate_project_learning_progress.find_one(query, sort=[("last_activity_at", -1)])
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return ProjectLearningProgress(**doc)
        except Exception as e:
            logger.error("Error fetching project learning progress: %s", e)
            raise

    async def create_lesson_attempt(self, attempt: LessonAttempt) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_lesson_attempts.insert_one(
                attempt.model_dump(exclude={"id"})
            )
            return str(result.inserted_id)
        except Exception as e:
            logger.error("Error creating project lesson attempt: %s", e)
            raise

    async def delete_project_learning_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            owner_project_query = self.owner_scoped_query(owner_session_id, {"project_id": project_id})
            path_result = await self.db.candidate_project_learning_paths.delete_many(owner_project_query)
            progress_result = await self.db.candidate_project_learning_progress.delete_many(owner_project_query)
            attempt_result = await self.db.candidate_project_lesson_attempts.delete_many(owner_project_query)
            return path_result.deleted_count + progress_result.deleted_count + attempt_result.deleted_count
        except Exception as e:
            logger.error("Error deleting project learning records: %s", e)
            raise

    async def create_mentor_conversation(self, conversation: ProjectMentorConversation) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_mentor_conversations.insert_one(
                conversation.model_dump(exclude={"id"})
            )
            return str(result.inserted_id)
        except Exception as e:
            logger.error("Error creating project mentor conversation: %s", e)
            raise

    async def get_mentor_conversations(self, owner_session_id: str, project_id: str) -> List[ProjectMentorConversation]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        conversations: List[ProjectMentorConversation] = []
        try:
            cursor = self.db.candidate_project_mentor_conversations.find(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id})
            ).sort("updated_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                conversations.append(ProjectMentorConversation(**doc))
            return conversations
        except Exception as e:
            logger.error("Error fetching project mentor conversations: %s", e)
            raise

    async def get_mentor_conversation(
        self,
        owner_session_id: str,
        project_id: str,
        conversation_id: str,
    ) -> Optional[ProjectMentorConversation]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id,
                "project_id": project_id,
            })
            doc = await self.db.candidate_project_mentor_conversations.find_one(query)
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return ProjectMentorConversation(**doc)
        except Exception as e:
            logger.error("Error fetching project mentor conversation: %s", e)
            raise

    async def update_mentor_conversation(self, conversation: ProjectMentorConversation) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        if not conversation.id:
            return False
        try:
            result = await self.db.candidate_project_mentor_conversations.replace_one(
                {
                    "_id": ObjectId(conversation.id) if ObjectId.is_valid(conversation.id) else conversation.id,
                    **({"owner_uid": conversation.owner_uid} if conversation.owner_uid else {"owner_session_id": conversation.owner_session_id}),
                    "project_id": conversation.project_id,
                },
                conversation.model_dump(exclude={"id"}),
                upsert=False,
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error("Error updating project mentor conversation: %s", e)
            raise

    async def append_mentor_messages(self, conversation: ProjectMentorConversation) -> bool:
        return await self.update_mentor_conversation(conversation)

    async def delete_mentor_conversation(self, owner_session_id: str, project_id: str, conversation_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(conversation_id) if ObjectId.is_valid(conversation_id) else conversation_id,
                "project_id": project_id,
            })
            result = await self.db.candidate_project_mentor_conversations.delete_one(query)
            return result.deleted_count == 1
        except Exception as e:
            logger.error("Error deleting project mentor conversation: %s", e)
            raise

    async def delete_mentor_conversations_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_mentor_conversations.delete_many(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id})
            )
            return result.deleted_count
        except Exception as e:
            logger.error("Error deleting project mentor conversations: %s", e)
            raise

    async def create_project_interview_session(self, session: ProjectInterviewSession) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_interview_sessions.insert_one(
                session.model_dump(exclude={"id"})
            )
            return str(result.inserted_id)
        except Exception as e:
            logger.error("Error creating project interview session: %s", e)
            raise

    async def get_project_interview_sessions(self, owner_session_id: str, project_id: str) -> List[ProjectInterviewSession]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        sessions: List[ProjectInterviewSession] = []
        try:
            cursor = self.db.candidate_project_interview_sessions.find(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id})
            ).sort("updated_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                sessions.append(ProjectInterviewSession(**doc))
            return sessions
        except Exception as e:
            logger.error("Error fetching project interview sessions: %s", e)
            raise

    async def get_project_interview_session(self, owner_session_id: str, project_id: str, session_id: str) -> Optional[ProjectInterviewSession]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(session_id) if ObjectId.is_valid(session_id) else session_id,
                "project_id": project_id,
            })
            doc = await self.db.candidate_project_interview_sessions.find_one(query)
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return ProjectInterviewSession(**doc)
        except Exception as e:
            logger.error("Error fetching project interview session: %s", e)
            raise

    async def update_project_interview_session(self, session: ProjectInterviewSession) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        if not session.id:
            return False
        try:
            result = await self.db.candidate_project_interview_sessions.replace_one(
                {
                    "_id": ObjectId(session.id) if ObjectId.is_valid(session.id) else session.id,
                    **({"owner_uid": session.owner_uid} if session.owner_uid else {"owner_session_id": session.owner_session_id}),
                    "project_id": session.project_id,
                },
                session.model_dump(exclude={"id"}),
                upsert=False,
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error("Error updating project interview session: %s", e)
            raise

    async def append_project_interview_turn(self, session: ProjectInterviewSession) -> bool:
        return await self.update_project_interview_session(session)

    async def complete_project_interview_session(self, session: ProjectInterviewSession) -> bool:
        return await self.update_project_interview_session(session)

    async def delete_project_interview_session(self, owner_session_id: str, project_id: str, session_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(session_id) if ObjectId.is_valid(session_id) else session_id,
                "project_id": project_id,
            })
            result = await self.db.candidate_project_interview_sessions.delete_one(query)
            return result.deleted_count == 1
        except Exception as e:
            logger.error("Error deleting project interview session: %s", e)
            raise

    async def delete_project_interviews_for_project(self, owner_session_id: str, project_id: str) -> int:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_project_interview_sessions.delete_many(
                self.owner_scoped_query(owner_session_id, {"project_id": project_id})
            )
            return result.deleted_count
        except Exception as e:
            logger.error("Error deleting project interview sessions: %s", e)
            raise

    async def create_general_interview_session(self, session: GeneralInterviewSession) -> str:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            result = await self.db.candidate_general_interview_sessions.insert_one(
                session.model_dump(exclude={"id"})
            )
            return str(result.inserted_id)
        except Exception as e:
            logger.error("Error creating general interview session: %s", e)
            raise

    async def get_general_interview_sessions(self, owner_session_id: str) -> List[GeneralInterviewSession]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        sessions: List[GeneralInterviewSession] = []
        try:
            cursor = self.db.candidate_general_interview_sessions.find(
                self.owner_query(owner_session_id)
            ).sort("updated_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                sessions.append(GeneralInterviewSession(**doc))
            return sessions
        except Exception as e:
            logger.error("Error fetching general interview sessions: %s", e)
            raise

    async def get_general_interview_session(self, owner_session_id: str, session_id: str) -> Optional[GeneralInterviewSession]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(session_id) if ObjectId.is_valid(session_id) else session_id,
            })
            doc = await self.db.candidate_general_interview_sessions.find_one(query)
            if not doc:
                return None
            doc["id"] = str(doc["_id"])
            return GeneralInterviewSession(**doc)
        except Exception as e:
            logger.error("Error fetching general interview session: %s", e)
            raise

    async def update_general_interview_session(self, session: GeneralInterviewSession) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        if not session.id:
            return False
        try:
            result = await self.db.candidate_general_interview_sessions.replace_one(
                {
                    "_id": ObjectId(session.id) if ObjectId.is_valid(session.id) else session.id,
                    **({"owner_uid": session.owner_uid} if session.owner_uid else {"owner_session_id": session.owner_session_id}),
                },
                session.model_dump(exclude={"id"}),
                upsert=False,
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error("Error updating general interview session: %s", e)
            raise

    async def append_general_interview_turn(self, session: GeneralInterviewSession) -> bool:
        return await self.update_general_interview_session(session)

    async def complete_general_interview_session(self, session: GeneralInterviewSession) -> bool:
        return await self.update_general_interview_session(session)

    async def abandon_general_interview_session(self, session: GeneralInterviewSession) -> bool:
        return await self.update_general_interview_session(session)

    async def delete_general_interview_session(self, owner_session_id: str, session_id: str) -> bool:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        try:
            query = self.owner_scoped_query(owner_session_id, {
                "_id": ObjectId(session_id) if ObjectId.is_valid(session_id) else session_id,
            })
            result = await self.db.candidate_general_interview_sessions.delete_one(query)
            return result.deleted_count == 1
        except Exception as e:
            logger.error("Error deleting general interview session: %s", e)
            raise

    async def get_candidate_project_interviews_for_performance(self, owner_session_id: str) -> List[ProjectInterviewSession]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        sessions: List[ProjectInterviewSession] = []
        try:
            cursor = self.db.candidate_project_interview_sessions.find(
                self.owner_query(owner_session_id)
            ).sort("updated_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                sessions.append(ProjectInterviewSession(**doc))
            return sessions
        except Exception as e:
            logger.error("Error fetching project interviews for performance: %s", e)
            raise

    async def get_candidate_general_interviews_for_performance(self, owner_session_id: str) -> List[GeneralInterviewSession]:
        return await self.get_general_interview_sessions(owner_session_id)

    async def get_candidate_learning_progress_for_performance(self, owner_session_id: str) -> List[ProjectLearningProgress]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        progress_items: List[ProjectLearningProgress] = []
        try:
            cursor = self.db.candidate_project_learning_progress.find(
                self.owner_query(owner_session_id)
            ).sort("last_activity_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                progress_items.append(ProjectLearningProgress(**doc))
            return progress_items
        except Exception as e:
            logger.error("Error fetching learning progress for performance: %s", e)
            raise

    async def get_candidate_learning_paths_for_performance(self, owner_session_id: str) -> List[ProjectLearningPath]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        paths: List[ProjectLearningPath] = []
        try:
            cursor = self.db.candidate_project_learning_paths.find(
                self.owner_query(owner_session_id)
            ).sort("created_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                paths.append(ProjectLearningPath(**doc))
            return paths
        except Exception as e:
            logger.error("Error fetching learning paths for performance: %s", e)
            raise

    async def get_candidate_project_analyses_for_performance(self, owner_session_id: str) -> List[CandidateProjectAnalysis]:
        if self.db is None:
            raise DatabaseUnavailableError("Database persistence is currently unavailable.")
        analyses: List[CandidateProjectAnalysis] = []
        try:
            cursor = self.db.candidate_project_analyses.find(
                self.owner_query(owner_session_id)
            ).sort("created_at", -1)
            async for doc in cursor:
                doc["id"] = str(doc["_id"])
                analyses.append(CandidateProjectAnalysis(**doc))
            return analyses
        except Exception as e:
            logger.error("Error fetching project analyses for performance: %s", e)
            raise
