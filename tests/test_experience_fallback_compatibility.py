import pytest
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from backend.services.resume_evaluation_pipeline import (
    _normalize_entry,
    _group_fallback_experience_lines,
    _resolve_entry_dates,
    _score_experience_component,
    _parse_jd_requirements,
    _evaluate_technical_entry,
)

class MockWorkEntry(BaseModel):
    title: Optional[str] = None
    company: Optional[str] = None
    timeline: Optional[str] = None
    responsibilities: Optional[List[str]] = None

JD = """Software Engineer Intern - Backend and AI Systems
Required Skills: Python, FastAPI, MongoDB, Git.
Experience: Freshers eligible."""

@pytest.fixture
def jd_reqs():
    return _parse_jd_requirements(JD)

def test_list_str_fallback_experience_not_skipped(jd_reqs):
    """List[str] fallback experience is not skipped and produces a valid non-zero score."""
    raw_lines = [
        "Summer of Bitcoin Intern Fedimint",
        "Rust, Typescript, Fedimint Protocol May 2025 – Aug 2025",
        "– Working on expanding the usage of e-cash mints and enhancing interoperability.",
        "– Contributed 20+ PRs across core repositories."
    ]
    intelligence = {"experience": raw_lines}
    res = _score_experience_component(None, intelligence, jd_reqs)
    
    assert res["score"] > 0.0
    assert res["details"]["entry_count"] == 1
    assert res["details"]["formal_months"] > 2.0

def test_fallback_lines_grouped_into_one_entry():
    """Lines belonging to the same experience block are grouped into a single normalized entry."""
    lines = [
        "• Summer of Bitcoin Intern Fedimint",
        "Rust, Typescript, Fedimint Protocol May 2025 – Aug 2025",
        "– Working on expanding the usage of e-cash mints.",
        "– Added RPC layer to the Rust Backend."
    ]
    grouped = _group_fallback_experience_lines(lines)
    assert len(grouped) == 1
    assert "Fedimint" in grouped[0]["title"]
    assert "May 2025 – Aug 2025" in grouped[0]["timeline"]
    assert len(grouped[0]["responsibilities"]) >= 2
    assert grouped[0]["source"] == "deterministic_fallback"

def test_two_separate_fallback_jobs_remain_separate():
    """Two distinct experience entries in fallback format remain two separate entries."""
    lines = [
        "• Summer of Bitcoin Intern Fedimint",
        "Rust, Typescript, Fedimint Protocol May 2025 – Aug 2025",
        "– Working on expanding the usage of e-cash mints.",
        "• Open Source Contributor OWASP BLT Project",
        "React, TypeScript, OWASP Standards Mar 2025 – Apr 2025",
        "– Improved Setup functions for new contributors."
    ]
    grouped = _group_fallback_experience_lines(lines)
    assert len(grouped) == 2
    assert "Fedimint" in grouped[0]["title"]
    assert "OWASP" in grouped[1]["title"]
    assert grouped[0]["timeline"] != ""
    assert grouped[1]["timeline"] != ""

def test_dates_inside_string_lines_resolved():
    """Date intervals embedded in fallback lines or descriptions resolve to correct months."""
    entry_timeline = {"timeline": "May 2025 – Aug 2025"}
    entry_desc = {"description": "Worked as intern between Jan 2024 to Jun 2024 on backend systems."}
    entry_dates = {"dates": "June 2025 – Sept 2025"}
    
    assert _resolve_entry_dates(entry_timeline) == pytest.approx(3.02, 0.2)
    assert _resolve_entry_dates(entry_desc) == pytest.approx(5.0, 0.5)
    assert _resolve_entry_dates(entry_dates) == pytest.approx(3.02, 0.2)

def test_technical_evidence_inside_bullets_contributes(jd_reqs):
    """Technical keywords, actions, and API/database mentions inside bullets contribute to entry score."""
    entry = {
        "title": "Backend Intern",
        "company": "Acme Corp",
        "timeline": "Jan 2024 - Apr 2024",
        "responsibilities": [
            "Built REST API endpoints using FastAPI and MongoDB.",
            "Deployed microservices using Docker and AWS."
        ],
        "description": "Built REST API endpoints using FastAPI and MongoDB. Deployed microservices using Docker and AWS."
    }
    eval_res = _evaluate_technical_entry(entry, jd_reqs, [])
    assert eval_res["technical_quality"] >= 40.0
    assert eval_res["jd_relevance"] > 0.0
    assert eval_res["contribution_clarity"] >= 40.0

def test_empty_strings_and_structures_ignored(jd_reqs):
    """Empty strings, whitespace lines, and empty lists do not create false experience entries."""
    assert _normalize_entry("") == []
    assert _normalize_entry("   ") == []
    assert _normalize_entry([]) == []
    assert _normalize_entry(None) == []
    
    res = _score_experience_component(None, {"experience": ["", "  ", "\n"]}, jd_reqs)
    assert res["score"] == 0.0
    assert res["details"]["entry_count"] == 0

def test_structured_vs_fallback_parity(jd_reqs):
    """Structured and fallback representations of the same experience produce close scores."""
    # Structured representation
    intel_structured = {
        "experience": [
            {
                "company": "Fedimint",
                "role": "Summer of Bitcoin Intern",
                "timeline": "May 2025 – Aug 2025",
                "technologies": ["Rust", "TypeScript", "Fedimint Protocol"],
                "responsibilities": [
                    "Working on expanding the usage of e-cash mints and enhancing interoperability within the Fedimint ecosystem.",
                    "Contributed 20+ PRs across core repositories:",
                    "fedimint-sdk #164 – Implementing new RPC layer and Multiple wallet support with the help of new WASM.",
                    "fedimint #7046 – Added RPC layer to the Rust Backend.",
                    "fedimint-sdk #128 – Implemented the backup functions required for wallet recovery and added docs."
                ]
            },
            {
                "company": "OWASP BLT Project",
                "role": "Open Source Contributor",
                "timeline": "Mar 2025 – Apr 2025",
                "technologies": ["React", "TypeScript", "OWASP Standards"],
                "responsibilities": [
                    "BLT #2801 – Improved Setup functions for new contributors.",
                    "BLT #2808 – Improved Docs for setting up BLT."
                ]
            }
        ]
    }
    
    # Fallback representation
    intel_fallback = {
        "experience": [
            "• Summer of Bitcoin Intern Fedimint",
            "Rust, Typescript, Fedimint Protocol May 2025 – Aug 2025",
            "– Working on expanding the usage of e-cash mints and enhancing interoperability within the Fedimint ecosystem.",
            "– Contributed 20+ PRs across core repositories:",
            "– fedimint-sdk #164 – Implementing new RPC layer and Multiple wallet support with the help of new WASM.",
            "– fedimint #7046 – Added RPC layer to the Rust Backend.",
            "– fedimint-sdk #128 – Implemented the backup functions required for wallet recovery and added docs.",
            "• Open Source Contributor OWASP BLT Project",
            "React, TypeScript, OWASP Standards Mar 2025 – Apr 2025",
            "– BLT #2801 – Improved Setup functions for new contributors.",
            "– BLT #2808 – Improved Docs for setting up BLT."
        ]
    }
    
    score_struct = _score_experience_component(None, intel_structured, jd_reqs)["score"]
    score_fb = _score_experience_component(None, intel_fallback, jd_reqs)["score"]
    
    assert score_struct > 0.0
    assert score_fb > 0.0
    assert abs(score_struct - score_fb) <= 5.0

def test_no_double_counting_between_work_and_projects(jd_reqs):
    """An entry present in both work_history and projects is not double counted."""
    entry = {
        "title": "Summer of Bitcoin Intern",
        "company": "Fedimint",
        "timeline": "May 2025 – Aug 2025",
        "description": "Summer of Bitcoin Intern at Fedimint."
    }
    intelligence = {
        "experience": [entry],
        "projects": [entry]
    }
    res = _score_experience_component(None, intelligence, jd_reqs)
    assert res["details"]["entry_count"] == 1
    assert res["details"]["formal_months"] == pytest.approx(3.02, 0.2)
