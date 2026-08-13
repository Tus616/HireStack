import logging
import uuid
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config import settings
from backend.models import AuthenticatedPrincipal
from backend.services.firebase_auth import FirebaseAuthError, FirebaseAuthUnavailable, firebase_auth_service

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


async def get_candidate_session(
    x_candidate_session: str = Header(default="", alias="X-Candidate-Session"),
) -> str:
    """
    Prototype-only candidate session isolation.
    This is not secure user authentication.
    """
    if not x_candidate_session:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing candidate session header.",
        )
    try:
        return str(uuid.UUID(x_candidate_session))
    except ValueError:
        logger.warning("Rejected invalid candidate session header.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid candidate session header.",
        )


def _auth_error(exc: FirebaseAuthError) -> HTTPException:
    return HTTPException(
        status_code=getattr(exc, "status_code", status.HTTP_401_UNAUTHORIZED),
        detail=getattr(exc, "public_detail", "Invalid authentication credentials."),
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_authenticated_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> AuthenticatedPrincipal:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        principal = firebase_auth_service.verify_id_token(credentials.credentials)
        db_service = request.app.state.db_service
        user = await db_service.sync_app_user(principal)
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")
        principal.role = user.role
        principal.email_verified = user.email_verified
        principal.phone_verified = user.phone_verified
        principal.signup_status = user.signup_status
        principal.display_name = user.display_name or principal.display_name
        principal.photo_url = user.photo_url or principal.photo_url
        principal.onboarding_completed = bool(user.onboarding_completed)
        return principal
    except HTTPException:
        raise
    except FirebaseAuthUnavailable as exc:
        raise _auth_error(exc)
    except FirebaseAuthError as exc:
        raise _auth_error(exc)


async def get_candidate_user(principal: AuthenticatedPrincipal = Depends(get_authenticated_user)) -> AuthenticatedPrincipal:
    if principal.role not in {"candidate"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Candidate access required.")
    if principal.provider in {"password", "email"} and principal.email and not principal.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "EMAIL_VERIFICATION_REQUIRED", "message": "Email verification required."},
        )
    return principal


async def get_hr_user(principal: AuthenticatedPrincipal = Depends(get_authenticated_user)) -> AuthenticatedPrincipal:
    if principal.role not in {"hr", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="HR access required.")
    if principal.provider in {"password", "email"} and principal.email and not principal.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "EMAIL_VERIFICATION_REQUIRED", "message": "Email verification required."},
        )
    if settings.REQUIRE_HR_EMAIL_VERIFICATION and not principal.email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified HR email required.")
    return principal


async def get_candidate_owner_id(principal: AuthenticatedPrincipal = Depends(get_candidate_user)) -> str:
    return principal.uid
