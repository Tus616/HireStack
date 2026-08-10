import unittest

from fastapi import HTTPException

from backend.main import public_resume_score_payload
from backend.main import deterministic_resume_score_state
from backend.models import JobMatchEvaluation, Ranking, SkillMatch, TechnicalEvaluation
from backend.services.llm import extract_structured_json_payload


class ResumeScoringFlowTests(unittest.IsolatedAsyncioTestCase):
    def score_state(self, score):
        return {
            "ranking": Ranking(final_score=score, rank_tier="Generated", confidence=0.8, reason=f"Score {score} feedback."),
            "technical_evaluation": TechnicalEvaluation(
                skills=["Python"],
                projects=[],
                technical_depth="Solid",
                github={},
                coding_profiles=[],
                research=[],
                open_source=[],
                technical_strengths=["Python"],
            ),
            "job_match_evaluation": JobMatchEvaluation(
                job_id="custom",
                required_skills_match=[SkillMatch(skill="Python", matched=score >= 65)],
                preferred_skills_match=[],
                experience_match="Compared",
                industry_match="Compared",
                skill_gap=[] if score >= 65 else ["Python"],
            ),
        }

    def test_structured_json_parser_accepts_markdown_fenced_json(self):
        payload = extract_structured_json_payload(
            '```json\n{"score": 88, "matchTier": "High", "feedback": "Strong", "strengths": [], "missingKeywords": [], "recommendations": []}\n```'
        )

        self.assertIn('"score": 88', payload)
        self.assertIn('"matchTier": "High"', payload)

    def test_structured_json_parser_accepts_nested_output_json(self):
        payload = extract_structured_json_payload(
            '{"data": {"output": {"score": 42, "matchTier": "Low", "feedback": "Weak", "strengths": [], "missingKeywords": [], "recommendations": []}}}'
        )

        self.assertIn('"score": 42', payload)
        self.assertIn('"feedback": "Weak"', payload)

    def test_public_resume_score_payload_normalizes_score_and_feedback(self):
        result = public_resume_score_payload(
            {
                "ranking": Ranking(final_score=72.4, rank_tier="Tier 2 - Good Fit", confidence=0.8, reason="Useful match feedback."),
                "technical_evaluation": TechnicalEvaluation(
                    skills=["Python"],
                    projects=[],
                    technical_depth="Solid",
                    github={},
                    coding_profiles=[],
                    research=[],
                    open_source=[],
                    technical_strengths=["Python"],
                ),
                "job_match_evaluation": JobMatchEvaluation(
                    job_id="custom",
                    required_skills_match=[SkillMatch(skill="Python", matched=True)],
                    preferred_skills_match=[],
                    experience_match="Matches",
                    industry_match="Relevant",
                    skill_gap=["Docker"],
                ),
            }
        )

        self.assertEqual(result["score"], 72.4)
        self.assertEqual(result["matchTier"], "Medium")
        self.assertEqual(result["feedback"], "Useful match feedback.")
        self.assertEqual(result["strengths"], ["Python"])
        self.assertEqual(result["missingKeywords"], ["Docker"])

    def test_public_resume_score_payload_fails_when_ranking_missing(self):
        with self.assertRaises(HTTPException) as ctx:
            public_resume_score_payload({"errors": ["bad json"]})

        self.assertEqual(ctx.exception.status_code, 502)
        self.assertEqual(ctx.exception.detail["code"], "RESUME_SCORE_MISSING")

    def test_matching_resume_score_derives_high_tier(self):
        self.assertEqual(public_resume_score_payload(self.score_state(91))["matchTier"], "High")

    def test_weak_resume_score_derives_low_tier(self):
        self.assertEqual(public_resume_score_payload(self.score_state(34))["matchTier"], "Low")

    async def test_deterministic_fallback_result_is_terminal_success_payload(self):
        state = await deterministic_resume_score_state(
            "Python Django PostgreSQL API developer",
            "Looking for Python API PostgreSQL experience",
            ["AI evaluation timed out. Deterministic fallback was used."],
        )
        payload = public_resume_score_payload(state)
        
        import inspect
        self.assertIsInstance(state, dict)
        self.assertFalse(inspect.isawaitable(state))

        self.assertEqual(payload["providerUsed"], "deterministic")
        self.assertTrue(payload["fallbackUsed"])
        self.assertGreater(payload["score"], 0)
        self.assertIn("Fallback score", payload["feedback"])
        self.assertEqual(payload["warnings"], ["AI evaluation timed out. Deterministic fallback was used."])


if __name__ == "__main__":
    unittest.main()
