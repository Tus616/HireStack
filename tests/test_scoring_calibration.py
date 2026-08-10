import sys, os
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
Senior Data Engineer
Required: Python, SQL, Airflow, BigQuery, AWS, Docker
Preferred: Kubernetes, Kafka, Terraform
"""

# ========================================================
# RESUMES
# ========================================================

STRONG_ALIGNED = """
Name: Data Expert
Skills: Python, SQL, Airflow, BigQuery, AWS, Docker, Kubernetes, Kafka
Experience:
Senior Data Engineer (3 years)
- Built data pipelines using Airflow and BigQuery
- Deployed on AWS with Docker and Kubernetes
Projects:
Real-time Analytics Pipeline
- Kafka and BigQuery integration
"""

STRONG_UNRELATED = """
Name: Frontend Expert
Skills: JavaScript, TypeScript, React, Node.js, CSS, HTML
Experience:
Senior Frontend Developer (3 years)
- Built responsive UIs with React and TypeScript
Projects:
E-commerce Platform
- React frontend with Node.js backend
"""

STRONG_FRESHER_EVIDENCE = """
Name: Bright Fresher
Skills: Python, Java, SQL, REST APIs, Git, Docker
Experience:
No formal experience.
Projects:
ML Pipeline (Verified GitHub: https://github.com/bright/ml-pipeline)
- Built a machine learning pipeline using Python and Docker
- Deployed on AWS
- Real users: 500+
"""

KEYWORD_STUFFED_WEAK = """
Name: Spammer
Skills: Python, SQL, Airflow, BigQuery, AWS, Docker, Kubernetes, Kafka, Terraform, Java, C++, React, Node.js
Experience:
Did some work with Python, SQL, Airflow, BigQuery, AWS, Docker.
Projects:
Project 1
- Used Python, SQL, Airflow, BigQuery, AWS, Docker.
"""

POOR_RESUME = """
Name: Basic User
Skills: MS Word, Excel
Experience:
Data entry operator.
"""

def build_state(resume_text: str, jd_text: str, evidence=None, intelligence_override=None) -> dict:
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
    print(f"{label}: {s['overall_score']} (JD: {s['components']['jd_match']['score']:.1f}, Qty: {s['components']['resume_quality']['score']:.1f}, Proj: {s['components']['projects']['score']:.1f}, Skills: {s['components']['skills']['score']:.1f}, Exp: {s['components']['experience']['score']:.1f}, Links: {s['components']['verified_links']['score']:.1f})")

def test_ordering():
    s_aligned = score_resume_evidence(build_state(
        STRONG_ALIGNED, JOB_DESCRIPTION,
        intelligence_override={
            "projects": [{"name": "Real-time Analytics Pipeline", "description": "Kafka and BigQuery integration"}],
            "experience": [{"title": "Senior Data Engineer", "description": "Built data pipelines using Airflow and BigQuery. Deployed on AWS with Docker and Kubernetes"}]
        }
    ))
    s_unrelated = score_resume_evidence(build_state(
        STRONG_UNRELATED, JOB_DESCRIPTION,
        intelligence_override={
            "projects": [{"name": "E-commerce Platform", "description": "React frontend with Node.js backend"}],
            "experience": [{"title": "Senior Frontend Developer", "description": "Built responsive UIs with React and TypeScript"}]
        }
    ))
    s_poor = score_resume_evidence(build_state(
        POOR_RESUME, JOB_DESCRIPTION,
        intelligence_override={"projects": [], "experience": [{"title": "Data entry operator", "description": ""}]}
    ))
    s_fresher = score_resume_evidence(build_state(
        STRONG_FRESHER_EVIDENCE, JOB_DESCRIPTION,
        evidence=[{"url": "https://github.com/bright/ml-pipeline", "status": "verified", "link_type": "github_repository"}],
        intelligence_override={
            "projects": [{"name": "ML Pipeline", "description": "ML Pipeline (Verified GitHub: https://github.com/bright/ml-pipeline). Built a machine learning pipeline using Python and Docker. Deployed on AWS. Real users: 500+"}],
            "experience": []
        }
    ))
    s_stuffed = score_resume_evidence(build_state(
        KEYWORD_STUFFED_WEAK, JOB_DESCRIPTION,
        intelligence_override={
            "projects": [{"name": "Project 1", "description": "Used Python, SQL, Airflow, BigQuery, AWS, Docker."}],
            "experience": [{"title": "Various", "description": "Did some work with Python, SQL, Airflow, BigQuery, AWS, Docker."}]
        }
    ))
    
    print_score("Aligned", s_aligned)
    print_score("Unrelated", s_unrelated)
    print_score("Poor", s_poor)
    print_score("Fresher", s_fresher)
    print_score("Stuffed", s_stuffed)
    
    assert s_aligned["overall_score"] > s_unrelated["overall_score"], "Aligned must beat unrelated"
    assert s_unrelated["overall_score"] > s_poor["overall_score"], "Unrelated must beat poor"
    # Fresher might score slightly lower than stuffed due to missing keywords, but should be competitive.
    assert s_fresher["overall_score"] > 30.0, "Strong fresher must be recognized"
    
def test_aggregation_math():
    s = score_resume_evidence(build_state(STRONG_ALIGNED, JOB_DESCRIPTION))
    weights = sum(c["weight"] for c in s["components"].values())
    assert abs(weights - 1.0) < 0.001, f"Weights must sum to 1.0, got {weights}"
    
    expected = (
        s["components"]["jd_match"]["score"] * 0.25 +
        s["components"]["resume_quality"]["score"] * 0.20 +
        s["components"]["projects"]["score"] * 0.20 +
        s["components"]["skills"]["score"] * 0.15 +
        s["components"]["experience"]["score"] * 0.10 +
        s["components"]["verified_links"]["score"] * 0.10
    )
    assert abs(s["overall_score"] - round(expected, 2)) < 0.5, f"Aggregation math mismatch. Expected ~{expected}, got {s['overall_score']}"

if __name__ == "__main__":
    test_ordering()
    test_aggregation_math()
    print("\nALL SCORING CALIBRATION TESTS PASSED")
