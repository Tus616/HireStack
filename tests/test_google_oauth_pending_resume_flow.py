from fastapi.testclient import TestClient

import backend.main as main_module
from backend.dependencies import get_candidate_user
from backend.main import app
from backend.models import AuthenticatedPrincipal
from backend.services import pending_resume_evaluations as pending_store


def principal(uid="candidate-1"):
    return AuthenticatedPrincipal(
        uid=uid,
        email=f"{uid}@example.com",
        email_verified=True,
        display_name="Candidate",
        role="candidate",
        provider="password",
    )


class FakeGraph:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, state):
        self.calls += 1
        return main_module.deterministic_resume_score_state(
            state["raw_resume_text"],
            state["job_description"],
            [],
        )


class FakePDFTool:
    async def run(self, file_path):
        return {"extracted_text": "Python FastAPI GitHub https://github.com/tus616/demo", "extracted_urls": []}


class FakeOAuthFlow:
    def __init__(self):
        self.credentials = type("Credentials", (), {"to_json": lambda self: '{"token": "ok", "scopes": []}'})()

    def authorization_url(self, **kwargs):
        assert "state" in kwargs
        assert "Python" not in kwargs["state"]
        return f"https://accounts.google.com/o/oauth2/auth?state={kwargs['state']}", kwargs["state"]

    def fetch_token(self, code):
        assert code == "ok"


def configure_pending_store(monkeypatch, tmp_path):
    root = tmp_path / "pending_resume_evaluations"
    monkeypatch.setattr(pending_store, "PENDING_ROOT", root)
    monkeypatch.setattr(pending_store, "STATE_ROOT", root / "oauth_states")


def test_resume_request_with_missing_token_returns_authorization_required(monkeypatch, tmp_path):
    configure_pending_store(monkeypatch, tmp_path)
    monkeypatch.setattr(main_module, "get_google_oauth_status", lambda refresh_if_possible=False: {
        "credentials_file_exists": True,
        "token_file_exists": False,
        "token_valid": False,
        "token_missing_scopes": ["https://www.googleapis.com/auth/drive.readonly"],
        "authorization_required": True,
    })
    app.dependency_overrides[get_candidate_user] = lambda: principal()
    try:
        response = TestClient(app).post(
            "/api/v1/recruitment/evaluate",
            data={"custom_job_description": "Python backend", "frontend_return_path": "/candidate/playground"},
            files={"file": ("resume.pdf", b"%PDF-1.4\n", "application/pdf")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "authorization_required"
    assert payload["authorization_required"] is True
    assert payload["pending_evaluation_id"]
    assert payload["oauth_url"].startswith("http://localhost:8000/auth/google/start?")
    assert "custom_job_description" not in payload["oauth_url"]
    assert list(pending_store.PENDING_ROOT.glob("*.json"))


def test_oauth_start_uses_server_side_opaque_state(monkeypatch, tmp_path):
    configure_pending_store(monkeypatch, tmp_path)
    record = pending_store.create_pending_evaluation(
        owner_user_id="candidate-1",
        job_id=None,
        custom_job_description="Python secret JD",
        candidate_id=None,
        upload_filename="resume.pdf",
        content_type="application/pdf",
        source_file_path=__file__,
        frontend_return_path="/candidate/playground",
    )
    monkeypatch.setattr(main_module, "required_google_scopes", lambda: ["https://www.googleapis.com/auth/drive.readonly"])
    monkeypatch.setattr(main_module, "_google_oauth_flow", lambda scopes=None: FakeOAuthFlow())
    monkeypatch.setattr(main_module, "_require_local_google_oauth_request", lambda request: None)

    response = TestClient(app).get(
        f"/auth/google/start?pending_evaluation_id={record['pending_evaluation_id']}",
        follow_redirects=False,
    )

    assert response.status_code == 307
    location = response.headers["location"]
    assert "accounts.google.com" in location
    assert "Python" not in location
    assert "secret" not in location


def test_pending_resume_retries_existing_endpoint_and_runs_pipeline_once(monkeypatch, tmp_path):
    configure_pending_store(monkeypatch, tmp_path)
    resume_path = tmp_path / "resume.pdf"
    resume_path.write_bytes(b"%PDF-1.4\n")
    record = pending_store.create_pending_evaluation(
        owner_user_id="candidate-1",
        job_id=None,
        custom_job_description="Python FastAPI",
        candidate_id=None,
        upload_filename="resume.pdf",
        content_type="application/pdf",
        source_file_path=str(resume_path),
        frontend_return_path="/candidate/playground",
    )
    graph = FakeGraph()
    monkeypatch.setattr(main_module, "get_google_oauth_status", lambda refresh_if_possible=False: {
        "credentials_file_exists": True,
        "token_file_exists": True,
        "token_valid": True,
        "token_missing_scopes": [],
        "authorization_required": False,
    })
    monkeypatch.setattr(main_module, "PDFTool", lambda: FakePDFTool())
    monkeypatch.setattr(main_module, "app_graph", graph)
    monkeypatch.setattr(main_module, "ensure_scored_state", lambda state: state)
    app.dependency_overrides[get_candidate_user] = lambda: principal()
    try:
        response = TestClient(app).post(
            "/api/v1/recruitment/evaluate",
            data={"pending_evaluation_id": record["pending_evaluation_id"]},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert graph.calls == 1


def test_another_user_cannot_resume_pending_evaluation(monkeypatch, tmp_path):
    configure_pending_store(monkeypatch, tmp_path)
    resume_path = tmp_path / "resume.pdf"
    resume_path.write_bytes(b"%PDF-1.4\n")
    record = pending_store.create_pending_evaluation(
        owner_user_id="candidate-1",
        job_id=None,
        custom_job_description="Python",
        candidate_id=None,
        upload_filename="resume.pdf",
        content_type="application/pdf",
        source_file_path=str(resume_path),
        frontend_return_path="/candidate/playground",
    )
    app.dependency_overrides[get_candidate_user] = lambda: principal("candidate-2")
    try:
        response = TestClient(app).post(
            "/api/v1/recruitment/evaluate",
            data={"pending_evaluation_id": record["pending_evaluation_id"]},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "PENDING_EVALUATION_FORBIDDEN"
