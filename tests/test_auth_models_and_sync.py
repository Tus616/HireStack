import unittest
from types import SimpleNamespace

from pymongo.errors import DuplicateKeyError

from backend.models import AuthenticatedPrincipal, CandidateAccountInfoPublic
from backend.services.database import DatabaseService


class FakeAppUsers:
    def __init__(self, duplicate_on_insert=False, miss_first_lookup=False):
        self.docs = []
        self.duplicate_on_insert = duplicate_on_insert
        self.insert_calls = 0
        self.miss_first_lookup = miss_first_lookup
        self.find_calls = 0

    @staticmethod
    def _matches(doc, query):
        if "$or" in query:
            return any(FakeAppUsers._matches(doc, item) for item in query["$or"])
        return all(doc.get(key) == value for key, value in query.items())

    async def find_one(self, query, projection=None):
        self.find_calls += 1
        if self.miss_first_lookup and self.find_calls == 1:
            return None
        for doc in self.docs:
            if self._matches(doc, query):
                return dict(doc)
        return None

    async def update_one(self, query, update):
        for doc in self.docs:
            if self._matches(doc, query):
                doc.update(update.get("$set", {}))
                return SimpleNamespace(matched_count=1)
        return SimpleNamespace(matched_count=0)

    async def insert_one(self, doc):
        self.insert_calls += 1
        if self.duplicate_on_insert:
            self.duplicate_on_insert = False
            raise DuplicateKeyError("duplicate firebase_uid_1")
        doc = dict(doc)
        doc["_id"] = f"id-{len(self.docs) + 1}"
        self.docs.append(doc)
        return SimpleNamespace(inserted_id=doc["_id"])


class FakeDb:
    def __init__(self, duplicate_on_insert=False, miss_first_lookup=False):
        self.app_users = FakeAppUsers(duplicate_on_insert=duplicate_on_insert, miss_first_lookup=miss_first_lookup)
        self.hr_settings = FakeAppUsers()


def principal(uid="uid-1", email="user@example.com", provider="google.com", email_verified=True):
    return AuthenticatedPrincipal(
        uid=uid,
        email=email,
        email_verified=email_verified,
        display_name="User",
        role="candidate",
        provider=provider,
    )


class AuthModelsAndSyncTests(unittest.IsolatedAsyncioTestCase):
    def service(self, db):
        service = DatabaseService.__new__(DatabaseService)
        service.db = db
        service.require_ready = lambda: None
        return service

    def test_auth_models_accept_assigned_fields(self):
        user = principal()
        user.phone_verified = True
        user.signup_status = "active"
        public = CandidateAccountInfoPublic(
            email="user@example.com",
            email_verified=True,
            phone_verified=True,
            signup_status="active",
        )

        self.assertTrue(user.phone_verified)
        self.assertEqual(public.signup_status, "active")

    async def test_sync_app_user_is_idempotent_for_repeated_auth_me(self):
        db = FakeDb()
        service = self.service(db)

        first = await service.sync_app_user(principal())
        second = await service.sync_app_user(principal())

        self.assertEqual(first.firebase_uid, "uid-1")
        self.assertEqual(second.firebase_uid, "uid-1")
        self.assertEqual(len(db.app_users.docs), 1)
        self.assertEqual(db.app_users.insert_calls, 1)

    async def test_sync_app_user_handles_duplicate_key_race(self):
        db = FakeDb(duplicate_on_insert=True, miss_first_lookup=True)
        db.app_users.docs.append(
            {
                "_id": "existing-id",
                "firebase_uid": "uid-1",
                "email": "user@example.com",
                "normalized_email": "user@example.com",
                "display_name": "User",
                "role": "candidate",
                "email_verified": True,
                "signup_status": "active",
                "auth_provider": "google.com",
                "is_active": True,
                "legacy_candidate_session_ids": [],
                "onboarding_completed": False,
            }
        )
        service = self.service(db)

        user = await service.sync_app_user(principal())

        self.assertEqual(user.firebase_uid, "uid-1")
        self.assertEqual(len(db.app_users.docs), 1)
        self.assertEqual(db.app_users.insert_calls, 1)


if __name__ == "__main__":
    unittest.main()
