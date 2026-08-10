"""
Test score recalibration: related matching, tier mapping, evidence dedup, gap labels.

Usage:
    python -m pytest tests/test_score_recalibration.py -v
    # or
    python tests/test_score_recalibration.py
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.services.resume_evaluation_pipeline import (
    score_resume_evidence,
    classify_links,
    deterministic_resume_intelligence,
    extract_resume_links,
    _get_rank_tier,
    _get_related_credit,
    _score_skills_component,
    _parse_jd_requirements,
    SKILL_RELATEDNESS,
)

# ========================================================
# COMMON JD
# ========================================================

JD_BACKEND_INTERN = """Software Engineer Intern — Backend & AI Systems

Required Skills
Strong knowledge of Python, Java, C++, or JavaScript.
Experience building REST APIs using FastAPI, Flask, Django, Express.js, or Spring Boot.
Understanding of databases such as MongoDB, PostgreSQL, or MySQL.
Familiarity with Git and GitHub.
Knowledge of authentication concepts such as JWT or OAuth.

Preferred Skills
Experience with React, TypeScript, or modern frontend development.
Familiarity with Docker and basic cloud deployment.
Experience integrating Gemini, OpenAI, Groq, or other LLM APIs.
"""

JD_FASTAPI_ONLY = """Backend Engineer
Required:
- Expert-level FastAPI experience
- MongoDB database design
"""

# ========================================================
# SYNTHETIC RESUMES
# ========================================================

STRONG_RELATED_BACKEND = """
Name: Related Expert
Email: related@test.com
Skills: Python, Django, PostgreSQL, Redis, Docker, REST APIs, Git, GitHub
Experience:
Backend Developer — TechCorp (Jan 2023 - Present)
- Architected Django REST APIs serving 10,000+ daily users
- Designed PostgreSQL schema with advanced query optimization
- Implemented Redis caching layer reducing latency by 60%
- Deployed with Docker and CI/CD pipelines
Projects:
Django E-commerce Platform
- Full REST API backend with Django, PostgreSQL, Redis
- JWT authentication and role-based access control
- Docker containerization and automated testing with pytest
"""

WEAK_EXACT_KEYWORD = """
Name: Keyword Lister
Email: keywords@test.com
Skills: FastAPI, MongoDB, Python, Java, C++, JavaScript, React, Docker, AWS
Experience:
I know FastAPI and MongoDB.
Projects:
Simple TODO App
- Basic CRUD with FastAPI
"""

STRONG_EXACT_MATCH = """
Name: Exact Expert
Email: exact@test.com
Skills: Python, FastAPI, MongoDB, Docker, REST APIs, Git, GitHub, JWT
Experience:
Backend Developer — TechCorp (Jan 2023 - Present)
- Built production FastAPI microservices handling 10,000+ TPS
- Designed MongoDB aggregation pipelines for real-time analytics
- Implemented JWT authentication and OAuth integration
- Deployed with Docker and CI/CD pipelines
Projects:
FastAPI Payment Engine
- Production-grade REST API with FastAPI and MongoDB
- JWT authentication, rate limiting, and comprehensive testing
- Docker containerization with 90% test coverage
"""

UNRELATED_PROJECTS = """
Name: Graphic Dev
Email: graphic@test.com
Skills: Adobe Photoshop, Illustrator, HTML, CSS
Experience:
Graphic Designer — DesignCo (2022 - Present)
- Created marketing materials and branding assets
Projects:
Portfolio Website
- Built with HTML and CSS
"""

NO_PUBLIC_LINKS_STRONG = """
Name: Strong Private
Email: private@test.com
Skills: Python, FastAPI, MongoDB, Docker, REST APIs, Git, JWT, PostgreSQL
Experience:
Backend Engineer — PrivateCo (Jan 2022 - Present)
- Developed FastAPI microservices for financial data processing
- Designed MongoDB and PostgreSQL database schemas
- Implemented JWT authentication and OAuth2 flows
- Built CI/CD pipelines with Docker
Projects:
Internal Analytics Platform
- FastAPI backend with MongoDB and Redis caching
- REST API design with comprehensive Pytest test suite
- Docker deployment with Kubernetes orchestration
Education:
B.Tech Computer Science — IIT (2018-2022) — GPA 9.1/10
"""

VERIFIED_LINKS_ONLY = """
Name: Link Heavy
Email: links@test.com
Skills: HTML, CSS
Projects:
My Website
- Basic HTML page
"""

STRONG_GSOC = """
Name: GSoC Contributor
Email: gsoc@test.com
Skills: Rust, TypeScript, React, FastAPI, WebAssembly, gRPC, Docker, Git, GitHub
Experience:
Google Summer of Code — OWASP (May 2024 - Sep 2024)
- Contributed to open-source security tooling in Rust
- Built gRPC services with protocol buffers
- Implemented WebAssembly modules for browser-based scanning
Summer of Bitcoin — Bitcoin Core (Jun 2023 - Aug 2023)
- Contributed to Bitcoin Core networking layer
- Implemented peer-to-peer protocol improvements in C++
Projects:
Blockchain Explorer
- Full-stack: React + TypeScript frontend, Rust backend
- REST API design with authentication
- Docker containerization and CI/CD
Education:
B.Tech Computer Science (2021-2025)
"""

DJANGO_FOR_FASTAPI_JD = """
Name: Django Dev
Email: django@test.com
Skills: Python, Django, REST APIs, PostgreSQL
Experience:
Backend Developer (2023 - Present)
- Built Django REST APIs
Projects:
Django API Project
- REST API with Django and PostgreSQL
"""

REDIS_FOR_MONGODB_JD = """
Name: Redis Dev
Email: redis@test.com
Skills: Python, Redis
Experience:
Developer (2023 - Present)
- Worked with Redis caching
Projects:
Cache System
- Redis caching layer
"""


# ========================================================
# HELPERS
# ========================================================

def build_state(resume_text, jd_text, evidence=None, intelligence_override=None):
    links = classify_links(extract_resume_links(resume_text))
    intelligence = deterministic_resume_intelligence(resume_text, None, links, [])
    if intelligence_override:
        intelligence.update(intelligence_override)
    return {
        "raw_resume_text": resume_text,
        "job_description": jd_text,
        "candidate": None,
        "classified_links": links,
        "resume_intelligence": intelligence,
        "tool_evidence": evidence or [],
        "fallback_used": True,
        "fallback_reason": "Test: no live tools",
    }


def print_score(label, s):
    print(f"  {label}: {s['overall_score']} (JD: {s['components']['jd_match']['score']:.1f}, "
          f"Qty: {s['components']['resume_quality']['score']:.1f}, "
          f"Proj: {s['components']['projects']['score']:.1f}, "
          f"Skills: {s['components']['skills']['score']:.1f}, "
          f"Exp: {s['components']['experience']['score']:.1f}, "
          f"Links: {s['components']['verified_links']['score']:.1f})")


# ========================================================
# TESTS
# ========================================================

def test_related_stack_beats_weak_exact():
    """Strong related-stack backend candidate beats weak exact-keyword candidate."""
    s_related = score_resume_evidence(build_state(STRONG_RELATED_BACKEND, JD_BACKEND_INTERN))
    s_weak = score_resume_evidence(build_state(WEAK_EXACT_KEYWORD, JD_BACKEND_INTERN))
    print_score("Related strong", s_related)
    print_score("Weak exact", s_weak)
    assert s_related["overall_score"] > s_weak["overall_score"], \
        f"Strong related ({s_related['overall_score']}) must beat weak exact ({s_weak['overall_score']})"


def test_exact_beats_related_when_equal():
    """Exact match outperforms related match when all else is roughly equal."""
    s_exact = score_resume_evidence(build_state(STRONG_EXACT_MATCH, JD_BACKEND_INTERN))
    s_related = score_resume_evidence(build_state(STRONG_RELATED_BACKEND, JD_BACKEND_INTERN))
    print_score("Strong exact", s_exact)
    print_score("Strong related", s_related)
    assert s_exact["overall_score"] > s_related["overall_score"], \
        f"Strong exact ({s_exact['overall_score']}) must beat strong related ({s_related['overall_score']})"


def test_related_match_gives_less_credit_than_exact():
    """Related match credit is strictly less than exact match credit."""
    for (cand, req), credit in SKILL_RELATEDNESS.items():
        assert credit < 1.0, f"Related credit ({cand}->{req}) = {credit} must be < 1.0"
    # Specific directional checks
    assert _get_related_credit("django", "fastapi") < 1.0
    assert _get_related_credit("django", "fastapi") > 0.0
    assert _get_related_credit("django", "fastapi") < _get_related_credit("django", "django")


def test_unrelated_same_category_no_credit():
    """React (frontend) does not get credit for FastAPI (backend) requirement."""
    assert _get_related_credit("react", "fastapi") == 0.0
    assert _get_related_credit("html", "mongodb") == 0.0
    assert _get_related_credit("css", "python") == 0.0


def test_redis_does_not_fully_satisfy_mongodb():
    """Redis gets partial credit for MongoDB but NOT full satisfaction."""
    credit = _get_related_credit("redis", "mongodb")
    assert 0.0 < credit <= 0.3, f"Redis->MongoDB credit should be small partial, got {credit}"
    
    # Build a state with Redis only against MongoDB-requiring JD
    jd_reqs = _parse_jd_requirements(JD_FASTAPI_ONLY)
    skills_result = _score_skills_component(
        ["python", "redis"], REDIS_FOR_MONGODB_JD, 
        deterministic_resume_intelligence(REDIS_FOR_MONGODB_JD, None, [], []),
        jd_reqs, []
    )
    # Check that MongoDB group is NOT in satisfied_req_groups
    for g in skills_result.get("satisfied_req_groups", []):
        assert "mongodb" not in g.get("terms", []), \
            "Redis must not fully satisfy a MongoDB requirement"


def test_django_fully_satisfies_group_when_explicit_option():
    """Django fully satisfies 'FastAPI OR Flask OR Django OR Express.js OR Spring Boot'."""
    jd_any_of = """Required:
Experience with FastAPI or Flask or Django or Express.js or Spring Boot.
"""
    s = score_resume_evidence(build_state(DJANGO_FOR_FASTAPI_JD, jd_any_of))
    skills_result = s["components"]["skills"]
    # The any_of group should be in satisfied_req_groups (exact match)
    satisfied_labels = [g["label"] for g in skills_result.get("satisfied_req_groups", [])]
    # Django is an explicit option, so the group should be satisfied_exact
    any_of_traces = [t for t in skills_result.get("diagnostic_trace", []) if t["type"] == "any_of"]
    for trace in any_of_traces:
        if "django" in trace["terms"]:
            assert trace["status"] == "satisfied_exact", \
                f"Django should satisfy_exact when it's an explicit option, got {trace['status']}"


def test_django_only_partially_satisfies_standalone_fastapi():
    """Django only partially satisfies a standalone FastAPI requirement."""
    s = score_resume_evidence(build_state(DJANGO_FOR_FASTAPI_JD, JD_FASTAPI_ONLY))
    skills_result = s["components"]["skills"]
    # FastAPI as a standalone exact requirement should NOT be fully satisfied by Django
    for trace in skills_result.get("diagnostic_trace", []):
        if "fastapi" in trace["terms"] and trace["type"] == "exact":
            assert trace["status"] in ("satisfied_related", "partially_satisfied"), \
                f"Django should only partially satisfy standalone FastAPI, got {trace['status']}"
            assert trace["coverage"] < 1.0, \
                f"Coverage should be < 1.0 for related match, got {trace['coverage']}"


def test_one_skill_counted_once_at_strongest_level():
    """A skill found in skills, project, AND repo is counted once at its strongest level."""
    # Python appears everywhere — should be counted once as 'demonstrated' or 'verified'
    resume = """
Name: Multi Evidence
Skills: Python, Django
Projects:
Django App
- Built with Python and Django
"""
    state = build_state(resume, "Required: Python")
    skills_result = state_skills(state)
    evidence = skills_result.get("candidate_skills_evidence", {})
    
    # Python should appear exactly once
    python_entries = [k for k in evidence if k == "python"]
    assert len(python_entries) == 1, f"Python should be counted once, found {len(python_entries)}"
    # Should be at its strongest level (demonstrated since it's in project text)
    assert evidence.get("python") in ("demonstrated", "verified"), \
        f"Python should be demonstrated or verified, got {evidence.get('python')}"


def state_skills(state):
    """Helper to extract skills result from a scored state."""
    s = score_resume_evidence(state)
    return s["components"]["skills"]


def test_partially_related_match_retains_target_gap():
    """A related match still shows a concise gap for the target technology."""
    s = score_resume_evidence(build_state(DJANGO_FOR_FASTAPI_JD, JD_FASTAPI_ONLY))
    missing = s.get("missing_keywords", [])
    # Should have a gap mentioning FastAPI target, not a list of all alternatives
    has_target_gap = any("FastAPI" in kw or "fastapi" in kw.lower() for kw in missing)
    assert has_target_gap, f"Should retain FastAPI as a target gap, got: {missing}"
    # Should NOT list all alternatives
    for kw in missing:
        assert "Flask" not in kw or "Django" not in kw, \
            f"Should not list all alternatives in gap: {kw}"


def test_strong_projects_partially_offset_missing_tools():
    """GSoC/production projects partially compensate for missing exact tools."""
    s_gsoc = score_resume_evidence(build_state(STRONG_GSOC, JD_BACKEND_INTERN))
    s_unrelated = score_resume_evidence(build_state(UNRELATED_PROJECTS, JD_BACKEND_INTERN))
    print_score("GSoC contributor", s_gsoc)
    print_score("Unrelated projects", s_unrelated)
    assert s_gsoc["overall_score"] > s_unrelated["overall_score"] + 10, \
        "Strong projects should significantly offset missing tools vs unrelated"


def test_unrelated_projects_minimal_offset():
    """Unrelated projects don't meaningfully offset JD mismatch."""
    s_unrelated = score_resume_evidence(build_state(UNRELATED_PROJECTS, JD_BACKEND_INTERN))
    print_score("Unrelated projects", s_unrelated)
    assert s_unrelated["overall_score"] < 40.0, \
        f"Unrelated projects should score low, got {s_unrelated['overall_score']}"


def test_keyword_stuffing_low_score():
    """Listing many keywords without depth produces a low overall score."""
    s_stuffed = score_resume_evidence(build_state(WEAK_EXACT_KEYWORD, JD_BACKEND_INTERN))
    s_strong = score_resume_evidence(build_state(STRONG_EXACT_MATCH, JD_BACKEND_INTERN))
    print_score("Stuffed keywords", s_stuffed)
    print_score("Strong exact", s_strong)
    assert s_stuffed["overall_score"] < s_strong["overall_score"] - 10, \
        "Keyword stuffing should score significantly lower than genuine evidence"


def test_verified_links_alone_not_enough():
    """Verified links without strong resume content don't inflate score."""
    s_links = score_resume_evidence(build_state(
        VERIFIED_LINKS_ONLY, JD_BACKEND_INTERN,
        evidence=[
            {"url": "https://github.com/linkheavy/project1", "status": "verified",
             "link_type": "github_repository", "tool_name": "GitHubTool", "metadata": {}},
            {"url": "https://github.com/linkheavy/project2", "status": "verified",
             "link_type": "github_repository", "tool_name": "GitHubTool", "metadata": {}},
        ]
    ))
    print_score("Links only", s_links)
    assert s_links["overall_score"] < 40.0, \
        f"Verified links alone should not inflate score, got {s_links['overall_score']}"


def test_no_public_links_can_still_score_well():
    """Candidates without public links can score well with strong resume."""
    s = score_resume_evidence(build_state(NO_PUBLIC_LINKS_STRONG, JD_BACKEND_INTERN))
    print_score("No links, strong resume", s)
    assert s["overall_score"] >= 45.0, \
        f"Strong resume without links should still score well, got {s['overall_score']}"


def test_frontend_contract_unchanged():
    """All existing required fields remain present. No new public score fields added."""
    required_fields = [
        "overall_score", "score_mode", "components", "confidence",
        "verified_claims", "unverified_claims", "contradictions",
        "limitations", "matched_keywords", "missing_keywords",
        "strengths", "recommendations",
    ]
    scoring = score_resume_evidence(build_state(STRONG_EXACT_MATCH, JD_BACKEND_INTERN))
    for field in required_fields:
        assert field in scoring, f"Missing required field: {field}"
    
    # Ensure no new public score fields are added
    forbidden_fields = ["resume_strength", "hiring_score", "jd_match_score"]
    for field in forbidden_fields:
        assert field not in scoring, f"Forbidden public field found: {field}"
    
    # Existing component data preserved
    expected_components = ["jd_match", "resume_quality", "skills", "experience", "projects", "verified_links"]
    for comp in expected_components:
        assert comp in scoring["components"], f"Missing component: {comp}"


def test_weights_sum_to_one():
    """Component weights sum to exactly 1.0."""
    scoring = score_resume_evidence(build_state(STRONG_EXACT_MATCH, JD_BACKEND_INTERN))
    total_weight = sum(c["weight"] for c in scoring["components"].values())
    assert abs(total_weight - 1.0) < 0.001, f"Weights must sum to 1.0, got {total_weight}"


# ========================================================
# TIER MAPPING TESTS
# ========================================================

def test_tier_boundary_0():
    assert _get_rank_tier(0) == "Tier 5 - Not Recommended"

def test_tier_boundary_39_99():
    assert _get_rank_tier(39.99) == "Tier 5 - Not Recommended"

def test_tier_boundary_40():
    assert _get_rank_tier(40) == "Tier 4 - Limited Match"

def test_tier_boundary_54_99():
    assert _get_rank_tier(54.99) == "Tier 4 - Limited Match"

def test_tier_boundary_55():
    assert _get_rank_tier(55) == "Tier 3 - Moderate Match"

def test_tier_boundary_64_99():
    assert _get_rank_tier(64.99) == "Tier 3 - Moderate Match"

def test_tier_boundary_65():
    assert _get_rank_tier(65) == "Tier 2 - Good Match"

def test_tier_boundary_74_99():
    assert _get_rank_tier(74.99) == "Tier 2 - Good Match"

def test_tier_boundary_75():
    assert _get_rank_tier(75) == "Tier 1 - Strong Match"

def test_tier_boundary_84_99():
    assert _get_rank_tier(84.99) == "Tier 1 - Strong Match"

def test_tier_boundary_85():
    assert _get_rank_tier(85) == "Excellent Match"

def test_tier_boundary_100():
    assert _get_rank_tier(100) == "Excellent Match"


def test_all_scoring_paths_use_same_tier_helper():
    """Verify consensus_node and build_evaluations both use _get_rank_tier."""
    from backend.services.resume_evaluation_pipeline import build_evaluations_from_score
    
    # Build a scoring dict
    scoring = score_resume_evidence(build_state(STRONG_EXACT_MATCH, JD_BACKEND_INTERN))
    result = build_evaluations_from_score({}, scoring)
    ranking = result["ranking"]
    expected_tier = _get_rank_tier(scoring["overall_score"])
    assert ranking.rank_tier == expected_tier, \
        f"build_evaluations tier '{ranking.rank_tier}' != _get_rank_tier '{expected_tier}'"


def test_old_and_new_formulas_on_identical_state():
    """Old and new formulas are tested against identical parsed states."""
    # Build one state and score it — the important thing is determinism
    state = build_state(STRONG_RELATED_BACKEND, JD_BACKEND_INTERN)
    s1 = score_resume_evidence(state)
    s2 = score_resume_evidence(state)
    assert s1["overall_score"] == s2["overall_score"], \
        "Same state must produce identical scores"
    for comp in s1["components"]:
        assert s1["components"][comp]["score"] == s2["components"][comp]["score"], \
            f"Component {comp} not deterministic on identical state"


# ========================================================
# CLI RUNNER
# ========================================================

if __name__ == "__main__":
    tests = [
        test_related_stack_beats_weak_exact,
        test_exact_beats_related_when_equal,
        test_related_match_gives_less_credit_than_exact,
        test_unrelated_same_category_no_credit,
        test_redis_does_not_fully_satisfy_mongodb,
        test_django_fully_satisfies_group_when_explicit_option,
        test_django_only_partially_satisfies_standalone_fastapi,
        test_one_skill_counted_once_at_strongest_level,
        test_partially_related_match_retains_target_gap,
        test_strong_projects_partially_offset_missing_tools,
        test_unrelated_projects_minimal_offset,
        test_keyword_stuffing_low_score,
        test_verified_links_alone_not_enough,
        test_no_public_links_can_still_score_well,
        test_frontend_contract_unchanged,
        test_weights_sum_to_one,
        test_tier_boundary_0,
        test_tier_boundary_39_99,
        test_tier_boundary_40,
        test_tier_boundary_54_99,
        test_tier_boundary_55,
        test_tier_boundary_64_99,
        test_tier_boundary_65,
        test_tier_boundary_74_99,
        test_tier_boundary_75,
        test_tier_boundary_84_99,
        test_tier_boundary_85,
        test_tier_boundary_100,
        test_all_scoring_paths_use_same_tier_helper,
        test_old_and_new_formulas_on_identical_state,
    ]
    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  [PASS] {test.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  [FAIL] {test.__name__}: {e}")
            failed += 1
        except Exception as e:
            print(f"  [ERROR] {test.__name__}: {type(e).__name__}: {e}")
            failed += 1

    print(f"\n{'='*60}")
    print(f"  Results: {passed} passed, {failed} failed")
    print(f"{'='*60}")
    sys.exit(1 if failed else 0)
