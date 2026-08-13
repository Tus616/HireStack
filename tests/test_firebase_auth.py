import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.main as main_module
from backend.dependencies import get_candidate_user
from backend.main import app
from backend.models import AppUser, AuthenticatedPrincipal
from backend.services.firebase_auth import FirebaseAuthError, FirebaseAuthUnavailable


def principal(role="candidate", email_verified=True):
    return AuthenticatedPrincipal(
        uid="firebase-user-1",
        email="user@example.com",
        email_verified=email_verified,
        display_name="User",
        role=role,
        provider="password",
    )


class FakeAuthDatabase:
    def __init__(self, role="candidate", active=True, onboarding_completed=True):
        self.role = role
        self.active = active
        self.onboarding_completed = onboarding_completed

    async def sync_app_user(self, user):
        return AppUser(
            firebase_uid=user.uid,
            email=user.email,
            display_name=user.display_name,
            photo_url=user.photo_url,
            role=self.role,
            email_verified=user.email_verified,
            auth_provider=user.provider,
            is_active=self.active,
            onboarding_completed=self.onboarding_completed,
        )


class FirebaseAuthEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db_service = app.state.db_service
        self.original_main_db_service = main_module.db_service

    def tearDown(self):
        app.state.db_service = self.original_db_service
        main_module.db_service = self.original_main_db_service
        app.dependency_overrides.clear()

    def test_auth_me_accepts_valid_firebase_token_and_returns_safe_user(self):
        app.state.db_service = FakeAuthDatabase(role="candidate")

        with patch(
            "backend.dependencies.firebase_auth_service.verify_id_token",
            return_value=principal(role="admin"),
        ):
            response = TestClient(app).get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer test-token-value"},
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["uid"], "firebase-user-1")
        self.assertEqual(data["role"], "candidate")
        self.assertTrue(data["onboarding_completed"])
        self.assertNotIn("firebase_claims", data)
        self.assertNotIn("test-token-value", response.text)

    def test_missing_bearer_token_is_rejected(self):
        response = TestClient(app).get("/api/v1/auth/me")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Missing bearer token.")

    def test_cors_preflight_allows_local_frontend(self):
        response = TestClient(app).options(
            "/api/v1/auth/me",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_cors_headers_apply_to_auth_error_response(self):
        response = TestClient(app).get("/api/v1/auth/me", headers={"Origin": "http://localhost:5173"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_invalid_firebase_token_does_not_expose_raw_error_or_token(self):
        class SensitiveFirebaseAuthError(FirebaseAuthError):
            public_detail = "Invalid authentication credentials."

        with patch(
            "backend.dependencies.firebase_auth_service.verify_id_token",
            side_effect=SensitiveFirebaseAuthError("mongodb+srv://REDACTED credential detail"),
        ):
            response = TestClient(app).get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer sensitive-token"},
            )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "Invalid authentication credentials.")
        self.assertNotIn("sensitive-token", response.text)
        self.assertNotIn("mongodb+srv://", response.text)

    def test_firebase_service_unavailable_returns_safe_503(self):
        with patch(
            "backend.dependencies.firebase_auth_service.verify_id_token",
            side_effect=FirebaseAuthUnavailable("service-account secret detail"),
        ):
            response = TestClient(app).get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer token"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Authentication service is not available.")
        self.assertNotIn("service-account", response.text)

    def test_hr_route_rejects_candidate_role(self):
        app.state.db_service = FakeAuthDatabase(role="candidate")

        with patch(
            "backend.dependencies.firebase_auth_service.verify_id_token",
            return_value=principal(role="candidate"),
        ):
            response = TestClient(app).get(
                "/api/v1/jobs",
                headers={"Authorization": "Bearer test-token"},
            )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "HR access required.")


class AnonymousMigrationEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db_service = app.state.db_service
        self.original_main_db_service = main_module.db_service

    def tearDown(self):
        app.state.db_service = self.original_db_service
        main_module.db_service = self.original_main_db_service
        app.dependency_overrides.clear()

    def test_migration_endpoint_moves_legacy_candidate_session(self):
        class FakeMigrationDatabase:
            async def migrate_legacy_candidate_session(self, firebase_uid, legacy_session_id):
                self.firebase_uid = firebase_uid
                self.legacy_session_id = legacy_session_id
                return {
                    "migrated": True,
                    "already_migrated": False,
                    "counts": {"candidate_projects": 1},
                }

        fake_db = FakeMigrationDatabase()
        main_module.db_service = fake_db
        app.dependency_overrides[get_candidate_user] = lambda: principal()

        response = TestClient(app).post(
            "/api/v1/auth/migrate-anonymous-data",
            headers={"X-Legacy-Candidate-Session": "550e8400-e29b-41d4-a716-446655440000"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["migrated"])
        self.assertEqual(fake_db.firebase_uid, "firebase-user-1")
        self.assertEqual(fake_db.legacy_session_id, "550e8400-e29b-41d4-a716-446655440000")

    def test_migration_endpoint_rejects_invalid_legacy_session_safely(self):
        app.dependency_overrides[get_candidate_user] = lambda: principal()

        response = TestClient(app).post(
            "/api/v1/auth/migrate-anonymous-data",
            headers={"X-Legacy-Candidate-Session": "not-a-session"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Invalid legacy candidate session.")
        self.assertNotIn("not-a-session", response.text)


if __name__ == "__main__":
    unittest.main()
