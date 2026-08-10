import asyncio

import pytest

from backend.main import deterministic_resume_score_state, public_resume_score_payload
from backend.services import resume_evaluation_pipeline as pipeline
from backend.tools.google_oauth import google_oauth_status


def test_visible_url_extraction_normalization_and_deduplication():
    text = """
    Portfolio: www.harsh.dev), GitHub: github.com/harsh/project.
    Same repo again: https://github.com/harsh/project?utm_source=resume
    LinkedIn linkedin.com/in/harsh and YouTube https://youtu.be/demo123.
    """
    links = pipeline.extract_resume_links(text)
    normalized = {item["normalized_url"] for item in links}
    assert "https://harsh.dev" in normalized
    assert "https://github.com/harsh/project" in normalized
    assert "https://linkedin.com/in/harsh" in normalized
    assert "https://youtu.be/demo123" in normalized
    assert len([item for item in links if item["normalized_url"] == "https://github.com/harsh/project"]) == 1


def test_pdf_annotation_url_merging_preserves_source_priority():
    pdf_result = {"extracted_urls": ["https://drive.google.com/file/d/abc/view"]}
    text = "Resume also mentions drive.google.com/file/d/abc/view"
    links = pipeline.extract_resume_links(text, pdf_result)
    assert len(links) == 1
    assert links[0]["source"] == "pdf_annotation"


@pytest.mark.parametrize(
    "url,expected_type,provider",
    [
        ("github.com/user", "github_profile", "GitHub"),
        ("github.com/user/repo", "github_repository", "GitHub"),
        ("drive.google.com/file/d/abc/view", "google_drive_file", "Google Drive"),
        ("docs.google.com/document/d/abc/edit", "google_docs_document", "Google Docs"),
        ("youtube.com/watch?v=abc", "youtube_video", "YouTube"),
        ("credly.com/badges/abc", "certificate", "Credly"),
        ("leetcode.com/u/name", "coding_profile", "LeetCode"),
    ],
)
def test_link_classification(url, expected_type, provider):
    link = pipeline.classify_link({"original_url": url, "normalized_url": pipeline.normalize_url(url), "source": "visible_text", "confidence": 1})
    assert link["link_type"] == expected_type
    assert link["provider"] == provider


def test_tool_routing_creates_task_for_each_supported_link():
    links = pipeline.classify_links(pipeline.extract_resume_links("github.com/u/repo docs.google.com/document/d/abc/edit youtu.be/x credly.com/badge/1"))
    tasks = pipeline.create_tool_tasks(links)
    assert [task["tool_name"] for task in tasks] == ["GitHubTool", "GoogleDocsTool", "YouTubeTool", "CertificateTool"]


def test_tool_failure_isolation(monkeypatch):
    async def fake_invoke(task, candidate):
        if task["tool_name"] == "GitHubTool":
            raise RuntimeError("boom")
        return {"status_code": 200, "title": "OK"}

    monkeypatch.setattr(pipeline, "_invoke_tool", fake_invoke)
    links = pipeline.classify_links(pipeline.extract_resume_links("github.com/u/repo harsh.dev"))
    tasks = pipeline.create_tool_tasks(links)
    result = asyncio.run(pipeline.run_tool_tasks(tasks, None))
    assert len(result) == 2
    assert any(item["status"] == "failed" for item in result)
    assert any(item["status"] == "verified" for item in result)


def test_resume_intelligence_deterministic_fallback_has_structure():
    links = pipeline.classify_links(pipeline.extract_resume_links("Email a@b.com Skills Python React github.com/u/repo"))
    intel = pipeline.deterministic_resume_intelligence("Email a@b.com Skills Python React github.com/u/repo", None, links)
    assert intel["parsing_mode"] == "deterministic_fallback"
    assert intel["candidate"]["email"] == "a@b.com"
    assert intel["links"]


def test_scoring_weights_bounds_and_modes():
    evidence = [{"status": "verified", "url": "https://github.com/u/r", "link_type": "github_repository"}]
    scoring = pipeline.score_resume_evidence({
        "raw_resume_text": "Python React MongoDB project github",
        "job_description": "Python React FastAPI",
        "resume_intelligence": {"skills": ["Python", "React"], "projects": ["Project"]},
        "tool_evidence": evidence,
    })
    assert 0 <= scoring["overall_score"] <= 100
    assert round(sum(item["weight"] for item in scoring["components"].values()), 2) == 1.0
    assert scoring["score_mode"] in {"full_evidence", "partial_evidence"}


import asyncio

def test_degraded_fallback_is_marked_and_response_compatible():
    async def _run():
        return await deterministic_resume_score_state("Python React github.com/u/r", "Python FastAPI", ["provider timeout"])
    state = asyncio.run(_run())
    payload = public_resume_score_payload(state)
    # The deterministic fallback now runs the full evidence scoring pipeline,
    # so score_mode reflects actual evidence availability (e.g. partial_evidence)
    # rather than always being degraded_fallback.
    assert payload["score_mode"] in {"degraded_fallback", "partial_evidence", "full_evidence"}
    assert payload["fallbackUsed"] is True
    assert "score" in payload and "matchTier" in payload and "feedback" in payload


def test_oauth_diagnostics_shape():
    status = google_oauth_status()
    for key in [
        "credentials_file_exists",
        "token_file_exists",
        "token_valid",
        "refresh_token_exists",
        "granted_scopes",
        "required_scopes",
        "token_missing_scopes",
        "gmail_ready",
        "docs_ready",
        "drive_ready",
        "errors",
    ]:
        assert key in status


def test_report_node_reachable_in_graph():
    from backend.graph.workflow import app_graph

    graph_text = app_graph.get_graph().draw_ascii()
    assert "report_generator" in graph_text
    assert "email_sender" in graph_text
