import pytest
from backend.services.resume_evaluation_pipeline import (
    extract_resume_links,
    _score_skills_component,
    _score_experience_component,
    _score_projects_component,
)

def test_deterministic_links_survive():
    text = "GitHub: MrImmortal09\nLinkedIn: linkedin.com/in/om-swami-123"
    # LLM misses them
    links = extract_resume_links(text, {}, None)
    
    assert any("github.com/MrImmortal09" in l["normalized_url"] for l in links)
    assert any("linkedin.com/in/om-swami-123" in l["normalized_url"] for l in links)

def test_duplicate_links_count_once():
    text = "https://github.com/MrImmortal09"
    pdf = {"extracted_urls": ["https://github.com/MrImmortal09"]}
    
    class DummyCandidate:
        github_url = "https://github.com/MrImmortal09"
        linkedin_url = None
        portfolio_url = None
        extra_urls = []
        
    links = extract_resume_links(text, pdf, DummyCandidate())
    # Should only be one link
    assert len(links) == 1
    # Ranked source should be pdf_annotation (4) > visible (3) > LLM (1)
    assert links[0]["source"] == "pdf_annotation"

def test_skill_fallback_from_raw_text():
    # If Python is not in structured skills, but in raw text, it should be extracted as mentioned
    resume_skills = []
    text = "I know python, fastapi, and mongodb"
    intelligence = {"projects": [], "experience": []}
    jd_reqs = {}
    evidence = []
    
    res = _score_skills_component(resume_skills, text, intelligence, jd_reqs, evidence)
    ev = res["candidate_skills_evidence"]
    assert ev.get("python") == "mentioned"
    assert ev.get("fastapi") == "mentioned"

def test_skill_upgraded_to_demonstrated():
    # If a skill is in raw text AND in a project, it becomes demonstrated
    resume_skills = []
    text = "I know python"
    intelligence = {
        "projects": [{"name": "P1", "description": "built with python", "technologies": ["python"]}],
        "experience": []
    }
    jd_reqs = {}
    evidence = []
    
    res = _score_skills_component(resume_skills, text, intelligence, jd_reqs, evidence)
    ev = res["candidate_skills_evidence"]
    assert ev.get("python") == "demonstrated"

def test_technical_entry_consistency():
    entry = {
        "name": "Fedimint",
        "description": "Open source contributor. Built APIs and databases using Python and Docker.",
        "technologies": ["Python", "Docker"]
    }
    jd_reqs = {}
    
    # If in projects:
    intelligence_proj = {"projects": [entry], "experience": []}
    proj_res = _score_projects_component(intelligence_proj, jd_reqs, [])
    # Wait, open source is moved to experience automatically by _normalize_entry_type
    assert len(proj_res["scored_projects"]) == 0
    
    # Let's check experience
    exp_res = _score_experience_component(None, intelligence_proj, jd_reqs)
    # Open source entry is scored here
    assert exp_res["details"]["entry_count"] == 1
    
    # If in experience:
    intelligence_exp = {"projects": [], "experience": [entry]}
    exp_res_2 = _score_experience_component(None, intelligence_exp, jd_reqs)
    
    # The score should be identical because it's evaluated by the same common helper
    assert exp_res["score"] == exp_res_2["score"]
