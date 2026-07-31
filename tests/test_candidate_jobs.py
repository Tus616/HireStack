import unittest

from fastapi.testclient import TestClient

import backend.main as main_module
from backend.dependencies import get_candidate_user
from backend.main import app
from backend.models import AuthenticatedPrincipal, Job


def principal():
    return AuthenticatedPrincipal(
        uid="candidate-1",
        email="candidate@example.com",
        email_verified=True,
        display_name="Candidate",
        role="candidate",
        provider="password",
    )


def make_job(job_id, title, status="OPEN"):
    return Job(
        id=job_id,
        title=title,
        job_description=f"{title} description",
        required_skills=["Python"],
        preferred_skills=[],
        experience_required_years=2,
        status=status,
        company="HireStack",
        location="Remote",
    )


class FakeCandidateJobsDatabase:
    def __init__(self, jobs):
        self.jobs = jobs

    async def get_jobs(self):
        return self.jobs

    async def get_job(self, job_id):
        return next((job for job in self.jobs if job.id == job_id), None)


class CandidateJobsEndpointTests(unittest.TestCase):
    def setUp(self):
        self.original_db_service = app.state.db_service
        self.original_main_db_service = main_module.db_service
        app.dependency_overrides[get_candidate_user] = principal

    def tearDown(self):
        app.state.db_service = self.original_db_service
        main_module.db_service = self.original_main_db_service
        app.dependency_overrides.clear()

    def set_db(self, jobs):
        fake_db = FakeCandidateJobsDatabase(jobs)
        app.state.db_service = fake_db
        main_module.db_service = fake_db

    def test_candidate_jobs_returns_wrapped_open_roles_only(self):
        self.set_db([
            make_job("open-1", "Backend Engineer", "OPEN"),
            make_job("active-1", "Frontend Engineer", "ACTIVE"),
            make_job("published-1", "Platform Engineer", "PUBLISHED"),
            make_job("closed-1", "Closed Role", "CLOSED"),
            make_job("draft-1", "Draft Role", "DRAFT"),
        ])

        response = TestClient(app).get("/api/v1/candidate/jobs")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("jobs", data)
        titles = [job["title"] for job in data["jobs"]]
        self.assertEqual(titles, ["Backend Engineer", "Frontend Engineer", "Platform Engineer"])
        self.assertNotIn("ranking", data["jobs"][0])
        self.assertEqual(data["jobs"][0]["company"], "HireStack")

    def test_candidate_jobs_empty_state_uses_stable_shape(self):
        self.set_db([])

        response = TestClient(app).get("/api/v1/candidate/jobs")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"jobs": []})

    def test_candidate_evaluation_rejects_missing_job_id(self):
        self.set_db([])

        response = TestClient(app).post(
            "/api/v1/recruitment/evaluate",
            data={"job_id": "missing-job"},
            files={"file": ("resume.pdf", b"%PDF-1.4", "application/pdf")},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"]["code"], "JOB_NOT_FOUND")

    def test_candidate_evaluation_rejects_closed_job_id_before_processing_resume(self):
        self.set_db([make_job("closed-1", "Closed Role", "CLOSED")])

        response = TestClient(app).post(
            "/api/v1/recruitment/evaluate",
            data={"job_id": "closed-1"},
            files={"file": ("resume.pdf", b"%PDF-1.4", "application/pdf")},
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["code"], "JOB_NOT_OPEN")


if __name__ == "__main__":
    unittest.main()
