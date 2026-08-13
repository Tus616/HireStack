from typing import List
from pathlib import Path
from urllib.parse import parse_qsl, urlencode
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

# Calculate absolute path to the root directory's .env file
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

# Load dotenv file explicitly from the absolute path
load_dotenv(dotenv_path=ENV_FILE)

class Settings(BaseSettings):
    """
    App Configuration settings using Pydantic Settings.
    All fields auto-map to environment variable names (case-insensitive).
    Example: GEMINI_API_KEY_1 in .env -> self.GEMINI_API_KEY_1
    """
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Application
    APP_NAME: str = "HireStack API"
    API_V1_STR: str = "/api/v1"
    DEBUG: bool = False

    @field_validator("DEBUG", mode="before")
    @classmethod
    def normalize_debug(cls, value):
        if isinstance(value, str) and value.lower() in {"release", "production", "prod"}:
            return False
        return value

    # Security (JWT)
    SECRET_KEY: str = "your-super-secret-key-for-jwt-do-not-share-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # MongoDB
    MONGODB_URI: str = ""
    MONGODB_DB_NAME: str = ""
    MONGODB_DATABASE: str = ""
    MONGODB_SERVER_SELECTION_TIMEOUT_MS: int = 8000
    MONGODB_CONNECT_TIMEOUT_MS: int = 8000
    MONGODB_SOCKET_TIMEOUT_MS: int = 8000
    MONGODB_HEALTH_CHECK_TIMEOUT_MS: int = 2000
    MONGODB_DNS_NAMESERVERS: str = "1.1.1.1,9.9.9.9"
    MONGODB_DIRECT_HOSTS: str = ""
    MONGODB_DIRECT_OPTIONS: str = ""

    @model_validator(mode="after")
    def normalize_mongodb_database_name(self):
        if not self.MONGODB_DB_NAME and self.MONGODB_DATABASE:
            self.MONGODB_DB_NAME = self.MONGODB_DATABASE
        return self

    # Firebase Authentication
    FIREBASE_PROJECT_ID: str = ""
    FIREBASE_SERVICE_ACCOUNT_FILE: str = ""
    FIREBASE_SERVICE_ACCOUNT_JSON: str = ""
    FIREBASE_AUTH_ENABLED: bool = True
    ALLOW_LEGACY_DEMO_AUTH: bool = False
    ALLOW_ANONYMOUS_SESSION_MIGRATION: bool = True
    FIREBASE_HR_EMAILS: str = ""
    REQUIRE_HR_EMAIL_VERIFICATION: bool = False
    EMAIL_OTP_HASH_SECRET: str = ""
    EMAIL_OTP_TTL_SECONDS: int = 300
    EMAIL_OTP_MAX_ATTEMPTS: int = 5
    EMAIL_OTP_RESEND_COOLDOWN_SECONDS: int = 60
    EMAIL_OTP_MAX_RESENDS: int = 5

    # Transactional email. Prefer SMTP env vars in production; Gmail API remains
    # available through the existing EmailTool when configured.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    EMAIL_PROVIDER_HTTP_URL: str = ""
    EMAIL_PROVIDER_API_KEY: str = ""
    EMAIL_PROVIDER_FROM_EMAIL: str = ""

    # Gemini API Keys (rotated on quota exhaustion)
    GEMINI_API_KEY_1: str = ""
    GEMINI_API_KEY_2: str = ""
    GEMINI_API_KEY_3: str = ""

    # Groq API Key (Fallback LLM provider)
    GROQ_API_KEY: str = ""

    # GitHub API Token
    GITHUB_TOKEN: str = ""

    # Tavily Web Search API Key
    TAVILY_API_KEY: str = ""

    # LLM Model Names
    GEMINI_MODEL_NAME: str = "gemini-1.5-pro-latest"
    GROQ_MODEL_NAME: str = "llama-3.1-70b-versatile"

    # Gmail API Configuration
    GMAIL_CREDENTIALS_FILE: str = "credentials.json"
    GMAIL_TOKEN_FILE: str = "token.json"
    GMAIL_CREDENTIALS_JSON: str = ""
    GMAIL_TOKEN_JSON: str = ""
    GMAIL_SENDER_EMAIL: str = ""
    RECRUITER_NOTIFICATION_EMAIL: str = "recruiter@example.com"
    ENABLE_EXTERNAL_TOOL_WRITES: bool = False
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/auth/google/callback"
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ALLOWED_ORIGINS: str = ""
    PENDING_EVALUATION_TTL_MINUTES: int = 30

    # Candidate Project Intake
    PROJECT_STORAGE_DIR: str = "data/candidate_projects"
    MAX_PROJECT_ZIP_SIZE_MB: int = 500
    MAX_PROJECT_UPLOAD_MB: int = 500
    MAX_PROJECT_EXTRACTED_MB: int = 1024
    MAX_PROJECT_EXTRACTED_FILE_MB: int = 25
    MAX_PROJECT_COMPRESSION_RATIO: int = 20
    MAX_PROJECT_FILE_COUNT: int = 10000
    PROJECT_ANALYSIS_MAX_FILES: int = 5000
    PROJECT_ANALYSIS_MAX_FILE_BYTES: int = 524288
    PROJECT_ANALYSIS_MAX_TOTAL_TEXT_BYTES: int = 5242880
    PROJECT_ANALYSIS_MAX_TREE_NODES: int = 3000
    PROJECT_ANALYSIS_MAX_LLM_CHARS: int = 60000
    PROJECT_ANALYSIS_AI_TIMEOUT_SECONDS: int = 20
    PROJECT_ANALYSIS_JOB_TIMEOUT_SECONDS: int = 120
    PROJECT_ANALYSIS_STALE_AFTER_SECONDS: int = 300
    PROJECT_MENTOR_MAX_QUESTION_CHARS: int = 4000
    PROJECT_MENTOR_MAX_CONVERSATION_MESSAGES: int = 200
    PROJECT_MENTOR_MAX_HISTORY_MESSAGES: int = 12
    PROJECT_MENTOR_MAX_EVIDENCE_ITEMS: int = 12
    PROJECT_MENTOR_MAX_SNIPPET_CHARS: int = 1200
    PROJECT_MENTOR_MAX_TOTAL_CONTEXT_CHARS: int = 30000
    PROJECT_INTERVIEW_MIN_QUESTIONS: int = 5
    PROJECT_INTERVIEW_MAX_QUESTIONS: int = 15
    PROJECT_INTERVIEW_MAX_ANSWER_CHARS: int = 8000
    PROJECT_INTERVIEW_MAX_FOLLOW_UPS_PER_QUESTION: int = 2
    PROJECT_INTERVIEW_MAX_CONTEXT_CHARS: int = 35000
    PROJECT_INTERVIEW_MAX_RECENT_TURNS: int = 8
    GENERAL_INTERVIEW_MIN_QUESTIONS: int = 5
    GENERAL_INTERVIEW_MAX_QUESTIONS: int = 15
    GENERAL_INTERVIEW_MAX_ANSWER_CHARS: int = 8000
    GENERAL_INTERVIEW_MAX_CONTEXT_CHARS: int = 30000
    GENERAL_INTERVIEW_MAX_RECENT_TURNS: int = 8
    GENERAL_INTERVIEW_MAX_FOLLOW_UPS_PER_QUESTION: int = 2
    GENERAL_INTERVIEW_MAX_RESUME_CHARS: int = 30000
    GENERAL_INTERVIEW_MAX_JOB_DESCRIPTION_CHARS: int = 12000
    GENERAL_INTERVIEW_MAX_RESUME_UPLOAD_MB: int = 10
    CANDIDATE_SETTINGS_STORAGE_DIR: str = "data/candidate_settings"
    CANDIDATE_PROFILE_PICTURE_MAX_MB: int = 5
    CANDIDATE_RESUME_MAX_MB: int = 10
    RESUME_EVALUATION_PDF_TIMEOUT_SECONDS: int = 10
    RESUME_EVALUATION_GRAPH_TIMEOUT_SECONDS: int = 100
    RESUME_EVALUATION_TOTAL_TIMEOUT_SECONDS: int = 120
    LLM_PROVIDER_TIMEOUT_SECONDS: int = 45
    LLM_MAX_RETRIES_PER_PROVIDER: int = 1
    ENABLE_GMAIL_REPORT: bool = False
    ENABLE_GOOGLE_DOC_REPORT: bool = False
    ENABLE_DRIVE_VERIFICATION: bool = True
    ENABLE_YOUTUBE_VERIFICATION: bool = True
    ENABLE_CERTIFICATE_VERIFICATION: bool = True
    ENABLE_SEARCH_VERIFICATION: bool = True
    ENABLE_CODING_PROFILE_VERIFICATION: bool = True
    TOOL_TIMEOUT_SECONDS: int = 15
    TOOL_MAX_RETRIES: int = 2
    TOOL_CONCURRENCY_LIMIT: int = 4
    LLM_TIMEOUT_SECONDS: int = 30
    LLM_MAX_RETRIES: int = 2

    @property
    def gemini_keys(self) -> List[str]:
        """
        Returns a list of all available non-empty Gemini API keys.
        Used by ProviderManager for key rotation.
        """
        return [k for k in [self.GEMINI_API_KEY_1, self.GEMINI_API_KEY_2, self.GEMINI_API_KEY_3] if k]

    @property
    def firebase_hr_emails(self) -> List[str]:
        return [email.strip().lower() for email in self.FIREBASE_HR_EMAILS.split(",") if email.strip()]

    @property
    def cors_allowed_origins(self) -> List[str]:
        origins = [
            self.FRONTEND_URL.strip(),
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
        origins.extend(origin.strip() for origin in self.CORS_ALLOWED_ORIGINS.split(",") if origin.strip())
        return list(dict.fromkeys(origin for origin in origins if origin))

    @property
    def mongodb_effective_uri(self) -> str:
        if not self.MONGODB_URI.startswith("mongodb+srv://") or not self.MONGODB_DIRECT_HOSTS.strip():
            return self.MONGODB_URI
        scheme, rest = self.MONGODB_URI.split("://", 1)
        userinfo = rest.split("@", 1)[0] if "@" in rest else ""
        prefix = f"mongodb://{userinfo}@" if userinfo else "mongodb://"
        query = {}
        path_and_query = rest.split("@", 1)[-1].split("/", 1)
        original_query = path_and_query[1].split("?", 1)[1] if len(path_and_query) > 1 and "?" in path_and_query[1] else ""
        for key, value in parse_qsl(original_query, keep_blank_values=True):
            query[key] = value
        for key, value in parse_qsl(self.MONGODB_DIRECT_OPTIONS, keep_blank_values=True):
            query[key] = value
        query.setdefault("tls", "true")
        query_string = urlencode(query)
        return f"{prefix}{self.MONGODB_DIRECT_HOSTS.strip()}/{self.MONGODB_DB_NAME}?{query_string}"


# Singleton instance — import this everywhere
settings = Settings()
