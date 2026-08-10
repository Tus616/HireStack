"""
Test scoring differentiation with three synthetic resumes against one JD.

Usage:
    python -m pytest tests/test_scoring_differentiation.py -v
    # or
    python tests/test_scoring_differentiation.py
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.services.resume_evaluation_pipeline import (
    score_resume_evidence,
    classify_links,
    deterministic_resume_intelligence,
    extract_resume_links,
)

# ========================================================
# SYNTHETIC JD
# ========================================================

JOB_DESCRIPTION = """
Senior Full-Stack Engineer — FinTech Platform

About the Role:
We are looking for a Senior Full-Stack Engineer with 5+ years of experience
to join our growing FinTech platform team. You will be responsible for
building scalable microservices, designing cloud-native architectures, and
mentoring junior engineers.

Requirements:
- 5+ years of professional software development experience
- Strong proficiency in Python and JavaScript/TypeScript
- Experience with React and Node.js for frontend and backend
- PostgreSQL or MongoDB database design and optimization
- Docker, Kubernetes, and CI/CD pipelines
- AWS or GCP cloud services
- REST API design and GraphQL
- Experience with microservices architecture

Preferred:
- Experience with FastAPI or Django
- Familiarity with Kafka or RabbitMQ message queues
- Redis caching layer experience
- Terraform or infrastructure-as-code
- Experience leading a team of 3+ engineers
- FinTech or payments domain knowledge

Responsibilities:
- Architect and develop backend microservices handling 10000+ TPS
- Design and implement responsive frontend applications
- Conduct code reviews and mentor junior developers
- Collaborate with product managers to define technical requirements
- Maintain and improve CI/CD pipelines
- Write unit and integration tests with >80% coverage
"""

# ========================================================
# STRONG RESUME
# ========================================================

STRONG_RESUME = """
Arjun Mehta
Email: arjun.mehta@email.com | Phone: +91-9876543210
GitHub: https://github.com/arjunmehta | LinkedIn: https://linkedin.com/in/arjunmehta
Portfolio: https://arjunmehta.dev

SUMMARY
Senior Full-Stack Engineer with 7 years of experience building scalable
distributed systems in FinTech and payments domains. Led teams of 5+
engineers. Deep expertise in Python, TypeScript, React, and cloud-native
architectures on AWS and GCP.

SKILLS
Python, TypeScript, JavaScript, React, Node.js, FastAPI, Django,
PostgreSQL, MongoDB, Redis, Docker, Kubernetes, Terraform, AWS, GCP,
Kafka, GraphQL, REST API, CI/CD, GitHub Actions, Microservices

EXPERIENCE

Senior Software Engineer — PayTech Solutions (Jan 2021 - Present)
- Architected and deployed a microservices platform handling 15,000+ TPS
  using Python/FastAPI, PostgreSQL, and Redis on AWS EKS
- Led a team of 6 engineers; conducted 200+ code reviews over 2 years
- Designed a real-time payment reconciliation system reducing errors by 40%
- Implemented CI/CD pipelines with GitHub Actions achieving 92% test coverage
- Integrated Kafka event streaming for async transaction processing
- Managed Terraform infrastructure-as-code for 30+ AWS services

Full-Stack Developer — FinServe Inc. (Jun 2018 - Dec 2020)
- Built React + Node.js customer dashboard serving 50,000 active users
- Designed GraphQL APIs replacing legacy REST endpoints, reducing payload by 60%
- Optimized PostgreSQL queries improving response time from 800ms to 120ms
- Deployed containerized services using Docker and Kubernetes on GCP
- Mentored 3 junior developers on TypeScript best practices

Software Developer — TechStartup Labs (Jul 2016 - May 2018)
- Developed Django backend with REST APIs for a B2B SaaS analytics platform
- Implemented MongoDB aggregation pipelines for real-time reporting dashboards
- Built automated testing suite with pytest achieving 85% code coverage

PROJECTS

PayFlow — Real-time Payment Processing Engine
- Microservices architecture using FastAPI, Kafka, PostgreSQL, and Redis
- Handles 10,000+ concurrent transactions with sub-100ms latency
- Deployed on AWS EKS with Terraform, monitored via Prometheus and Grafana
- GitHub: https://github.com/arjunmehta/payflow

CloudDash — FinTech Analytics Dashboard
- React + TypeScript frontend with GraphQL API backend on Node.js
- Real-time data visualization for 20,000+ daily active users
- Deployed on Vercel with PostgreSQL on AWS RDS
- Demo: https://clouddash.arjunmehta.dev

EDUCATION
B.Tech in Computer Science — IIT Delhi (2012-2016) — GPA 8.9/10

CERTIFICATIONS
- AWS Solutions Architect Professional
- Kubernetes Certified Administrator (CKA)
- Google Cloud Professional Cloud Architect
"""

# ========================================================
# AVERAGE RESUME
# ========================================================

AVERAGE_RESUME = """
Priya Sharma
Email: priya.sharma@gmail.com | Phone: +91-8765432109

SUMMARY
Software developer with 2 years of experience in web development.
Familiar with Python and JavaScript.

SKILLS
Python, JavaScript, HTML, CSS, React, MySQL, Git, VS Code

EXPERIENCE

Junior Developer — WebDev Solutions (Mar 2022 - Present)
- Worked on frontend features using React and CSS
- Assisted in building REST APIs with Flask
- Participated in daily standups and sprint planning
- Helped with bug fixes and testing

Intern — InfoTech Services (Jun 2021 - Feb 2022)
- Assisted in maintaining company website using HTML and JavaScript
- Worked on data entry scripts using Python
- Helped with database queries in MySQL

PROJECTS

Personal Blog Website
- Built with React and basic CSS styling
- Deployed on Netlify

Task Manager App
- Python Flask backend with MySQL database
- Basic CRUD operations and user authentication

EDUCATION
B.Tech in Information Technology — VIT Vellore (2017-2021)

CERTIFICATIONS
- Udemy Python Bootcamp Certificate
"""

# ========================================================
# POOR RESUME
# ========================================================

POOR_RESUME = """
Rahul K
rahulk123@yahoo.com

Skills: MS Word, MS Excel, MS PowerPoint, Tally, Basic Computer, Typing

Experience:
I have some experience in computers. I worked on various projects during
college. I am responsible for managing files and data entry. I have good
knowledge of basic computer operations and office work.

Data Entry Operator — QuickJobs (2023 - Present)
Duties include managing spreadsheets and entering data.

Projects:
College Project - Made a calculator in C language
Group Project - Presentation on cloud computing

Education:
BCA from Indira Gandhi University (2020-2023)
"""


# ========================================================
# TEST HELPERS
# ========================================================

def build_state(resume_text: str, jd_text: str) -> dict:
    """Build a minimal evaluation state from resume text and JD."""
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


def print_scoring(label: str, scoring: dict):
    """Pretty-print scoring results."""
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}")
    print(f"  Overall Score : {scoring['overall_score']}")
    print(f"  Score Mode    : {scoring['score_mode']}")
    print(f"  Confidence    : {scoring['confidence']}")
    print(f"  Components:")
    for name, comp in scoring["components"].items():
        print(f"    {name:20s} = {comp['score']:6.1f}  (weight {comp['weight']})")
    print(f"  Matched Keywords: {scoring['matched_keywords'][:10]}")
    print(f"  Missing Keywords: {scoring['missing_keywords'][:10]}")
    if scoring.get("limitations"):
        print(f"  Limitations: {scoring['limitations']}")


# ========================================================
# TESTS
# ========================================================

def test_strong_scores_higher_than_average():
    """Strong resume must score clearly higher than average."""
    strong = score_resume_evidence(build_state(STRONG_RESUME, JOB_DESCRIPTION))
    average = score_resume_evidence(build_state(AVERAGE_RESUME, JOB_DESCRIPTION))
    gap = strong["overall_score"] - average["overall_score"]
    print_scoring("STRONG RESUME", strong)
    print_scoring("AVERAGE RESUME", average)
    print(f"\n  Strong - Average gap: {gap:.1f}")
    assert gap >= 10, f"Expected gap >= 10, got {gap:.1f}"


def test_average_scores_higher_than_poor():
    """Average resume must score clearly higher than poor."""
    average = score_resume_evidence(build_state(AVERAGE_RESUME, JOB_DESCRIPTION))
    poor = score_resume_evidence(build_state(POOR_RESUME, JOB_DESCRIPTION))
    gap = average["overall_score"] - poor["overall_score"]
    print_scoring("AVERAGE RESUME", average)
    print_scoring("POOR RESUME", poor)
    print(f"\n  Average - Poor gap: {gap:.1f}")
    assert gap >= 5, f"Expected gap >= 5, got {gap:.1f}"


def test_all_three_separated():
    """All three resumes must be meaningfully separated."""
    strong = score_resume_evidence(build_state(STRONG_RESUME, JOB_DESCRIPTION))
    average = score_resume_evidence(build_state(AVERAGE_RESUME, JOB_DESCRIPTION))
    poor = score_resume_evidence(build_state(POOR_RESUME, JOB_DESCRIPTION))
    print_scoring("STRONG RESUME", strong)
    print_scoring("AVERAGE RESUME", average)
    print_scoring("POOR RESUME", poor)
    print(f"\n  Strong={strong['overall_score']}, Average={average['overall_score']}, Poor={poor['overall_score']}")
    assert strong["overall_score"] > average["overall_score"] > poor["overall_score"], \
        "Scores must be strictly ordered: strong > average > poor"
    assert strong["overall_score"] - poor["overall_score"] >= 20, \
        f"Strong-Poor gap must be >= 20, got {strong['overall_score'] - poor['overall_score']:.1f}"


def test_deterministic():
    """Same input must produce same output across runs."""
    s1 = score_resume_evidence(build_state(STRONG_RESUME, JOB_DESCRIPTION))
    s2 = score_resume_evidence(build_state(STRONG_RESUME, JOB_DESCRIPTION))
    assert s1["overall_score"] == s2["overall_score"], "Scores must be deterministic"
    for comp_name in s1["components"]:
        assert s1["components"][comp_name]["score"] == s2["components"][comp_name]["score"], \
            f"Component {comp_name} not deterministic"


def test_different_jd_changes_score():
    """Same resume with a different JD must produce a different relevance score."""
    alt_jd = """
    Graphic Designer — Creative Agency
    We need a senior graphic designer with 5+ years of experience in
    Adobe Photoshop, Illustrator, InDesign, Figma, and UI/UX design.
    Experience with branding, print design, and motion graphics required.
    """
    s1 = score_resume_evidence(build_state(STRONG_RESUME, JOB_DESCRIPTION))
    s2 = score_resume_evidence(build_state(STRONG_RESUME, alt_jd))
    print(f"\n  Strong vs FinTech JD: {s1['overall_score']}")
    print(f"  Strong vs Design JD: {s2['overall_score']}")
    assert s1["overall_score"] != s2["overall_score"], \
        "Same resume must score differently against different JDs"


def test_scores_in_range():
    """All scores must be in [0, 100] and weights must sum to 1.0."""
    for resume in [STRONG_RESUME, AVERAGE_RESUME, POOR_RESUME]:
        scoring = score_resume_evidence(build_state(resume, JOB_DESCRIPTION))
        assert 0 <= scoring["overall_score"] <= 100
        assert 0 <= scoring["confidence"] <= 1
        total_weight = sum(c["weight"] for c in scoring["components"].values())
        assert abs(total_weight - 1.0) < 0.001, f"Weights must sum to 1.0, got {total_weight}"
        for name, comp in scoring["components"].items():
            assert 0 <= comp["score"] <= 100, f"{name} score {comp['score']} out of range"


def test_no_removed_fields():
    """All required response fields must be present."""
    required_fields = [
        "overall_score", "score_mode", "components", "confidence",
        "verified_claims", "unverified_claims", "contradictions",
        "limitations", "matched_keywords", "missing_keywords",
    ]
    scoring = score_resume_evidence(build_state(STRONG_RESUME, JOB_DESCRIPTION))
    for field in required_fields:
        assert field in scoring, f"Missing required field: {field}"


# ========================================================
# CLI RUNNER
# ========================================================

if __name__ == "__main__":
    tests = [
        test_all_three_separated,
        test_strong_scores_higher_than_average,
        test_average_scores_higher_than_poor,
        test_deterministic,
        test_different_jd_changes_score,
        test_scores_in_range,
        test_no_removed_fields,
    ]
    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            print(f"\n  [PASS] {test.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"\n  [FAIL] {test.__name__}: {e}")
            failed += 1
        except Exception as e:
            print(f"\n  [ERROR] {test.__name__}: {e}")
            failed += 1

    print(f"\n\n{'='*60}")
    print(f"  Results: {passed} passed, {failed} failed")
    print(f"{'='*60}")
    sys.exit(1 if failed else 0)
