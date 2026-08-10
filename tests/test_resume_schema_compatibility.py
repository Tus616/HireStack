import pytest
from backend.services.resume_evaluation_pipeline import (
    _get_field_value,
    _collect_entry_text,
    _resolve_entry_dates,
    _score_resume_quality_component,
    _evaluate_technical_entry
)
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class MockEntry(BaseModel):
    name: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    impact: Optional[str] = None
    dates: Optional[str] = None
    technologies: Optional[List[str]] = None

def test_get_field_value_dict_vs_pydantic():
    d = {"name": "Test Project", "impact": "Did some things"}
    p = MockEntry(name="Test Project", impact="Did some things")
    
    assert _get_field_value(d, ["title", "name"]) == "Test Project"
    assert _get_field_value(p, ["title", "name"]) == "Test Project"

def test_collect_entry_text_deduplication_and_merging():
    d = {
        "name": "Project A",
        "description": "Developed a backend. Developed a backend.",
        "impact": "Saved 10k."
    }
    text = _collect_entry_text(d)
    assert "developed a backend" in text
    assert text.count("developed a backend") == 1
    assert "saved 10k." in text

def test_resolve_entry_dates():
    assert _resolve_entry_dates({"timeline": "Jan 2024 - Jun 2024"}) == pytest.approx(5.0, 0.5)
    assert _resolve_entry_dates({"dates": "6 months"}) == 6.0
    assert _resolve_entry_dates({"period": ["3 months", "2 months"]}) == 5.0
    assert _resolve_entry_dates({}) == 0.0

def test_resume_quality_metrics_vs_years():
    intelligence_year = {"resume_text": "I worked here in 2024."}
    score_year = _score_resume_quality_component(None, intelligence_year)["score"]
    
    intelligence_metric = {"resume_text": "I worked here and improved accuracy by 50%."}
    score_metric = _score_resume_quality_component(None, intelligence_metric)["score"]
    
    assert score_metric > score_year

def test_resume_quality_action_verbs_alone():
    intelligence_verbs = {"resume_text": "led architected engineered developed."}
    score = _score_resume_quality_component(None, intelligence_verbs)["score"]
    assert score <= 10.0

def test_resume_quality_contact_privacy():
    cand1 = {
        "contact": {"name": "John Doe", "email": "j@doe.com", "phone": "123", "urls": "github.com", "address": "123 Main St, Springfield"}
    }
    cand2 = {
        "contact": {"name": "John Doe", "email": "j@doe.com"}
    }
    
    score1 = _score_resume_quality_component(cand1, {})["score"]
    score2 = _score_resume_quality_component(cand2, {})["score"]
    
    assert score1 >= score2
    assert score2 == 15.0

def test_technical_eval_impact_is_not_dropped():
    entry = {
        "name": "Project",
        "description": "A simple project",
        "impact": "Deployed API using Docker",
        "technologies": ["Python"]
    }
    jd_reqs = {"required_groups": [{"terms": ["python", "docker"]}]}
    eval_res = _evaluate_technical_entry(entry, jd_reqs, [])
    
    assert eval_res["technical_quality"] >= 35.0
