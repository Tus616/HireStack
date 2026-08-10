import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.graph.workflow import app_graph
from backend.graph.state import GraphState

async def run_test():
    state = GraphState(
        job_id="test_job",
        job_description="Senior Software Engineer with Python and React.",
        raw_resume_text="I am a software engineer with 5 years of Python and React experience. https://github.com/test",
        pdf_result={},
        candidate=None,
        extracted_links=[],
        classified_links=[],
        verification_tasks=[],
        tool_evidence=[],
        resume_intelligence={},
        errors=[],
        next_action="resume_parser",
        fallback_used=False,
        fallback_reason=""
    )
    
    print("Running graph...")
    try:
        final_state = await app_graph.ainvoke(state)
        print("Final state fallback_used:", final_state.get("fallback_used"))
        print("Final state fallback_reason:", final_state.get("fallback_reason"))
        print("Errors:", final_state.get("errors"))
        print("Score mode in final evaluation:", final_state.get("evaluation", {}).get("ranking", {}).get("reason"))
    except Exception as e:
        print("Graph execution failed:", e)
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(run_test())
