import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from backend.services.email_otp import (
    EmailOtpError,
    EmailOtpExpired,
    EmailOtpRateLimited,
    create_and_send_signup_otp,
    mark_signup_otp_used,
    verify_signup_otp,
)
from backend.config import settings


def sort_value(value):
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


class FakeResult:
    def __init__(self, matched_count=0):
        self.matched_count = matched_count


class FakeCollection:
    def __init__(self, docs=None):
        self.docs = docs or []

    async def find_one(self, query, sort=None):
        matches = [doc for doc in self.docs if all(doc.get(key) == value for key, value in query.items())]
        if sort:
            key, direction = sort[0]
            matches.sort(key=lambda item: sort_value(item.get(key)), reverse=direction < 0)
        return matches[0] if matches else None

    async def insert_one(self, doc):
        doc = dict(doc)
        doc["_id"] = f"id-{len(self.docs) + 1}"
        self.docs.append(doc)
        return SimpleNamespace(inserted_id=doc["_id"])

    async def update_one(self, query, update):
        matched = 0
        for doc in self.docs:
            if all(doc.get(key) == value for key, value in query.items()):
                if "$set" in update:
                    doc.update(update["$set"])
                if "$inc" in update:
                    for key, value in update["$inc"].items():
                        doc[key] = doc.get(key, 0) + value
                matched = 1
                break
        return FakeResult(matched)

    async def update_many(self, query, update):
        matched = 0
        for doc in self.docs:
            if all(doc.get(key) == value for key, value in query.items()):
                if "$set" in update:
                    doc.update(update["$set"])
                matched += 1
        return FakeResult(matched)


class FakeDb:
    def __init__(self):
        self.email_otps = FakeCollection()


class EmailOtpServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_correct_otp_returns_temp_record_without_creating_or_verifying_user(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "User@Example.com", signup_metadata={"role": "candidate"})

        result = await verify_signup_otp(db, "user@example.com", "123456")

        self.assertEqual(result["email"], "user@example.com")
        self.assertEqual(result["signup_metadata"]["role"], "candidate")
        self.assertFalse(db.email_otps.docs[0]["used"])
        self.assertNotIn("123456", db.email_otps.docs[0].values())

    async def test_wrong_otp_increments_attempt_count(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")

        with self.assertRaises(EmailOtpError):
            await verify_signup_otp(db, "user@example.com", "000000")

        self.assertEqual(db.email_otps.docs[0]["attempt_count"], 1)

    async def test_expired_otp_is_rejected_and_consumed(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
        db.email_otps.docs[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)

        with self.assertRaises(EmailOtpExpired):
            await verify_signup_otp(db, "user@example.com", "123456")

        self.assertTrue(db.email_otps.docs[0]["used"])

    async def test_used_otp_cannot_be_reused(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
        result = await verify_signup_otp(db, "user@example.com", "123456")
        await mark_signup_otp_used(db, result["otp_id"])

        with self.assertRaises(EmailOtpError):
            await verify_signup_otp(db, "user@example.com", "123456")

    async def test_resend_cooldown_is_enforced(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
            with self.assertRaises(EmailOtpRateLimited):
                await create_and_send_signup_otp(db, "user@example.com")

    async def test_attempt_limit_is_enforced(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
        db.email_otps.docs[0]["attempt_count"] = settings.EMAIL_OTP_MAX_ATTEMPTS

        with self.assertRaises(EmailOtpRateLimited):
            await verify_signup_otp(db, "user@example.com", "000000")

    async def test_resend_invalidates_previous_otp_and_latest_code_wins(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", side_effect=["111111", "222222"]), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
            db.email_otps.docs[0]["created_at"] = datetime.now(timezone.utc) - timedelta(seconds=settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS + 1)
            await create_and_send_signup_otp(db, "user@example.com")

        self.assertTrue(db.email_otps.docs[0]["used"])
        self.assertFalse(db.email_otps.docs[1]["used"])
        with self.assertRaises(EmailOtpError):
            await verify_signup_otp(db, "user@example.com", "111111")
        result = await verify_signup_otp(db, "user@example.com", "222222")
        self.assertEqual(result["otp_id"], "id-2")

    async def test_timezone_naive_created_at_and_expires_at_do_not_crash(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", side_effect=["123456", "654321"]), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
            db.email_otps.docs[0]["created_at"] = (datetime.now(timezone.utc) - timedelta(seconds=settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS + 1)).replace(tzinfo=None)
            db.email_otps.docs[0]["expires_at"] = (datetime.now(timezone.utc) + timedelta(seconds=60)).replace(tzinfo=None)
            await create_and_send_signup_otp(db, "user@example.com")
            db.email_otps.docs[1]["expires_at"] = (datetime.now(timezone.utc) + timedelta(seconds=60)).replace(tzinfo=None)

        result = await verify_signup_otp(db, "user@example.com", "654321")
        self.assertEqual(result["email"], "user@example.com")


if __name__ == "__main__":
    unittest.main()
