import logging
from typing import Dict, Any, List
from langgraph.graph import StateGraph, END
from backend.graph.state import GraphState
from backend.config import settings
from backend.models import (
    Candidate, 
    Job, 
    Evidence, 
    TechnicalEvaluation, 
    VerificationEvaluation, 
    JobMatchEvaluation, 
    Ranking
)
from backend.services.llm import LLMService
from backend.services.resume_evaluation_pipeline import (
    build_evaluations_from_score,
    classify_links,
    create_tool_tasks,
    deterministic_resume_intelligence,
    extract_resume_links,
    render_report_summary,
    run_tool_tasks,
    score_resume_evidence,
    _get_rank_tier,
)
from backend.prompts import (
    SUPERVISOR_PROMPT,
    PARSER_PROMPT,
    INTELLIGENCE_PROMPT,
    TOOL_ROUTER_PROMPT,
    EVIDENCE_BUILDER_PROMPT,
    TECHNICAL_EVALUATOR_PROMPT,
    VERIFICATION_EVALUATOR_PROMPT,
    JOB_MATCH_EVALUATOR_PROMPT,
    RECRUITER_CHAT_PROMPT
)

# Import our independent tools for registry/execution details
from backend.tools import (
    GitHubTool, DriveTool, WebsiteTool, YouTubeTool,
    SearchTool, PDFTool, OCRTool, CertificateTool,
    GoogleDocsTool, EmailTool
)

logger = logging.getLogger(__name__)

# ========================================================
# GRAPH NODES IMPLEMENTATION

import time
from functools import wraps

def with_workflow_logging(node_name: str):
    def decorator(func):
        @wraps(func)
        async def wrapper(state: GraphState) -> Dict[str, Any]:
            logger.info("[WORKFLOW] Node started: node=%s", node_name)
            start_time = time.time()
            try:
                result = await func(state)
                duration_ms = int((time.time() - start_time) * 1000)
                logger.info("[WORKFLOW] Node completed: node=%s duration_ms=%s", node_name, duration_ms)
                return result
            except Exception as e:
                logger.exception("[WORKFLOW] Node failed: node=%s exception=%s", node_name, type(e).__name__)
                raise
        return wrapper
    return decorator

# ========================================================


@with_workflow_logging("supervisor")
async def supervisor_node(state: GraphState) -> Dict[str, Any]:
    """
    Supervisor Node: Controls workflow transitions dynamically using an LLM.
    """
    logger.info("[PIPELINE] Supervisor evaluating deterministic route.")
    if not state.get("candidate") and not state.get("resume_intelligence"):
        return {"next_action": "parse"}
    if not state.get("resume_intelligence"):
        return {"next_action": "resume_intelligence"}
    if not state.get("classified_links"):
        return {"next_action": "classify_links"}
    if not state.get("verification_tasks"):
        return {"next_action": "tool_router"}
    if state.get("evidence") is None:
        return {"next_action": "evidence_builder"}
    if not (state.get("technical_evaluation") and state.get("verification_evaluation") and state.get("job_match_evaluation")):
        return {"next_action": "evaluate"}
    if not state.get("ranking"):
        return {"next_action": "consensus"}
    if not state.get("report"):
        return {"next_action": "report_generator"}
    if state.get("email_status") is None:
        return {"next_action": "email_sender"}
    return {"next_action": "__end__"}


@with_workflow_logging("resume_parser")
async def resume_parser_node(state: GraphState) -> Dict[str, Any]:
    """
    Resume Parser Node: Extracts structured candidate details from raw text.
    """
    logger.info("Resume Parser Node: Parsing resume text...")
    
    try:
        prompt = PARSER_PROMPT + "\n\nResume Text:\n" + state.get("raw_resume_text", "")
        candidate = await LLMService.generate_structured(prompt, response_model=Candidate)
        links = extract_resume_links(state.get("raw_resume_text") or "", state.get("pdf_result") or {}, candidate)
        return {"candidate": candidate, "extracted_links": links, "next_action": "resume_intelligence"}
    except Exception as e:
        logger.error(f"Failed to parse resume: {e}")
        links = extract_resume_links(state.get("raw_resume_text") or "", state.get("pdf_result") or {}, None)
        return {
            "candidate": None,
            "extracted_links": links,
            "fallback_used": True,
            "fallback_reason": f"Resume parser failed: {type(e).__name__}",
            "next_action": "resume_intelligence",
            "errors": state.get("errors", []) + [f"Parse error: {e}"],
        }


@with_workflow_logging("resume_intelligence")
async def resume_intelligence_node(state: GraphState) -> Dict[str, Any]:
    """
    Resume Intelligence Node: Analyzes resume text to discover entities and targets.
    """
    logger.info("[PIPELINE] Resume intelligence extraction started.")
    links = state.get("extracted_links") or extract_resume_links(state.get("raw_resume_text") or "", state.get("pdf_result") or {}, state.get("candidate"))
    classified = classify_links(links)
    intelligence = deterministic_resume_intelligence(
        state.get("raw_resume_text") or "",
        state.get("candidate"),
        classified,
        state.get("errors") or [],
    )
    logger.info("[LINKS] %d unique links found.", len(classified))
    return {
        "extracted_links": links,
        "classified_links": classified,
        "resume_intelligence": intelligence,
        "next_action": "classify_links",
    }


@with_workflow_logging("classify_links")
async def classify_links_node(state: GraphState) -> Dict[str, Any]:
    logger.info("[LINKS] Classifying resume links.")
    classified = classify_links(state.get("extracted_links") or [])
    counts: Dict[str, int] = {}
    for link in classified:
        key = link.get("link_type", "unknown")
        counts[key] = counts.get(key, 0) + 1
    logger.info("[LINKS] classified counts=%s", counts)
    intelligence = dict(state.get("resume_intelligence") or {})
    intelligence["links"] = classified
    intelligence["coding_profiles"] = [link for link in classified if link.get("link_type") == "coding_profile"]
    return {"classified_links": classified, "resume_intelligence": intelligence, "next_action": "tool_router"}


@with_workflow_logging("tool_router")
async def tool_router_node(state: GraphState) -> Dict[str, Any]:
    """
    Tool Router Node: Decides which independent tools are required to verify the profile.
    Only routing decisions are made here; it triggers the actual tool execution.
    """
    logger.info("[TOOLS] Routing classified links to verification tools.")
    tasks = create_tool_tasks(state.get("classified_links") or [])
    return {"verification_tasks": tasks, "next_action": "evidence_builder", "errors": state.get("errors") or []}


@with_workflow_logging("evidence_builder")
async def evidence_builder_node(state: GraphState) -> Dict[str, Any]:
    """
    Evidence Builder Node: Executes tools independently and gathers all outputs into Evidence items.
    Tools never call each other; they are triggered here and outputs are consolidated.
    """
    logger.info("[TOOLS] Evidence builder executing verification tasks.")
    tasks = state.get("verification_tasks") or create_tool_tasks(state.get("classified_links") or [])
    tool_evidence = await run_tool_tasks(tasks, state.get("candidate"))
    evidence_list = [
        Evidence(
            evidence_type=item.get("link_type") or item.get("tool_name") or "LinkEvidence",
            source_url=item.get("url") or "",
            verification_status=item.get("status") or "failed",
            content_summary="; ".join(item.get("evidence") or item.get("warnings") or [item.get("error") or "No evidence text available."])[:1000],
            extracted_metadata=item,
        )
        for item in tool_evidence
    ]
    logger.info("[TOOLS] verification completed: %d evidence item(s).", len(evidence_list))
    return {"tool_evidence": tool_evidence, "evidence": evidence_list, "next_action": "evaluate"}

    evidence_list: List[Evidence] = []
    candidate = state.get("candidate")
    
    if candidate:
        # 1. Run GitHubTool independently with dynamic username parsing
        if candidate.github_url:
            try:
                git_tool = GitHubTool()
                username = candidate.github_url.rstrip("/").split("/")[-1] or "janedoe"
                git_result = await git_tool.run(username=username)
                evidence_list.append(Evidence(
                    evidence_type="GitHub",
                    source_url=candidate.github_url,
                    verification_status="verified_active",
                    content_summary=f"GitHub profile for {username} with {git_result.get('stars_count', 0)} stars.",
                    extracted_metadata=git_result
                ))
            except Exception as e:
                logger.warning(f"GitHubTool failed: {e}")
                evidence_list.append(Evidence(
                    evidence_type="GitHub",
                    source_url=candidate.github_url,
                    verification_status="failed",
                    content_summary=f"Failed to fetch GitHub profile: {e}",
                    extracted_metadata={}
                ))
            
        # 2. Run GoogleDocsTool if portfolio is hosted on Google Docs, else run WebsiteTool
        is_gdoc = candidate.portfolio_url and "docs.google.com" in candidate.portfolio_url
        
        if is_gdoc:
            try:
                doc_tool = GoogleDocsTool()
                doc_result = await doc_tool.run(doc_url=candidate.portfolio_url)
                if doc_result.get("success"):
                    evidence_list.append(Evidence(
                        evidence_type="DriveFile",
                        source_url=candidate.portfolio_url,
                        verification_status="verified_active",
                        content_summary=f"Google Doc parsed successfully. Length: {doc_result.get('text_length')} characters.",
                        extracted_metadata=doc_result
                    ))
            except Exception as e:
                logger.warning(f"GoogleDocsTool failed: {e}")
        elif candidate.portfolio_url:
            try:
                web_tool = WebsiteTool()
                web_result = await web_tool.run(url=candidate.portfolio_url)
                evidence_list.append(Evidence(
                    evidence_type="WebsiteContent",
                    source_url=candidate.portfolio_url,
                    verification_status="verified_active",
                    content_summary=web_result.get("title", "Website content"),
                    extracted_metadata={"text_preview": web_result.get("content", "")[:200]}
                ))
            except Exception as e:
                logger.warning(f"WebsiteTool failed: {e}")
                evidence_list.append(Evidence(
                    evidence_type="WebsiteContent",
                    source_url=candidate.portfolio_url,
                    verification_status="failed",
                    content_summary=f"Failed to fetch website: {e}",
                    extracted_metadata={}
                ))
            
        # 3. Process extra extracted URLs (from PDF annotations)
        if getattr(candidate, "extra_urls", None):
            for extra_url in candidate.extra_urls:
                # Skip already processed URLs
                if extra_url in [candidate.github_url, candidate.portfolio_url, candidate.linkedin_url]:
                    continue
                try:
                    web_tool = WebsiteTool()
                    web_result = await web_tool.run(url=extra_url)
                    status_code = web_result.get("status_code", 0)
                    evidence_list.append(Evidence(
                        evidence_type="WebsiteContent",
                        source_url=extra_url,
                        verification_status="verified_active" if status_code == 200 else "failed",
                        content_summary=web_result.get("title", "Extracted Link"),
                        extracted_metadata={"text_preview": web_result.get("raw_text", "")[:300]}
                    ))
                except Exception as e:
                    logger.warning(f"Failed to fetch extra URL {extra_url}: {e}")
                    evidence_list.append(Evidence(
                        evidence_type="WebsiteContent",
                        source_url=extra_url,
                        verification_status="failed",
                        content_summary=f"Failed to fetch URL: {e}",
                        extracted_metadata={}
                    ))
            
    return {"evidence": evidence_list}


# ========================================================
# PARALLEL EVALUATORS
# ========================================================

@with_workflow_logging("technical_evaluator")
async def technical_evaluator_node(state: GraphState) -> Dict[str, Any]:
    """
    Technical Evaluator Node (Runs in Parallel):
    Acts like a Senior Software Engineer evaluating technical skills, depth, coding profiles, and open source contributions.
    """
    logger.info("Technical Evaluator Node: Commencing technical audit...")
    
    try:
        candidate_data = state.get("candidate").model_dump_json() if state.get("candidate") else "{}"
        evidence_data = [e.model_dump_json() for e in state.get("evidence", [])]
        
        prompt = f"{TECHNICAL_EVALUATOR_PROMPT}\n\nCandidate Profile:\n{candidate_data}\n\nEvidence:\n{evidence_data}"
        tech_eval = await LLMService.generate_structured(prompt, response_model=TechnicalEvaluation)
        return {"technical_evaluation": tech_eval}
    except Exception as e:
        logger.error(f"Failed to generate technical evaluation: {e}")
        return {"errors": state.get("errors", []) + [f"Tech eval error: {e}"]}


@with_workflow_logging("verification_evaluator")
async def verification_evaluator_node(state: GraphState) -> Dict[str, Any]:
    """
    Verification Evaluator Node (Runs in Parallel):
    Acts like an Auditor checking timeline consistency, authenticity, certificate checks, and broken links.
    """
    logger.info("Verification Evaluator Node: Commencing compliance audit...")
    
    try:
        candidate_data = state.get("candidate").model_dump_json() if state.get("candidate") else "{}"
        evidence_data = [e.model_dump_json() for e in state.get("evidence", [])]
        
        prompt = f"{VERIFICATION_EVALUATOR_PROMPT}\n\nCandidate Profile:\n{candidate_data}\n\nEvidence:\n{evidence_data}"
        verif_eval = await LLMService.generate_structured(prompt, response_model=VerificationEvaluation)
        return {"verification_evaluation": verif_eval}
    except Exception as e:
        logger.error(f"Failed to generate verification evaluation: {e}")
        return {"errors": state.get("errors", []) + [f"Verif eval error: {e}"]}


@with_workflow_logging("job_matching_evaluator")
async def job_matching_evaluator_node(state: GraphState) -> Dict[str, Any]:
    """
    Job Matching Evaluator Node (Runs in Parallel):
    Acts like a Hiring Manager mapping candidate details against job requirements and identifying skill gaps.
    """
    logger.info("Job Matching Evaluator Node: Commencing job alignment evaluation...")
    
    try:
        candidate_data = state.get("candidate").model_dump_json() if state.get("candidate") else "{}"
        evidence_data = [e.model_dump_json() for e in state.get("evidence", [])]
        job_description = state.get("job_description", "No job description provided.")
        
        prompt = f"{JOB_MATCH_EVALUATOR_PROMPT}\n\nCandidate Profile:\n{candidate_data}\n\nEvidence:\n{evidence_data}\n\nJob Description:\n{job_description}"
        match_eval = await LLMService.generate_structured(prompt, response_model=JobMatchEvaluation)
        return {"job_match_evaluation": match_eval}
    except Exception as e:
        logger.error(f"Failed to generate job match evaluation: {e}")
        return {"errors": state.get("errors", []) + [f"Match eval error: {e}"]}


# ========================================================
# DETERMINISTIC CONSENSUS NODE
# ========================================================

@with_workflow_logging("consensus")
async def consensus_node(state: GraphState) -> Dict[str, Any]:
    """
    Consensus Ranking Node: Merges parallel evaluation outputs using pure Python deterministic logic.
    Does NOT call an LLM. Calculates Final Score, Rank Tier, Confidence, and Detailed Explanation.
    """
    logger.info("Consensus Node: Evaluating scores and tiering deterministically...")
    if state.get("scoring") and state.get("ranking"):
        scoring = state["scoring"]
        logger.info("[SCORING] Preserving evidence-based consensus score=%s mode=%s", scoring.get("overall_score"), scoring.get("score_mode"))
        return {"ranking": state["ranking"], "score_mode": scoring.get("score_mode"), "scoring": scoring}
    
    if state.get("resume_intelligence") or state.get("candidate"):
        try:
            scoring = score_resume_evidence(state)
            final_score = scoring.get("overall_score", 0.0)
            tier = _get_rank_tier(final_score)
                
            reason = (
                f"Consensus Score: {final_score:.1f}/100.0. "
                f"Unified scoring pipeline invoked dynamically."
            )
            ranking = Ranking(
                final_score=final_score,
                rank_tier=tier,
                confidence=scoring.get("confidence", 0.0),
                reason=reason
            )
            return {"ranking": ranking, "scoring": scoring, "score_mode": scoring.get("score_mode")}
        except Exception as e:
            logger.error(f"Failed to run unified scoring dynamically: {e}")

    logger.info("Consensus Node: Falling back to deterministic contract due to missing data.")
    tech = state.get("technical_evaluation")
    verif = state.get("verification_evaluation")
    match = state.get("job_match_evaluation")
    
    if not tech or not verif or not match:
        logger.error("Consensus node missing parallel evaluations. Returning error state.")
        return {"errors": state.get("errors", []) + ["Consensus node requires outputs from all parallel evaluation nodes."]}

    fallback_reason = state.get("fallback_reason", "Insufficient data to score candidate definitively.")
    ranking = Ranking(
        final_score=0.0,
        rank_tier="Tier 3 - Not Recommended",
        confidence=0.0,
        reason=f"Fallback: {fallback_reason}"
    )
    
    return {"ranking": ranking, "score_mode": "fallback"}


@with_workflow_logging("report_generator")
async def report_generator_node(state: GraphState) -> Dict[str, Any]:
    """
    Report Generator Node: Creates a formal Google Doc summarizing the evaluation.
    """
    logger.info("[REPORT] Generating evaluation report.")
    
    candidate = state.get("candidate")
    ranking = state.get("ranking")
    scoring = state.get("scoring") or score_resume_evidence(state)
    report = {
        "candidate_summary": (state.get("resume_intelligence") or {}).get("candidate") or {},
        "overall_score": scoring.get("overall_score"),
        "score_mode": scoring.get("score_mode"),
        "confidence": scoring.get("confidence"),
        "components": scoring.get("components") or {},
        "matching_skills": scoring.get("matched_keywords") or [],
        "missing_skills": scoring.get("missing_keywords") or [],
        "verified_links": scoring.get("verified_claims") or [],
        "unverified_links": scoring.get("unverified_claims") or [],
        "tool_evidence": state.get("tool_evidence") or [],
        "strengths": list(getattr(state.get("technical_evaluation"), "technical_strengths", []) or []),
        "weaknesses": scoring.get("missing_keywords") or [],
        "inconsistencies": scoring.get("contradictions") or [],
        "limitations": scoring.get("limitations") or [],
        "summary": render_report_summary(state, scoring),
    }
    updates: Dict[str, Any] = {"report": report, "google_doc_status": {"status": "skipped", "reason": "disabled"}}
    if not settings.ENABLE_GOOGLE_DOC_REPORT:
        logger.info("[DOCS] document creation skipped: disabled")
        return updates
    
    if candidate and ranking:
        try:
            from backend.tools.google_docs import GoogleDocsWriterTool
            tool = GoogleDocsWriterTool()
            
            # Use 0 if verification_evaluation is missing
            verif_eval = state.get("verification_evaluation")
            trust = (verif_eval.confidence_score * 100) if verif_eval else 0.0
            
            result = await tool.run(
                candidate_name=candidate.name,
                score=ranking.final_score,
                tier=ranking.rank_tier,
                trust=trust
            )
            
            if result.get("success") and result.get("report_url"):
                updates["report_url"] = result.get("report_url")
                updates["google_doc_status"] = {"status": "created", "report_url": result.get("report_url")}
                return updates
            updates["google_doc_status"] = {"status": "failed", "error": result.get("error") or "Google Doc report was not created."}
        except Exception as e:
            logger.error(f"Report generator failed: {e}")
            updates["google_doc_status"] = {"status": "failed", "error": str(e)}
            
    return updates


@with_workflow_logging("email_sender")
async def email_sender_node(state: GraphState) -> Dict[str, Any]:
    """
    Email Sender Node: Notifies recruiter of the evaluation consensus.
    """
    logger.info("[GMAIL] Email sender node reached.")
    if not settings.ENABLE_GMAIL_REPORT:
        logger.info("[GMAIL] email delivery skipped: disabled")
        return {"email_status": {"status": "skipped", "reason": "disabled"}}
    
    candidate = state.get("candidate")
    ranking = state.get("ranking")
    report_url = state.get("report_url")

    
    if candidate and ranking:
        try:
            email_tool = EmailTool()
            subject = f"Candidate Evaluation Report: {candidate.name} - {ranking.rank_tier}"
            
            body = (
                f"Evaluation Consensus Report\n"
                f"===========================\n"
                f"Candidate Name: {candidate.name}\n"
                f"Email: {candidate.email}\n"
                f"Experience: {candidate.experience_years} years\n\n"
                f"Consensus Score: {ranking.final_score:.1f}/100.0\n"
                f"Rank Tier: {ranking.rank_tier}\n"
                f"Confidence: {ranking.confidence * 100:.1f}%\n\n"
                f"Full Google Docs Report: {report_url if report_url else 'Not available'}\n\n"
                f"Calculation Details:\n{ranking.reason}\n\n"
                f"This notification was automatically sent by the AI Recruitment OS."
            )
            
            target_email = candidate.email
            result = await email_tool.run(to_email=target_email, subject=subject, body=body)
            return {"email_status": result}
        except Exception as e:
            logger.error(f"Failed in email_sender_node node execution: {e}")
            return {"email_status": {"status": "failed", "error": str(e)}}
            
    return {"email_status": {"status": "skipped", "reason": "missing_candidate_or_ranking"}}


@with_workflow_logging("recruiter_chat")
async def recruiter_chat_node(state: GraphState) -> Dict[str, Any]:
    """
    Recruiter Chat Node: Generates conversational answers to recruiter queries.
    Uses LLMService to construct responses using state facts.
    """
    logger.info("Recruiter Chat Node: Answering recruiter questions...")
    
    candidate = state.get("candidate")
    name = candidate.name if candidate else "the candidate"
    skills = ", ".join(candidate.skills) if candidate and candidate.skills else "their skills"
    
    # Trim history to the last 10 messages to prevent token limits
    full_history = state.get("chat_history") or []
    trimmed_history = full_history[-10:] if len(full_history) > 10 else full_history
    
    context = (
        f"Candidate Profile: {candidate.model_dump() if candidate else None}\n"
        f"Evaluations: Tech: {state.get('technical_evaluation')}, "
        f"Verification: {state.get('verification_evaluation')}, "
        f"Match: {state.get('job_match_evaluation')}\n"
        f"Consensus Ranking: {state.get('ranking')}\n"
        f"Chat History (Trimmed to last 10 messages): {trimmed_history}"
    )
    
    from backend.models import AgentAction
    from backend.tools import EmailTool, WebsiteTool, GitHubTool
    
    prompt = f"""{RECRUITER_CHAT_PROMPT}

Context:
{context}

You have access to the following tools:
1. 'EmailTool': Use this to send an email to the candidate (e.g. to schedule an interview or ask for more info). 
   Arguments required: "to_email", "subject", "body".
2. 'WebsiteTool': Use this to read a specific webpage or URL to gather extra context.
   Arguments required: "url".
3. 'GitHubTool': Use this to fetch repository statistics and details for a GitHub user.
   Arguments required: "username".

If the user asks you to take an action that requires a tool, output a JSON with the corresponding tool_name and the required tool_args. 
Otherwise, just output your conversational response in the 'reply' field.
"""
    
    updated_history = list(full_history)
    
    try:
        action = await LLMService.generate_structured(prompt, response_model=AgentAction)
        tool_args = action.tool_args or {}
        
        if action.tool_name == "EmailTool":
            tool = EmailTool()
            logger.info(f"Agent decided to use EmailTool with args: {tool_args}")
            result = await tool.run(
                to_email=tool_args.get("to_email", candidate.email if candidate else ""),
                subject=tool_args.get("subject", "Follow up regarding your application"),
                body=tool_args.get("body", "Hello, we would like to schedule an interview.")
            )
            reply = f"I have sent the email. Status: {result.get('sent_status')}. Message: {result.get('message')}"
            
        elif action.tool_name == "WebsiteTool":
            tool = WebsiteTool()
            logger.info(f"Agent decided to use WebsiteTool with args: {tool_args}")
            result = await tool.run(url=tool_args.get("url", ""))
            reply = f"I fetched the webpage content. Title: {result.get('title')}. Summary/Preview: {result.get('content', '')[:300]}"
            
        elif action.tool_name == "GitHubTool":
            tool = GitHubTool()
            logger.info(f"Agent decided to use GitHubTool with args: {tool_args}")
            result = await tool.run(username=tool_args.get("username", ""))
            reply = f"I fetched the GitHub stats. User: {result.get('username')}, Repos: {result.get('public_repos')}, Stars: {result.get('stars_count')}."
            
        else:
            reply = action.reply or "I couldn't process that request properly."
            
    except Exception as e:
        logger.warning(f"Agent tool execution failed: {e}")
        reply = f"Sorry, I encountered an error while processing your request: {e}"
        
    updated_history.append({"role": "assistant", "content": reply})
    return {"chat_history": updated_history}


# ========================================================
# GRAPH COMPILATION & ROUTING CONFIGURATION
# ========================================================

def supervisor_router(state: GraphState) -> str:
    """
    Evaluates Supervisor decision to route flow.
    Returns a single string node name. For parallel evaluation,
    routes to 'evaluators_fan_out' which has edges to all three evaluators.
    """
    action = state.get("next_action")
    if action in ["parse", "resume_parser"]:
        return "resume_parser"
    elif action == "resume_intelligence":
        return "resume_intelligence"
    elif action == "classify_links":
        return "classify_links"
    elif action in ["tools", "tool_router", "evidence_builder"]:
        return "tool_router"
    elif action in ["evaluate", "evaluators", "evaluators_fan_out"]:
        return "evaluators_fan_out"
    elif action == "consensus":
        return "consensus"
    elif action == "report_generator":
        return "report_generator"
    elif action == "recruiter_chat":
        return "recruiter_chat"
    else:
        return "__end__"


@with_workflow_logging("evaluators_fan_out")
async def evaluators_fan_out_node(state: GraphState) -> Dict[str, Any]:
    """
    Fan-out node: Runs all three evaluator nodes concurrently using asyncio.
    Collects their results and merges them into a single state update.
    """
    logger.info("[SCORING] Running evidence-based evaluator fan-out.")
    scoring = score_resume_evidence(state)
    merged = {
        "scoring": scoring,
        "score_mode": scoring["score_mode"],
        "provider_used": "evidence_scoring",
        "fallback_used": state.get("fallback_used", False) or (scoring["score_mode"] == "degraded_fallback"),
    }
    merged.update(build_evaluations_from_score(state, scoring))
    logger.info("[SCORING] score_mode=%s confidence=%s score=%s", scoring["score_mode"], scoring["confidence"], scoring["overall_score"])
    return merged


async def ensure_scored_state(state: GraphState) -> GraphState:
    """
    Completes the existing evaluation path when the dynamic supervisor stops before consensus.
    This does not invent scores; it reuses evidence, evaluator, and consensus nodes.
    """
    next_state = dict(state)
    if not next_state.get("resume_intelligence"):
        next_state.update(await resume_intelligence_node(next_state))
    if not next_state.get("classified_links"):
        next_state.update(await classify_links_node(next_state))
    if not next_state.get("verification_tasks"):
        next_state.update(await tool_router_node(next_state))
    if next_state.get("evidence") is None:
        next_state.update(await evidence_builder_node(next_state))
    if not (
        next_state.get("technical_evaluation")
        and next_state.get("verification_evaluation")
        and next_state.get("job_match_evaluation")
    ):
        next_state.update(await evaluators_fan_out_node(next_state))
    if not next_state.get("ranking"):
        next_state.update(await consensus_node(next_state))
    if not next_state.get("report"):
        next_state.update(await report_generator_node(next_state))
    if next_state.get("email_status") is None:
        next_state.update(await email_sender_node(next_state))
    return next_state

# Initialize the StateGraph
workflow = StateGraph(GraphState)

# Add Node implementations
workflow.add_node("supervisor", supervisor_node)
workflow.add_node("resume_parser", resume_parser_node)
workflow.add_node("resume_intelligence", resume_intelligence_node)
workflow.add_node("classify_links", classify_links_node)
workflow.add_node("tool_router", tool_router_node)
workflow.add_node("evidence_builder", evidence_builder_node)
workflow.add_node("evaluators_fan_out", evaluators_fan_out_node)
workflow.add_node("consensus", consensus_node)
workflow.add_node("report_generator", report_generator_node)
workflow.add_node("email_sender", email_sender_node)
workflow.add_node("recruiter_chat", recruiter_chat_node)

# Set Entrypoint
workflow.set_entry_point("supervisor")

# Configure Supervisor Routing (every return value maps to exactly one node)
workflow.add_conditional_edges(
    "supervisor",
    supervisor_router,
    {
        "resume_parser": "resume_parser",
        "resume_intelligence": "resume_intelligence",
        "classify_links": "classify_links",
        "tool_router": "tool_router",
        "evaluators_fan_out": "evaluators_fan_out",
        "consensus": "consensus",
        "report_generator": "report_generator",
        "recruiter_chat": "recruiter_chat",
        "__end__": END
    }
)

# Linear parsing and link intelligence
workflow.add_edge("resume_parser", "resume_intelligence")
workflow.add_edge("resume_intelligence", "classify_links")
workflow.add_edge("classify_links", "tool_router")

# Tool verification
workflow.add_edge("tool_router", "evidence_builder")
workflow.add_edge("evidence_builder", "evaluators_fan_out")

# Evaluation: evaluators_fan_out -> consensus -> report -> optional email -> end
workflow.add_edge("evaluators_fan_out", "consensus")
workflow.add_edge("consensus", "report_generator")
workflow.add_edge("report_generator", "email_sender")
workflow.add_edge("email_sender", END)

# Chat: recruiter_chat -> supervisor
workflow.add_edge("recruiter_chat", "supervisor")

# Compile the graph into a runnable application
app_graph = workflow.compile()
