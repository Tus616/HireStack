import re
import unittest
from pathlib import Path

from fastapi.routing import APIRoute

from backend.main import app


ROOT = Path(__file__).resolve().parents[1]


REQUIRED_BACKEND_ROUTES = {
    ("GET", "/api/v1/candidate/settings"),
    ("PUT", "/api/v1/candidate/settings/profile"),
    ("PUT", "/api/v1/candidate/settings/preferences"),
    ("PUT", "/api/v1/candidate/settings/appearance"),
    ("POST", "/api/v1/candidate/settings/profile-picture"),
    ("GET", "/api/v1/candidate/settings/profile-picture/view"),
    ("DELETE", "/api/v1/candidate/settings/profile-picture"),
    ("POST", "/api/v1/candidate/settings/resume"),
    ("GET", "/api/v1/candidate/settings/resume/view"),
    ("GET", "/api/v1/candidate/settings/resume/download"),
    ("DELETE", "/api/v1/candidate/settings/resume"),
    ("GET", "/api/v1/candidate/projects/{project_id}/architecture"),
    ("POST", "/api/v1/candidate/projects/{project_id}/architecture"),
    ("GET", "/api/v1/candidate/projects/{project_id}/architecture/{diagram_type}"),
    ("POST", "/api/v1/candidate/projects/{project_id}/architecture/regenerate"),
    ("POST", "/api/v1/candidate/projects/{project_id}/codebase-search"),
    ("GET", "/api/v1/candidate/projects/{project_id}/codebase-search/suggestions"),
    ("GET", "/api/v1/candidate/projects/{project_id}/codebase-search/history"),
    ("GET", "/api/v1/candidate/projects/{project_id}/codebase-search/history/{conversation_id}"),
    ("DELETE", "/api/v1/candidate/projects/{project_id}/codebase-search/history/{conversation_id}"),
    ("POST", "/api/v1/candidate/projects/{project_id}/codebase-search/feedback"),
    ("POST", "/api/v1/candidate/projects/{project_id}/interview-questions"),
    ("GET", "/api/v1/candidate/projects/{project_id}/interview-questions"),
    ("GET", "/api/v1/candidate/projects/{project_id}/interview-questions/{question_set_id}"),
    ("POST", "/api/v1/candidate/projects/{project_id}/interview-questions/{question_set_id}/answer"),
    ("POST", "/api/v1/candidate/projects/{project_id}/interview-questions/{question_set_id}/regenerate"),
    ("DELETE", "/api/v1/candidate/projects/{project_id}/interview-questions/{question_set_id}"),
    ("POST", "/api/v1/candidate/projects/{project_id}/resume-optimizer/generate"),
    ("GET", "/api/v1/candidate/projects/{project_id}/resume-optimizer"),
    ("GET", "/api/v1/candidate/projects/{project_id}/resume-optimizer/{version_id}"),
    ("PUT", "/api/v1/candidate/projects/{project_id}/resume-optimizer/{version_id}"),
    ("DELETE", "/api/v1/candidate/projects/{project_id}/resume-optimizer/{version_id}"),
    ("POST", "/api/v1/candidate/projects/{project_id}/resume-optimizer/metrics"),
    ("DELETE", "/api/v1/candidate/projects/{project_id}/resume-optimizer/metrics/{metric_id}"),
    ("POST", "/api/v1/candidate/projects/{project_id}/resume-optimizer/export"),
    ("POST", "/api/v1/candidate/general-interviews"),
    ("GET", "/api/v1/candidate/general-interviews"),
    ("GET", "/api/v1/candidate/general-interviews/{session_id}"),
    ("POST", "/api/v1/candidate/general-interviews/{session_id}/answer"),
    ("POST", "/api/v1/candidate/interviews/mock/{session_id}/transcribe"),
    ("GET", "/api/v1/hr/mentor/general/conversations"),
    ("GET", "/api/v1/hr/mentor/general/conversations/{conversation_id}"),
    ("DELETE", "/api/v1/hr/mentor/general/conversations/{conversation_id}"),
    ("POST", "/api/v1/hr/mentor/general/chat"),
    ("POST", "/api/v1/hr/settings/profile-picture"),
    ("GET", "/api/v1/hr/settings/profile-picture/view"),
    ("DELETE", "/api/v1/hr/settings/profile-picture"),
    ("POST", "/api/v1/hr/jobs/{job_id}/applications/{application_id}/resume/retry-extraction"),
}

REQUIRED_FRONTEND_ROUTES = {
    "/candidate/settings",
    "/hr/login",
    "/hr/signup",
    "/candidate/projects/architecture",
    "/candidate/projects/:projectId/architecture",
    "/candidate/projects/codebase-search",
    "/candidate/projects/:projectId/codebase-search",
    "/candidate/projects/interview-questions",
    "/candidate/projects/:projectId/interview-questions",
    "/candidate/projects/resume-optimizer",
    "/candidate/projects/:projectId/resume-optimizer",
    "/candidate/interviews/mock",
    "/hr/ai-mentor",
}

REQUIRED_SIDEBAR_TARGETS = {
    "/candidate/settings",
    "/candidate/projects/architecture",
    "/candidate/projects/codebase-search",
    "/candidate/projects/interview-questions",
    "/candidate/projects/resume-optimizer",
    "/candidate/interviews/mock",
}


def read_frontend(relative_path: str) -> str:
    return (ROOT / "frontend" / "src" / relative_path).read_text(encoding="utf-8")


def app_route_paths() -> set[tuple[str, str]]:
    registered = set()
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods or []:
            if method not in {"HEAD", "OPTIONS"}:
                registered.add((method, route.path))
    return registered


class RecentFeatureIntegrationRouteTests(unittest.TestCase):
    def test_backend_openapi_uses_hirestack_branding(self):
        self.assertEqual(app.title, "HireStack API")
        self.assertIn("HireStack Candidate and Recruitment Platform", app.description)

    def test_actual_fastapi_app_registers_recent_feature_endpoints(self):
        registered = app_route_paths()
        missing = sorted(REQUIRED_BACKEND_ROUTES - registered)
        self.assertEqual(missing, [])

    def test_frontend_router_registers_recent_feature_pages(self):
        source = read_frontend("App.jsx")
        for route in REQUIRED_FRONTEND_ROUTES:
            self.assertIn(f'path="{route}"', source)
        self.assertNotIn('path="*"', source[: source.find('path="/candidate/interviews/mock"')])

    def test_sidebar_links_point_to_registered_candidate_routes(self):
        app_source = read_frontend("App.jsx")
        sidebar_source = read_frontend("components/candidate/CandidatePortalComponents.jsx")
        registered_frontend = set(re.findall(r'path="([^"]+)"', app_source))
        missing = [target for target in sorted(REQUIRED_SIDEBAR_TARGETS) if target not in registered_frontend or f"to: '{target}'" not in sidebar_source]
        self.assertEqual(missing, [])

    def test_recent_helpers_use_shared_authenticated_api_client_and_single_prefix(self):
        helper_files = [
            "lib/candidateSettingsApi.js",
            "lib/projectArchitectureApi.js",
            "lib/codebaseSearchApi.js",
            "lib/projectInterviewQuestionsApi.js",
            "lib/resumeProjectOptimizerApi.js",
            "lib/generalInterviewsApi.js",
            "lib/aiMentorApi.js",
            "lib/hrRecruitmentApi.js",
        ]
        for helper in helper_files:
            with self.subTest(helper=helper):
                source = read_frontend(helper)
                self.assertIn("import api from './api';", source)
                self.assertNotIn("axios.create", source)
                self.assertNotIn("localhost:8000", source)
                self.assertNotRegex(source, r"/api/v1/api/v1|/api/api/v1")

    def test_api_base_url_defaults_to_backend_origin_without_api_suffix(self):
        source = read_frontend("lib/api.js")
        env_example = (ROOT / "frontend" / ".env.example").read_text(encoding="utf-8")
        self.assertIn("baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000'", source)
        self.assertIn("VITE_API_URL=http://localhost:8000", env_example)
        self.assertNotIn("VITE_API_URL=http://localhost:8000/api", env_example)
