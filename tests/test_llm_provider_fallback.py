import unittest
from unittest.mock import patch

from backend.services.llm import LLMProviderError, ProviderManager


import pytest

class HangingProvider:
    model_name = "test-model"
    async def generate(self, *args, **kwargs):
        import asyncio
        await asyncio.sleep(5)
        return "late"

    async def generate_structured(self, *args, **kwargs):
        import asyncio
        await asyncio.sleep(5)
        return {"late": True}


class FailingProvider:
    model_name = "test-model"
    async def generate(self, *args, **kwargs):
        raise LLMProviderError("gemini unavailable")

    async def generate_structured(self, *args, **kwargs):
        raise LLMProviderError("gemini unavailable")


class SuccessfulGroqProvider:
    model_name = "test-model"
    async def generate(self, *args, **kwargs):
        return "groq response"

    async def generate_structured(self, *args, **kwargs):
        return {"provider": "groq"}


class FailingGroqProvider:
    model_name = "test-model"
    async def generate(self, *args, **kwargs):
        raise LLMProviderError("groq unavailable")

    async def generate_structured(self, *args, **kwargs):
        raise LLMProviderError("groq unavailable")


@pytest.mark.filterwarnings(r"ignore:.*google\.generativeai.*:FutureWarning")
class LLMProviderFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_failure_uses_groq_fallback(self):
        manager = ProviderManager()
        manager.providers = [FailingProvider()]
        manager.fallback_provider = SuccessfulGroqProvider()

        async def no_sleep(_seconds):
            return None

        with patch("backend.services.llm.asyncio.sleep", side_effect=no_sleep):
            response = await manager.execute_with_fallback("text", prompt="safe prompt")

        self.assertEqual(response, "groq response")

    async def test_gemini_and_groq_failure_raises_provider_error_for_deterministic_fallback(self):
        manager = ProviderManager()
        manager.providers = [FailingProvider()]
        manager.fallback_provider = FailingGroqProvider()

        async def no_sleep(_seconds):
            return None

        with patch("backend.services.llm.asyncio.sleep", side_effect=no_sleep):
            with self.assertRaises(LLMProviderError):
                await manager.execute_with_fallback("text", prompt="safe prompt")

    async def test_gemini_hang_times_out_then_uses_groq(self):
        manager = ProviderManager()
        manager.providers = [HangingProvider()]
        manager.fallback_provider = SuccessfulGroqProvider()

        with patch("backend.services.llm.settings.LLM_PROVIDER_TIMEOUT_SECONDS", 0.01), patch("backend.services.llm.settings.LLM_MAX_RETRIES_PER_PROVIDER", 1):
            response = await manager.execute_with_fallback("text", prompt="safe prompt")

        self.assertEqual(response, "groq response")

    async def test_gemini_and_groq_hang_timeout_for_deterministic_fallback(self):
        manager = ProviderManager()
        manager.providers = [HangingProvider()]
        manager.fallback_provider = HangingProvider()

        with patch("backend.services.llm.settings.LLM_PROVIDER_TIMEOUT_SECONDS", 0.01), patch("backend.services.llm.settings.LLM_MAX_RETRIES_PER_PROVIDER", 1):
            with self.assertRaises(LLMProviderError):
                await manager.execute_with_fallback("text", prompt="safe prompt")


if __name__ == "__main__":
    unittest.main()
