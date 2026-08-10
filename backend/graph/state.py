from typing import TypedDict, List, Dict, Any, Optional
from backend.models import (
    Candidate, 
    Job, 
    Evidence, 
    TechnicalEvaluation, 
    VerificationEvaluation, 
    JobMatchEvaluation, 
    Ranking
)

class GraphState(TypedDict):
    """
    TypedDict representing the shared workflow state.
    Strictly holds models and execution metadata.
    """
    # Inputs
    candidate_id: Optional[str]
    job_id: Optional[str]
    job_description: Optional[str]
    raw_resume_text: Optional[str]
    pdf_result: Optional[Dict[str, Any]]
    
    # Structured representations
    candidate: Optional[Candidate]
    job: Optional[Job]
    extracted_links: List[Dict[str, Any]]
    classified_links: List[Dict[str, Any]]
    resume_intelligence: Optional[Dict[str, Any]]
    verification_tasks: List[Dict[str, Any]]
    tool_results: List[Dict[str, Any]]
    tool_evidence: List[Dict[str, Any]]
    scoring: Optional[Dict[str, Any]]
    score_mode: Optional[str]
    fallback_reason: Optional[str]
    fallback_used: Optional[bool]
    provider_used: Optional[str]
    report: Optional[Dict[str, Any]]
    google_doc_status: Optional[Dict[str, Any]]
    email_status: Optional[Dict[str, Any]]
    
    # Gathered and verified items
    evidence: Optional[List[Evidence]]
    
    # Evaluation outputs (populated by the parallel evaluator nodes)
    technical_evaluation: Optional[TechnicalEvaluation]
    verification_evaluation: Optional[VerificationEvaluation]
    job_match_evaluation: Optional[JobMatchEvaluation]
    
    # Consensus output
    ranking: Optional[Ranking]
    report_url: Optional[str]
    
    # Chat conversation history for query endpoints
    chat_history: List[Dict[str, str]]
    
    # Routing controller states
    next_action: str
    errors: List[str]
