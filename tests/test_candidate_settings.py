import tempfile
import unittest

from fastapi.testclient import TestClient

import backend.main as main_module
from backend.dependencies import get_candidate_user
from backend.main import app
from backend.models import (
    AuthenticatedPrincipal,
    CandidateAppearanceSettings,
    CandidatePreferencesSettings,
    CandidateProfileSettings,
    CandidateSettingsPublic,
    CandidateStoredFilePublic,
)


def principal(uid="candidate-uid-1"):
    return AuthenticatedPrincipal(
        uid=uid,
        email="candidate@example.com",
        email_verified=True,
        display_name="Candidate",
        role="candidate",
        provider="password",
    )


class FakeSettingsDatabase:
    def __init__(self):
        self.profile = CandidateProfileSettings()
        self.preferences = CandidatePreferencesSettings()
        self.appearance = CandidateAppearanceSettings()
        self.profile_picture = None
        self.resume = None
        self.last_uid = None

    def settings(self):
        return CandidateSettingsPublic(
            profile=self.profile,
            preferences=self.preferences,
            appearance=self.appearance,
            profile_picture=self.profile_picture,
            resume=self.resume,
            account={
                "email": "candidate@example.com",
                "role": "candidate",
                "email_verified": True,
                "auth_provider": "password",
            },
        )

    async def get_candidate_settings(self, firebase_uid):
        self.last_uid = firebase_uid
        return self.settings()

    async def update_candidate_profile_settings(self, firebase_uid, profile):
        self.last_uid = firebase_uid
        self.profile = profile
        return self.settings()

    async def complete_candidate_onboarding(self, firebase_uid):
        self.last_uid = firebase_uid
        return CandidateSettingsPublic(
            profile=self.profile,
            preferences=self.preferences,
            appearance=self.appearance,
            profile_picture=self.profile_picture,
            resume=self.resume,
            account={
                "email": "candidate@example.com",
                "role": "candidate",
                "email_verified": True,
                "auth_provider": "password",
            },
            onboarding_completed=True,
            profile_completed=True,
        )

    async def update_candidate_preferences_settings(self, firebase_uid, preferences):
        self.last_uid = firebase_uid
        self.preferences = preferences
        return self.settings()

    async def update_candidate_appearance_settings(self, firebase_uid, appearance):
        self.last_uid = firebase_uid
        self.appearance = appearance
        return self.settings()

    async def update_candidate_settings_file(self, firebase_uid, field, metadata):
        self.last_uid = firebase_uid
        if metadata is not None:
            self.assert_safe_metadata(metadata)
        setattr(self, field, metadata)
        return self.settings()

    @staticmethod
    def assert_safe_metadata(metadata: CandidateStoredFilePublic):
        assert "/" not in metadata.storage_key
        assert "\\" not in metadata.storage_key


class CandidateSettingsEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db_service = main_module.db_service
        self.original_storage_dir = main_module.settings.CANDIDATE_SETTINGS_STORAGE_DIR
        self.original_picture_max = main_module.settings.CANDIDATE_PROFILE_PICTURE_MAX_MB
        self.original_resume_max = main_module.settings.CANDIDATE_RESUME_MAX_MB
        self.tempdir = tempfile.TemporaryDirectory()
        main_module.settings.CANDIDATE_SETTINGS_STORAGE_DIR = self.tempdir.name
        self.fake_db = FakeSettingsDatabase()
        main_module.db_service = self.fake_db
        app.dependency_overrides[get_candidate_user] = lambda: principal()

    def tearDown(self):
        app.dependency_overrides.clear()
        main_module.db_service = self.original_db_service
        main_module.settings.CANDIDATE_SETTINGS_STORAGE_DIR = self.original_storage_dir
        main_module.settings.CANDIDATE_PROFILE_PICTURE_MAX_MB = self.original_picture_max
        main_module.settings.CANDIDATE_RESUME_MAX_MB = self.original_resume_max
        self.tempdir.cleanup()

    def test_candidate_can_load_own_settings(self):
        response = TestClient(app).get("/api/v1/candidate/settings")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["account"]["role"], "candidate")
        self.assertEqual(self.fake_db.last_uid, "candidate-uid-1")
        self.assertNotIn("candidate-uid-1", response.text)

    def test_candidate_can_update_profile_and_frontend_uid_is_ignored(self):
        response = TestClient(app).put(
            "/api/v1/candidate/settings/profile",
            json={"full_name": "Real Candidate", "firebase_uid": "attacker", "role": "hr"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["profile"]["full_name"], "Real Candidate")
        self.assertEqual(response.json()["account"]["role"], "candidate")
        self.assertEqual(self.fake_db.last_uid, "candidate-uid-1")
        self.assertNotIn("attacker", response.text)

    def test_profile_validation_rejects_bad_year(self):
        response = TestClient(app).put(
            "/api/v1/candidate/settings/profile",
            json={"graduation_year": 1800},
        )

        self.assertEqual(response.status_code, 422)

    def test_preference_and_appearance_persistence(self):
        preferences = TestClient(app).put(
            "/api/v1/candidate/settings/preferences",
            json={
                "preferred_interview_difficulty": "ADVANCED",
                "preferred_topics": ["React"],
                "mock_interview_speech_rate": 1.2,
                "mock_interview_speech_pitch": 1.1,
                "mock_interview_speech_volume": 0.8,
                "mock_interview_voice_name": "Browser Default",
            },
        )
        appearance = TestClient(app).put(
            "/api/v1/candidate/settings/appearance",
            json={"theme": "system", "density": "compact", "sidebar_default": "collapsed", "reduced_motion": True},
        )

        self.assertEqual(preferences.status_code, 200)
        self.assertEqual(preferences.json()["preferences"]["preferred_interview_difficulty"], "ADVANCED")
        self.assertEqual(preferences.json()["preferences"]["mock_interview_speech_pitch"], 1.1)
        self.assertEqual(preferences.json()["preferences"]["mock_interview_speech_volume"], 0.8)
        self.assertEqual(appearance.status_code, 200)
        self.assertEqual(appearance.json()["appearance"]["sidebar_default"], "collapsed")

    def test_candidate_can_complete_profile_onboarding(self):
        response = TestClient(app).post("/api/v1/candidate/settings/onboarding/complete")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["onboarding_completed"])
        self.assertTrue(response.json()["profile_completed"])
        self.assertEqual(self.fake_db.last_uid, "candidate-uid-1")

    def test_profile_picture_validation_and_remove(self):
        unsupported = TestClient(app).post(
            "/api/v1/candidate/settings/profile-picture",
            files={"file": ("avatar.gif", b"GIF89a", "image/gif")},
        )
        supported = TestClient(app).post(
            "/api/v1/candidate/settings/profile-picture",
            files={"file": ("avatar.png", b"\x89PNG\r\n", "image/png")},
        )
        removed = TestClient(app).delete("/api/v1/candidate/settings/profile-picture")

        self.assertEqual(unsupported.status_code, 415)
        self.assertEqual(supported.status_code, 200)
        self.assertEqual(supported.json()["profile_picture"]["original_filename"], "avatar.png")
        self.assertNotIn("storage_key", supported.json()["profile_picture"])
        self.assertEqual(removed.status_code, 200)
        self.assertIsNone(removed.json()["profile_picture"])

    def test_profile_picture_view_is_owner_scoped_and_does_not_expose_storage_key(self):
        metadata = CandidateStoredFilePublic(
            original_filename="avatar.png",
            content_type="image/png",
            size_bytes=6,
            uploaded_at=main_module.datetime.now(main_module.timezone.utc),
            storage_key="avatar-safe.png",
        )
        self.fake_db.profile_picture = metadata
        path = main_module._candidate_settings_file_path("candidate-uid-1", "profile_picture", metadata.storage_key)
        path.write_bytes(b"\x89PNG\r\n")

        response = TestClient(app).get("/api/v1/candidate/settings/profile-picture/view")
        settings_response = TestClient(app).get("/api/v1/candidate/settings")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertIn("inline", response.headers["content-disposition"])
        self.assertNotIn("avatar-safe.png", settings_response.text)

    def test_resume_pdf_validation_oversized_rejection_and_remove(self):
        main_module.settings.CANDIDATE_RESUME_MAX_MB = 0
        oversized = TestClient(app).post(
            "/api/v1/candidate/settings/resume",
            files={"file": ("resume.pdf", b"%PDF-1.4", "application/pdf")},
        )
        main_module.settings.CANDIDATE_RESUME_MAX_MB = 10
        unsupported = TestClient(app).post(
            "/api/v1/candidate/settings/resume",
            files={"file": ("resume.txt", b"hello", "text/plain")},
        )
        supported = TestClient(app).post(
            "/api/v1/candidate/settings/resume",
            files={"file": ("resume.pdf", b"%PDF-1.4", "application/pdf")},
        )
        removed = TestClient(app).delete("/api/v1/candidate/settings/resume")

        self.assertEqual(oversized.status_code, 413)
        self.assertEqual(unsupported.status_code, 415)
        self.assertEqual(supported.status_code, 200)
        self.assertEqual(supported.json()["resume"]["parsed_status"], "stored")
        self.assertNotIn("storage_key", supported.json()["resume"])
        self.assertEqual(removed.status_code, 200)
        self.assertIsNone(removed.json()["resume"])

    def test_candidate_can_view_and_download_owned_resume_pdf(self):
        metadata = CandidateStoredFilePublic(
            original_filename="resume.pdf",
            content_type="application/pdf",
            size_bytes=8,
            uploaded_at=main_module.datetime.now(main_module.timezone.utc),
            storage_key="resume-safe.pdf",
            parsed_status="stored",
        )
        self.fake_db.resume = metadata
        path = main_module._candidate_settings_file_path("candidate-uid-1", "resume", metadata.storage_key)
        path.write_bytes(b"%PDF-1.4")

        view = TestClient(app).get("/api/v1/candidate/settings/resume/view")
        download = TestClient(app).get("/api/v1/candidate/settings/resume/download")

        self.assertEqual(view.status_code, 200)
        self.assertEqual(view.headers["content-type"], "application/pdf")
        self.assertIn("inline", view.headers["content-disposition"])
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.headers["content-type"], "application/pdf")
        self.assertIn("attachment", download.headers["content-disposition"])

    def test_missing_saved_resume_returns_safe_404(self):
        response = TestClient(app).get("/api/v1/candidate/settings/resume/view")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "RESUME_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
