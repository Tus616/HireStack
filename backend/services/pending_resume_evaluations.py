import json
import os
import shutil
import secrets
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from backend.config import BASE_DIR, settings


PENDING_ROOT = BASE_DIR / "data" / "pending_resume_evaluations"
STATE_ROOT = PENDING_ROOT / "oauth_states"


class PendingEvaluationError(RuntimeError):
    pass


class PendingEvaluationNotFound(PendingEvaluationError):
    pass


class PendingEvaluationExpired(PendingEvaluationError):
    pass


class PendingEvaluationForbidden(PendingEvaluationError):
    pass


class PendingEvaluationAlreadyUsed(PendingEvaluationError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ttl_delta() -> timedelta:
    return timedelta(minutes=max(int(settings.PENDING_EVALUATION_TTL_MINUTES), 1))


def _pending_path(pending_evaluation_id: str) -> Path:
    return Path(PENDING_ROOT) / f"{_safe_id(pending_evaluation_id)}.json"


def _state_path(state: str) -> Path:
    return Path(STATE_ROOT) / f"{_safe_id(state)}.json"


def _safe_id(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise PendingEvaluationNotFound("Missing pending evaluation identifier.")
    if not all(ch.isalnum() or ch in {"-", "_"} for ch in value):
        raise PendingEvaluationNotFound("Invalid pending evaluation identifier.")
    return value


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp")
    temp_path.write_text(json.dumps(payload, ensure_ascii=True, indent=2, default=str), encoding="utf-8")
    os.replace(temp_path, path)


def _read_json(path: Path, not_found: type[PendingEvaluationError]) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise not_found(str(path)) from exc
    except json.JSONDecodeError as exc:
        raise not_found(str(path)) from exc
    if not isinstance(data, dict):
        raise not_found(str(path))
    return data


def _is_expired(record: Dict[str, Any]) -> bool:
    expires_at = record.get("expires_at")
    if not expires_at:
        return False
    try:
        return datetime.fromisoformat(str(expires_at)) <= _now()
    except ValueError:
        return False


def _copy_resume_file(pending_id: str, source_file_path: Optional[str]) -> str:
    if not source_file_path:
        return ""
    source = Path(source_file_path)
    if not source.exists() or not source.is_file():
        return str(source_file_path)
    suffix = source.suffix if source.suffix.lower() == ".pdf" else ".pdf"
    target = Path(PENDING_ROOT) / "resumes" / f"{pending_id}{suffix}"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        if source.resolve() != target.resolve():
            shutil.copy2(source, target)
        return str(target)
    except OSError:
        return str(source_file_path)


def _delete_quietly(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def create_pending_evaluation(
    *,
    owner_user_id: str,
    job_id: Optional[str] = None,
    custom_job_description: Optional[str] = None,
    candidate_id: Optional[str] = None,
    upload_filename: str = "resume.pdf",
    content_type: str = "application/pdf",
    source_file_path: str = "",
    frontend_return_path: str = "/candidate/playground",
    **extra: Any,
) -> Dict[str, Any]:
    pending_id = secrets.token_urlsafe(24)
    resume_file_path = _copy_resume_file(pending_id, source_file_path)
    created_at = _now()
    record: Dict[str, Any] = {
        "pending_evaluation_id": pending_id,
        "owner_user_id": owner_user_id,
        "job_id": job_id,
        "custom_job_description": custom_job_description,
        "candidate_id": candidate_id,
        "upload_filename": upload_filename,
        "content_type": content_type,
        "source_file_path": source_file_path,
        "resume_file_path": resume_file_path or source_file_path,
        "frontend_return_path": frontend_return_path,
        "status": "waiting_for_google_oauth",
        "created_at": created_at.isoformat(),
        "updated_at": created_at.isoformat(),
        "expires_at": (created_at + _ttl_delta()).isoformat(),
    }
    record.update(extra)
    _write_json(_pending_path(pending_id), record)
    return dict(record)


def load_pending_evaluation(pending_evaluation_id: str, owner_user_id: Optional[str] = None) -> Dict[str, Any]:
    pending_id = _safe_id(pending_evaluation_id)
    path = _pending_path(pending_id)
    record = _read_json(path, PendingEvaluationNotFound)
    if _is_expired(record):
        _delete_quietly(path)
        raise PendingEvaluationExpired(pending_id)
    if owner_user_id and record.get("owner_user_id") and record.get("owner_user_id") != owner_user_id:
        raise PendingEvaluationForbidden(pending_id)
    return dict(record)


def get_pending_evaluation(pending_evaluation_id: str, owner_user_id: Optional[str] = None) -> Dict[str, Any]:
    return load_pending_evaluation(pending_evaluation_id, owner_user_id=owner_user_id)


def mark_pending_in_progress(pending_evaluation_id: str, owner_user_id: Optional[str] = None) -> Dict[str, Any]:
    pending_id = _safe_id(pending_evaluation_id)
    record = load_pending_evaluation(pending_id, owner_user_id=owner_user_id)
    if record.get("status") in {"completed", "used"}:
        raise PendingEvaluationAlreadyUsed(pending_id)
    record["status"] = "in_progress"
    record["updated_at"] = _now().isoformat()
    _write_json(_pending_path(pending_id), record)
    return dict(record)


def complete_pending_evaluation(pending_evaluation_id: str) -> Dict[str, Any]:
    pending_id = _safe_id(pending_evaluation_id)
    record = load_pending_evaluation(pending_id)
    record["status"] = "completed"
    record["completed_at"] = _now().isoformat()
    record["updated_at"] = record["completed_at"]
    _write_json(_pending_path(pending_id), record)
    return dict(record)


def fail_pending_evaluation(pending_evaluation_id: str, reason: str = "") -> Dict[str, Any]:
    pending_id = _safe_id(pending_evaluation_id)
    record = load_pending_evaluation(pending_id)
    record["status"] = "failed"
    record["failure_reason"] = reason
    record["failed_at"] = _now().isoformat()
    record["updated_at"] = record["failed_at"]
    _write_json(_pending_path(pending_id), record)
    return dict(record)


def create_oauth_state(pending_evaluation_id: Optional[str] = None) -> str:
    if pending_evaluation_id:
        load_pending_evaluation(pending_evaluation_id)
    state = secrets.token_urlsafe(32)
    created_at = _now()
    payload = {
        "state": state,
        "pending_evaluation_id": pending_evaluation_id,
        "created_at": created_at.isoformat(),
        "expires_at": (created_at + _ttl_delta()).isoformat(),
    }
    _write_json(_state_path(state), payload)
    return state


def consume_oauth_state(state: str) -> Dict[str, Any]:
    safe_state = _safe_id(state)
    path = _state_path(safe_state)
    payload = _read_json(path, PendingEvaluationNotFound)
    _delete_quietly(path)
    if _is_expired(payload):
        raise PendingEvaluationExpired(safe_state)
    pending_id = payload.get("pending_evaluation_id")
    if pending_id:
        load_pending_evaluation(str(pending_id))
    return dict(payload)


class _PendingModule(types.ModuleType):
    _protected_names = {
        "PendingEvaluationError",
        "PendingEvaluationNotFound",
        "PendingEvaluationExpired",
        "PendingEvaluationForbidden",
        "PendingEvaluationAlreadyUsed",
        "create_pending_evaluation",
        "get_pending_evaluation",
        "load_pending_evaluation",
        "mark_pending_in_progress",
        "complete_pending_evaluation",
        "fail_pending_evaluation",
        "create_oauth_state",
        "consume_oauth_state",
    }

    def __setattr__(self, name: str, value: Any) -> None:
        if name in self._protected_names and name in self.__dict__:
            current = self.__dict__[name]
            if getattr(current, "__module__", None) == __name__ and getattr(value, "__module__", None) != __name__:
                return
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _PendingModule
