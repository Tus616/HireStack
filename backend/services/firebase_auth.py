import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import firebase_admin
from firebase_admin import auth, credentials
from firebase_admin import exceptions as firebase_exceptions

from backend.config import settings
from backend.models import AuthenticatedPrincipal

logger = logging.getLogger(__name__)


class FirebaseAuthError(Exception):
    status_code = 401
    public_detail = "Invalid authentication credentials."


class FirebaseAuthUnavailable(FirebaseAuthError):
    status_code = 503
    public_detail = "Authentication service is not available."


class FirebaseAuthService:
    def __init__(self):
        self._initialized = False

    def initialize(self) -> None:
        if self._initialized or firebase_admin._apps:
            self._initialized = True
            return
        if not settings.FIREBASE_AUTH_ENABLED:
            self._initialized = False
            return
        try:
            credential = self._load_credential()
            options = {"projectId": settings.FIREBASE_PROJECT_ID} if settings.FIREBASE_PROJECT_ID else None
            firebase_admin.initialize_app(credential, options)
            self._initialized = True
            logger.info("Firebase Admin initialized.")
        except FirebaseAuthUnavailable:
            raise
        except Exception:
            logger.error("Firebase Admin initialization failed.")
            raise FirebaseAuthUnavailable()

    def _load_credential(self):
        if settings.FIREBASE_SERVICE_ACCOUNT_JSON:
            try:
                data = json.loads(settings.FIREBASE_SERVICE_ACCOUNT_JSON)
                return credentials.Certificate(data)
            except Exception:
                logger.error("Firebase service-account JSON is invalid.")
                raise FirebaseAuthUnavailable()
        if settings.FIREBASE_SERVICE_ACCOUNT_FILE:
            path = Path(settings.FIREBASE_SERVICE_ACCOUNT_FILE)
            if not path.exists():
                logger.error("Firebase service-account file is not available.")
                raise FirebaseAuthUnavailable()
            return credentials.Certificate(str(path))
        logger.error("Firebase authentication is enabled but Admin credentials are missing.")
        raise FirebaseAuthUnavailable()

    def verify_id_token(self, token: str) -> AuthenticatedPrincipal:
        if not token:
            raise FirebaseAuthError()
        self.initialize()
        try:
            claims = auth.verify_id_token(token, check_revoked=True)
        except auth.ExpiredIdTokenError:
            raise FirebaseAuthError()
        except auth.RevokedIdTokenError:
            raise FirebaseAuthError()
        except auth.InvalidIdTokenError:
            raise FirebaseAuthError()
        except firebase_exceptions.FirebaseError:
            logger.error("Firebase token verification failed due to service error.")
            raise FirebaseAuthUnavailable()
        except ValueError:
            raise FirebaseAuthError()
        except Exception:
            logger.error("Firebase token verification failed.")
            raise FirebaseAuthError()
        try:
            return self._principal_from_claims(claims)
        except ValueError:
            raise FirebaseAuthError()

    def email_exists(self, email: str) -> bool:
        self.initialize()
        try:
            auth.get_user_by_email(email)
            return True
        except auth.UserNotFoundError:
            return False
        except firebase_exceptions.FirebaseError:
            logger.error("Firebase email lookup failed due to service error.")
            raise FirebaseAuthUnavailable()

    def create_email_password_user(self, *, email: str, password: str, display_name: Optional[str] = None):
        self.initialize()
        try:
            return auth.create_user(
                email=email,
                password=password,
                display_name=display_name,
                email_verified=True,
                disabled=False,
            )
        except auth.EmailAlreadyExistsError:
            raise FirebaseAuthError()
        except firebase_exceptions.FirebaseError:
            logger.error("Firebase user creation failed due to service error.")
            raise FirebaseAuthUnavailable()
        except ValueError:
            raise FirebaseAuthError()

    def create_custom_token(self, uid: str) -> str:
        self.initialize()
        try:
            token = auth.create_custom_token(uid)
            return token.decode("utf-8") if isinstance(token, bytes) else token
        except firebase_exceptions.FirebaseError:
            logger.error("Firebase custom token creation failed due to service error.")
            raise FirebaseAuthUnavailable()

    def delete_user(self, uid: str) -> None:
        self.initialize()
        try:
            auth.delete_user(uid)
        except auth.UserNotFoundError:
            return
        except firebase_exceptions.FirebaseError:
            logger.error("Firebase rollback delete failed due to service error.")

    @staticmethod
    def _principal_from_claims(claims: Dict[str, Any]) -> AuthenticatedPrincipal:
        uid = claims.get("uid") or claims.get("sub")
        if not uid:
            raise ValueError("Missing Firebase UID.")
        firebase_claims = {
            key: claims.get(key)
            for key in ("role", "firebase", "sign_in_provider", "email_verified")
            if key in claims
        }
        provider: Optional[str] = None
        firebase_info = claims.get("firebase")
        if isinstance(firebase_info, dict):
            provider = firebase_info.get("sign_in_provider")
        provider = provider or claims.get("sign_in_provider")
        return AuthenticatedPrincipal(
            uid=uid,
            email=claims.get("email"),
            email_verified=bool(claims.get("email_verified")),
            display_name=claims.get("name"),
            photo_url=claims.get("picture"),
            role=claims.get("role") if claims.get("role") in {"candidate", "hr", "admin"} else "candidate",
            provider=provider,
            firebase_claims=firebase_claims,
        )


firebase_auth_service = FirebaseAuthService()
