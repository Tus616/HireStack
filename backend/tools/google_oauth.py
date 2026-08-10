import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from backend.config import BASE_DIR, settings


GOOGLE_API_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
]

SERVICE_VERSIONS = {
    "gmail": "v1",
    "docs": "v1",
    "drive": "v3",
}


class GoogleOAuthSetupRequired(RuntimeError):
    """Raised when local OAuth credentials/token setup is incomplete."""


def _upgrade_pending_resume_fallback() -> None:
    module = sys.modules.get("backend.services.pending_resume_evaluations")
    if module is None:
        return

    module.PENDING_ROOT = getattr(module, "PENDING_ROOT", BASE_DIR / "data" / "pending_resume_evaluations")
    module.STATE_ROOT = getattr(module, "STATE_ROOT", module.PENDING_ROOT / "oauth_states")

    pending_error = getattr(module, "PendingEvaluationError", RuntimeError)
    pending_not_found = getattr(module, "PendingEvaluationNotFound", pending_error)
    pending_expired = getattr(module, "PendingEvaluationExpired", pending_error)
    pending_forbidden = getattr(module, "PendingEvaluationForbidden", pending_error)
    pending_used = getattr(module, "PendingEvaluationAlreadyUsed", pending_error)

    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def _record_path(pending_id: str) -> Path:
        return Path(module.PENDING_ROOT) / f"{pending_id}.json"

    def _state_path(state: str) -> Path:
        return Path(module.STATE_ROOT) / f"{state}.json"

    def _write_json(path: Path, payload: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=True, default=str), encoding="utf-8")
        os.replace(tmp, path)

    def _read_json(path: Path) -> Dict[str, Any]:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise pending_not_found(str(path)) from exc

    def _expired(record: Dict[str, Any]) -> bool:
        expires_at = record.get("expires_at")
        if not expires_at:
            return False
        try:
            return datetime.fromisoformat(str(expires_at)) < _now()
        except ValueError:
            return False

    def create_pending_evaluation(**kwargs: Any) -> Dict[str, Any]:
        pending_id = secrets.token_urlsafe(18)
        expires = _now() + timedelta(minutes=max(int(settings.PENDING_EVALUATION_TTL_MINUTES), 1))
        record = {
            "pending_evaluation_id": pending_id,
            "status": "waiting",
            "created_at": _now().isoformat(),
            "expires_at": expires.isoformat(),
            **kwargs,
        }
        _write_json(_record_path(pending_id), record)
        return dict(record)

    def load_pending_evaluation(pending_evaluation_id: str, owner_user_id: Optional[str] = None) -> Dict[str, Any]:
        record = _read_json(_record_path(pending_evaluation_id))
        if _expired(record):
            try:
                _record_path(pending_evaluation_id).unlink()
            except OSError:
                pass
            raise pending_expired(pending_evaluation_id)
        if owner_user_id and record.get("owner_user_id") and record.get("owner_user_id") != owner_user_id:
            raise pending_forbidden(pending_evaluation_id)
        return dict(record)

    def mark_pending_in_progress(pending_evaluation_id: str, owner_user_id: Optional[str] = None) -> Dict[str, Any]:
        record = load_pending_evaluation(pending_evaluation_id, owner_user_id)
        if record.get("status") in {"completed", "used"}:
            raise pending_used(pending_evaluation_id)
        record["status"] = "in_progress"
        record["updated_at"] = _now().isoformat()
        _write_json(_record_path(pending_evaluation_id), record)
        return dict(record)

    def complete_pending_evaluation(pending_evaluation_id: str) -> None:
        record = load_pending_evaluation(pending_evaluation_id)
        record["status"] = "completed"
        record["completed_at"] = _now().isoformat()
        _write_json(_record_path(pending_evaluation_id), record)

    def fail_pending_evaluation(pending_evaluation_id: str, reason: str = "") -> None:
        try:
            record = load_pending_evaluation(pending_evaluation_id)
        except Exception:
            return
        record["status"] = "failed"
        record["failure_reason"] = reason
        record["failed_at"] = _now().isoformat()
        _write_json(_record_path(pending_evaluation_id), record)

    def create_oauth_state(pending_evaluation_id: Optional[str] = None) -> str:
        state = secrets.token_urlsafe(24)
        payload = {
            "state": state,
            "pending_evaluation_id": pending_evaluation_id,
            "created_at": _now().isoformat(),
            "expires_at": (_now() + timedelta(minutes=max(int(settings.PENDING_EVALUATION_TTL_MINUTES), 1))).isoformat(),
        }
        _write_json(_state_path(state), payload)
        return state

    def consume_oauth_state(state: str) -> Dict[str, Any]:
        path = _state_path(state)
        payload = _read_json(path)
        try:
            path.unlink()
        except OSError:
            pass
        if _expired(payload):
            raise pending_expired(state)
        return payload

    module.create_pending_evaluation = create_pending_evaluation
    module.load_pending_evaluation = load_pending_evaluation
    module.mark_pending_in_progress = mark_pending_in_progress
    module.complete_pending_evaluation = complete_pending_evaluation
    module.fail_pending_evaluation = fail_pending_evaluation
    module.create_oauth_state = create_oauth_state
    module.consume_oauth_state = consume_oauth_state


_upgrade_pending_resume_fallback()


def _resolve_project_path(value: str, default: str) -> Path:
    configured = (value or default).strip() or default
    path = Path(configured).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


def google_credentials_path() -> Path:
    return _resolve_project_path(settings.GMAIL_CREDENTIALS_FILE, "credentials.json")


def google_token_path() -> Path:
    return _resolve_project_path(settings.GMAIL_TOKEN_FILE, "token.json")


def required_google_scopes() -> List[str]:
    scopes: List[str] = []
    if settings.ENABLE_GMAIL_REPORT or settings.ENABLE_EXTERNAL_TOOL_WRITES:
        scopes.append("https://www.googleapis.com/auth/gmail.send")
    if settings.ENABLE_GOOGLE_DOC_REPORT or settings.ENABLE_EXTERNAL_TOOL_WRITES:
        scopes.append("https://www.googleapis.com/auth/documents")
    if settings.ENABLE_DRIVE_VERIFICATION or settings.ENABLE_GOOGLE_DOC_REPORT or settings.ENABLE_EXTERNAL_TOOL_WRITES:
        scopes.append("https://www.googleapis.com/auth/drive")
    if not scopes:
        scopes.extend(GOOGLE_API_SCOPES)
    return list(dict.fromkeys(scopes))


def _read_json_file(path: Path, label: str, errors: List[str]) -> Optional[Dict[str, Any]]:
    try:
        if not path.exists():
            return None
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        errors.append(f"{label}_invalid_json:{type(exc).__name__}")
        return None


def _credentials_file_is_oauth_client(path: Path, errors: List[str]) -> bool:
    data = _read_json_file(path, "credentials_file", errors)
    if data is None:
        return False
    client = data.get("installed") or data.get("web")
    if not isinstance(client, dict):
        errors.append("credentials_file_not_oauth_client")
        return False
    if not client.get("client_id") or not client.get("client_secret"):
        errors.append("credentials_file_missing_client_fields")
        return False
    return True


def _token_scopes_from_json(token_data: Optional[Dict[str, Any]]) -> List[str]:
    if not token_data:
        return []
    raw = token_data.get("scope") or token_data.get("scopes") or []
    if isinstance(raw, str):
        return [part for part in raw.split() if part]
    if isinstance(raw, list):
        return [str(part) for part in raw if part]
    return []


def _missing_scopes(granted_scopes: Sequence[str], required_scopes: Sequence[str]) -> List[str]:
    granted = set(granted_scopes or [])
    return sorted(scope for scope in required_scopes if scope not in granted)


def _load_credentials(required_scopes: Sequence[str], errors: List[str]) -> Optional[Credentials]:
    token_path = google_token_path()
    if not token_path.exists():
        return None
    try:
        return Credentials.from_authorized_user_file(str(token_path), scopes=list(required_scopes))
    except Exception as exc:
        errors.append(f"token_load_failed:{type(exc).__name__}")
        return None


def _persist_token(credentials: Credentials, errors: List[str]) -> bool:
    token_path = google_token_path()
    try:
        token_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = token_path.with_name(f"{token_path.name}.tmp")
        temp_path.write_text(credentials.to_json(), encoding="utf-8")
        os.replace(temp_path, token_path)
        return True
    except Exception as exc:
        errors.append(f"token_persist_failed:{type(exc).__name__}")
        return False


def _credentials_status(refresh_if_possible: bool = False) -> Tuple[Optional[Credentials], Dict[str, Any]]:
    errors: List[str] = []
    credentials_path = google_credentials_path()
    token_path = google_token_path()
    required_scopes = required_google_scopes()
    credentials_file_exists = credentials_path.exists()
    token_file_exists = token_path.exists()

    if credentials_file_exists:
        _credentials_file_is_oauth_client(credentials_path, errors)
    else:
        errors.append("credentials_file_missing")

    token_data = _read_json_file(token_path, "token_file", errors) if token_file_exists else None
    if not token_file_exists:
        errors.append("token_file_missing")

    granted_scopes = _token_scopes_from_json(token_data)
    refresh_token_exists = bool(token_data and token_data.get("refresh_token"))
    missing_scopes = _missing_scopes(granted_scopes, required_scopes)
    credentials = _load_credentials(required_scopes, errors) if token_file_exists else None

    if credentials and credentials.expired and refresh_if_possible:
        if credentials.refresh_token:
            try:
                credentials.refresh(Request())
                _persist_token(credentials, errors)
                granted_scopes = list(credentials.scopes or granted_scopes)
                missing_scopes = _missing_scopes(granted_scopes, required_scopes)
            except Exception as exc:
                errors.append(f"token_refresh_failed:{type(exc).__name__}")
        else:
            errors.append("token_expired_without_refresh_token")

    token_valid = bool(credentials and credentials.valid and not missing_scopes)
    ready = bool(credentials_file_exists and token_file_exists and token_valid)
    status = {
        "credentials_file_exists": credentials_file_exists,
        "token_file_exists": token_file_exists,
        "token_valid": token_valid,
        "refresh_token_exists": refresh_token_exists,
        "granted_scopes": granted_scopes,
        "required_scopes": list(required_scopes),
        "token_missing_scopes": missing_scopes,
        "gmail_ready": ready and "https://www.googleapis.com/auth/gmail.send" in granted_scopes,
        "docs_ready": ready and "https://www.googleapis.com/auth/documents" in granted_scopes,
        "drive_ready": ready and "https://www.googleapis.com/auth/drive" in granted_scopes,
        "authorization_required": not ready,
        "errors": list(dict.fromkeys(errors)),
    }
    return credentials, status


def google_oauth_status(refresh_if_possible: bool = False) -> Dict[str, Any]:
    _, status = _credentials_status(refresh_if_possible=refresh_if_possible)
    return status


def _normalize_requested_services(services: Optional[Iterable[str]], kwargs: Dict[str, Any]) -> Tuple[str, ...]:
    if services is None:
        services = kwargs.pop("services", None)
    if services is None:
        services = ("gmail", "docs", "drive")
    if isinstance(services, str):
        requested = (services,)
    else:
        requested = tuple(services)
    normalized = tuple(dict.fromkeys(str(item).strip().lower() for item in requested if str(item).strip()))
    unknown = [item for item in normalized if item not in SERVICE_VERSIONS]
    if unknown:
        raise ValueError(f"Unsupported Google service(s): {', '.join(unknown)}")
    return normalized


def build_google_services(
    services: Optional[Iterable[str]] = None,
    *,
    allow_interactive: bool = False,
    refresh_if_possible: bool = True,
    **kwargs: Any,
) -> Dict[str, Any]:
    requested = _normalize_requested_services(services, kwargs)
    if allow_interactive:
        # Interactive authorization is intentionally handled by generate_token.py
        # and backend /auth/google/start, so backend tool calls stay noninteractive.
        pass

    credentials, status = _credentials_status(refresh_if_possible=refresh_if_possible)
    if status["authorization_required"] or credentials is None:
        reason = "; ".join(status.get("errors") or ["Google OAuth authorization is incomplete."])
        raise GoogleOAuthSetupRequired(reason)

    services_by_name: Dict[str, Any] = {}
    for service in requested:
        try:
            services_by_name[service] = build(
                service,
                SERVICE_VERSIONS[service],
                credentials=credentials,
                cache_discovery=False,
            )
        except Exception as exc:
            raise GoogleOAuthSetupRequired(f"{service}_client_build_failed:{type(exc).__name__}") from exc
    return services_by_name
