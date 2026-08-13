import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.main as main_module
from backend.main import app


class FakeResult:
    def __init__(self, matched_count=0):
        self.matched_count = matched_count


class FakeCollection:
    def __init__(self):
        self.docs = []

    @staticmethod
    def _matches(doc, query):
        return all(doc.get(key) == value for key, value in query.items())

    async def find_one(self, query, sort=None):
        matches = [doc for doc in self.docs if self._matches(doc, query)]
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
            if self._matches(doc, query):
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
            if self._matches(doc, query):
                if "$set" in update:
                    doc.update(update["$set"])
                matched += 1
        return FakeResult(matched)


class FakeDb:
    def __init__(self):
        self.email_otps = FakeCollection()
        self.app_users = FakeCollection()


class FakeDatabaseService:
    def __init__(self):
        self.db = FakeDb()

    def require_ready(self):
        return None

    async def app_user_email_exists(self, email):
        return bool(await self.db.app_users.find_one({"normalized_email": email.lower()}))

    async def create_app_user_after_email_otp(self, *, firebase_uid, email, display_name, role="candidate", hr_profile=None):
        doc = {
            "firebase_uid": firebase_uid,
            "email": email,
            "normalized_email": email.lower(),
            "display_name": display_name,
            "role": role,
            "email_verified": True,
            "signup_status": "active",
            "auth_provider": "password",
        }
        if hr_profile:
            doc["hr_profile"] = hr_profile
        await self.db.app_users.insert_one(doc)
        return doc


class FakeFirebaseAuthService:
    def __init__(self):
        self.users = {}

    def email_exists(self, email):
        return email.lower() in self.users

    def create_email_password_user(self, *, email, password, display_name=None):
        uid = f"firebase-{len(self.users) + 1}"
        self.users[email.lower()] = {
            "uid": uid,
            "email": email,
            "password": password,
            "display_name": display_name,
        }
        return SimpleNamespace(uid=uid)

    def create_custom_token(self, uid):
        return f"custom-token-for-{uid}"

    def delete_user(self, uid):
        for email, user in list(self.users.items()):
            if user["uid"] == uid:
                del self.users[email]


class StrictEmailSignupFlowTests(unittest.TestCase):
    def setUp(self):
        self.original_db_service = main_module.db_service
        self.original_state_db_service = app.state.db_service
        self.fake_db_service = FakeDatabaseService()
        self.fake_firebase = FakeFirebaseAuthService()
        main_module.db_service = self.fake_db_service
        app.state.db_service = self.fake_db_service

    def tearDown(self):
        main_module.db_service = self.original_db_service
        app.state.db_service = self.original_state_db_service
        app.dependency_overrides.clear()

    def test_strict_otp_first_signup_creates_accounts_only_after_correct_otp(self):
        client = TestClient(app)

        with patch("backend.services.email_otp.generate_otp", return_value="123456"), patch(
            "backend.services.email_otp.send_transactional_email", return_value={"status": "delivered"}
        ), patch("backend.main.firebase_auth_service", self.fake_firebase):
            start = client.post(
                "/api/v1/auth/start-email-otp",
                json={"email": "User@Example.com", "role": "candidate", "display_name": "User"},
            )
            self.assertEqual(start.status_code, 200)
            self.assertEqual(len(self.fake_db_service.db.email_otps.docs), 1)
            self.assertFalse(self.fake_firebase.email_exists("user@example.com"))
            self.assertEqual(len(self.fake_db_service.db.app_users.docs), 0)

            wrong = client.post(
                "/api/v1/auth/verify-email-otp",
                json={"email": "user@example.com", "otp": "000000", "password": "correct-horse", "role": "candidate"},
            )
            self.assertEqual(wrong.status_code, 400)
            self.assertFalse(self.fake_firebase.email_exists("user@example.com"))
            self.assertEqual(len(self.fake_db_service.db.app_users.docs), 0)

            correct = client.post(
                "/api/v1/auth/verify-email-otp",
                json={
                    "email": "user@example.com",
                    "otp": "123456",
                    "password": "correct-horse",
                    "role": "candidate",
                    "display_name": "User",
                },
            )
            self.assertEqual(correct.status_code, 200)
            self.assertTrue(self.fake_firebase.email_exists("user@example.com"))
            self.assertEqual(len(self.fake_db_service.db.app_users.docs), 1)
            self.assertTrue(self.fake_db_service.db.app_users.docs[0]["email_verified"])
            self.assertEqual(self.fake_db_service.db.app_users.docs[0]["signup_status"], "active")
            self.assertEqual(correct.json()["custom_token"], "custom-token-for-firebase-1")


if __name__ == "__main__":
    unittest.main()
