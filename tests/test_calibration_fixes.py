import sys, os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.services.resume_evaluation_pipeline import (
    score_resume_evidence,
    classify_links,
    deterministic_resume_intelligence,
    extract_resume_links,
)

# ========================================================
# JD
# ========================================================

JOB_DESCRIPTION = """
Senior DevOps Engineer
Required: Docker AND CI/CD
"""

# ========================================================
# RESUMES
# ========================================================

NONE_MATCHED = """
Name: Basic User
Skills: MS Word
Experience: None
Projects: None
"""

ONE_MATCHED = """
Name: Half DevOps
Skills: Docker
Experience: Worked with Docker
Projects: Docker container
"""

ALL_MATCHED = """
Name: Full DevOps
Skills: Docker, CI/CD, Jenkins, GitHub Actions
Experience: Built CI/CD pipelines using Docker
Projects: CI/CD with Docker
"""

def build_state(resume_text: str, jd_text: str) -> dict:
    links = classify_links(extract_resume_links(resume_text))
    intelligence = deterministic_resume_intelligence(resume_text, None, links, [])
    return {
        "raw_resume_text": resume_text,
        "job_description": jd_text,
        "candidate": None,
        "classified_links": links,
        "resume_intelligence": intelligence,
        "tool_evidence": [],
        "fallback_used": True,
        "fallback_reason": "Test: no live tools",
    }

def test_all_of_none_matched():
    s = score_resume_evidence(build_state(NONE_MATCHED, JOB_DESCRIPTION))
    missing = [k.lower() for k in s["missing_keywords"]]
    # Should contain both docker and ci/cd, or the group label "Docker AND CI/CD"
    assert any("docker" in m and "ci/cd" in m for m in missing) or (any("docker" in m for m in missing) and any("ci/cd" in m for m in missing))

def test_all_of_one_matched():
    s = score_resume_evidence(build_state(ONE_MATCHED, JOB_DESCRIPTION))
    missing = [k.lower() for k in s["missing_keywords"]]
    matched = [k.lower() for k in s["matched_keywords"]]
    
    # Docker should be in matched
    assert any("docker" in m for m in matched), "Docker should be matched"
    # CI/CD should be in missing
    assert any("ci/cd" in m for m in missing), "CI/CD should be missing"
    # Docker MUST NOT be in missing
    assert not any("docker" in m for m in missing), f"Docker must not be in missing, got: {missing}"
    
    # Coverage should be partial (so jd_match score should be > 0 but not full)
    jd_score = s["components"]["jd_match"]["score"]
    assert 0 < jd_score < 60, f"Coverage should be partial, got jd_match score: {jd_score}"

def test_all_of_all_matched():
    s = score_resume_evidence(build_state(ALL_MATCHED, JOB_DESCRIPTION))
    missing = [k.lower() for k in s["missing_keywords"]]
    matched = [k.lower() for k in s["matched_keywords"]]
    
    assert any("docker" in m for m in matched)
    assert any("ci/cd" in m for m in matched)
    assert not missing, f"Should have no missing keywords, got: {missing}"

def test_tier_boundaries():
    from backend.services.resume_evaluation_pipeline import build_evaluations_from_score
    
    def get_tier(score):
        ev = build_evaluations_from_score({}, {"overall_score": score})
        return ev["ranking"].rank_tier

    assert get_tier(39.99) == "Tier 5 - Not Recommended"
    assert get_tier(40.00) == "Tier 4 - Limited Match"
    assert get_tier(54.99) == "Tier 4 - Limited Match"
    assert get_tier(55.00) == "Tier 3 - Moderate Match"
    assert get_tier(64.99) == "Tier 3 - Moderate Match"
    assert get_tier(65.00) == "Tier 2 - Good Match"
    assert get_tier(74.99) == "Tier 2 - Good Match"
    assert get_tier(75.00) == "Tier 1 - Strong Match"
    assert get_tier(84.99) == "Tier 1 - Strong Match"
    assert get_tier(85.00) == "Excellent Match"
    assert get_tier(100.00) == "Excellent Match"
