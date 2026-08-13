import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from backend.config import settings
from backend.services.email_delivery import EmailDeliveryError, send_transactional_email

logger = logging.getLogger(__name__)

OTP_PURPOSE = "signup_email_verification"


class EmailOtpError(RuntimeError):
    status_code = 400
    code = "OTP_INVALID"
    public_message = "Verification code could not be accepted."


class EmailOtpRateLimited(EmailOtpError):
    status_code = 429
    code = "OTP_RATE_LIMITED"
    public_message = "Please wait before requesting another verification code."


class EmailOtpDeliveryFailed(EmailOtpError):
    status_code = 503
    code = "OTP_DELIVERY_FAILED"
    public_message = "Verification email could not be sent. Please try again later."


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _otp_hash(email: str, otp: str) -> str:
    key = settings.EMAIL_OTP_HASH_SECRET or settings.SECRET_KEY
    payload = f"{OTP_PURPOSE}:{normalize_email(email)}:{otp}".encode("utf-8")
    return hmac.new(key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


async def create_and_send_signup_otp(db, email: str, *, request_ip: str = "") -> Dict[str, Any]:
    normalized_email = normalize_email(email)
    if not normalized_email or "@" not in normalized_email:
        raise EmailOtpError()

    now = _now()
    latest = await db.email_otps.find_one(
        {"email": normalized_email, "purpose": OTP_PURPOSE},
        sort=[("created_at", -1)],
    )
    if latest and not latest.get("used"):
        seconds_since = (now - latest.get("created_at", now)).total_seconds()
        if seconds_since < settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS:
            raise EmailOtpRateLimited()
        if int(latest.get("resend_count", 0)) >= settings.EMAIL_OTP_MAX_RESENDS:
            raise EmailOtpRateLimited()

    otp = generate_otp()
    expires_at = now + timedelta(seconds=settings.EMAIL_OTP_TTL_SECONDS)
    resend_count = int((latest or {}).get("resend_count", 0)) + 1 if latest else 0
    await db.email_otps.update_many(
        {"email": normalized_email, "purpose": OTP_PURPOSE, "used": False},
        {"$set": {"used": True, "invalidated_at": now, "updated_at": now}},
    )
    await db.email_otps.insert_one(
        {
            "email": normalized_email,
            "otp_hash": _otp_hash(normalized_email, otp),
            "purpose": OTP_PURPOSE,
            "expires_at": expires_at,
            "created_at": now,
            "updated_at": now,
            "attempt_count": 0,
            "resend_count": resend_count,
            "used": False,
            "request_ip": request_ip,
        }
    )

    try:
        await send_transactional_email(
            normalized_email,
            "Verify your HireStack account",
            (
                "Your HireStack verification code is:\n\n"
                f"{otp}\n\n"
                "This code expires in 5 minutes.\n\n"
                "If you did not create a HireStack account, ignore this email."
            ),
        )
    except EmailDeliveryError as exc:
        logger.warning("Signup email OTP delivery failed for %s.", normalized_email)
        raise EmailOtpDeliveryFailed() from exc

    return {"email": normalized_email, "expires_at": expires_at, "cooldown_seconds": settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS}


async def verify_signup_otp(db, email: str, otp: str) -> Dict[str, Any]:
    normalized_email = normalize_email(email)
    if not normalized_email or not otp or len(otp) != 6 or not otp.isdigit():
        raise EmailOtpError()

    now = _now()
    record: Optional[Dict[str, Any]] = await db.email_otps.find_one(
        {"email": normalized_email, "purpose": OTP_PURPOSE},
        sort=[("created_at", -1)],
    )
    if not record or record.get("used"):
        raise EmailOtpError()
    if record.get("expires_at") and record["expires_at"] < now:
        await db.email_otps.update_one({"_id": record["_id"]}, {"$set": {"used": True, "expired_at": now, "updated_at": now}})
        raise EmailOtpError()
    if int(record.get("attempt_count", 0)) >= settings.EMAIL_OTP_MAX_ATTEMPTS:
        raise EmailOtpRateLimited()

    expected = record.get("otp_hash", "")
    actual = _otp_hash(normalized_email, otp)
    if not hmac.compare_digest(expected, actual):
        await db.email_otps.update_one({"_id": record["_id"]}, {"$inc": {"attempt_count": 1}, "$set": {"updated_at": now}})
        raise EmailOtpError()

    await db.email_otps.update_one({"_id": record["_id"]}, {"$set": {"used": True, "used_at": now, "updated_at": now}})
    result = await db.app_users.update_many(
        {"normalized_email": normalized_email},
        {"$set": {"email_verified": True, "signup_status": "verified", "updated_at": now}},
    )
    if result.matched_count == 0:
        raise EmailOtpError()
    return {"email": normalized_email, "email_verified": True, "signup_status": "verified"}
