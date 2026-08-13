import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from backend.services.email_otp import (
    EmailOtpError,
    EmailOtpRateLimited,
    OTP_PURPOSE,
    create_and_send_signup_otp,
    verify_signup_otp,
)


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
            matches.sort(key=lambda item: item.get(key), reverse=direction < 0)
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
        self.app_users = FakeCollection([{"normalized_email": "user@example.com", "email_verified": False}])


class EmailOtpServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_correct_otp_marks_user_verified_and_record_used(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "User@Example.com")

        result = await verify_signup_otp(db, "user@example.com", "123456")

        self.assertTrue(result["email_verified"])
        self.assertTrue(db.app_users.docs[0]["email_verified"])
        self.assertTrue(db.email_otps.docs[0]["used"])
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
        self.assertFalse(db.app_users.docs[0]["email_verified"])

    async def test_expired_otp_is_rejected_and_consumed(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
        db.email_otps.docs[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)

        with self.assertRaises(EmailOtpError):
            await verify_signup_otp(db, "user@example.com", "123456")

        self.assertTrue(db.email_otps.docs[0]["used"])

    async def test_used_otp_cannot_be_reused(self):
        db = FakeDb()
        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ):
            await create_and_send_signup_otp(db, "user@example.com")
        await verify_signup_otp(db, "user@example.com", "123456")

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


if __name__ == "__main__":
    unittest.main()
