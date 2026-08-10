import logging
import asyncio
import json
import re
from typing import List, Dict, Any, Optional, Type
from pydantic import BaseModel
from backend.config import settings

logger = logging.getLogger(__name__)


def extract_structured_json_payload(text: str) -> str:
    """
    Accept raw JSON, markdown-fenced JSON, or a nested output/result/data wrapper.
    Returns a JSON string suitable for Pydantic model validation.
    """
    if not isinstance(text, str):
        return json.dumps(text)
    clean = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", clean, re.IGNORECASE | re.DOTALL)
    if fence:
        clean = fence.group(1).strip()
    try:
        parsed = json.loads(clean)
    except json.JSONDecodeError:
        start = clean.find("{")
        end = clean.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        parsed = json.loads(clean[start:end + 1])
    while isinstance(parsed, dict):
        for key in ("output", "result", "data"):
            value = parsed.get(key)
            if isinstance(value, str):
                parsed = json.loads(extract_structured_json_payload(value))
                break
            if isinstance(value, dict):
                parsed = value
                break
        else:
            break
    return json.dumps(parsed)

class LLMProviderError(Exception):
    """Base exception for LLM provider errors."""
    pass

class QuotaExceededError(LLMProviderError):
    """Quota or rate limit exceeded error."""
    pass


class BaseLLMProvider:
    """
    Abstract Base Class for LLM Providers.
    """
    async def generate(self, prompt: str, system_instruction: Optional[str] = None) -> str:
        """
        Send a request to the LLM provider.
        """
        raise NotImplementedError("Providers must implement the generate method.")

    async def generate_structured(self, prompt: str, response_model: Type[BaseModel], system_instruction: Optional[str] = None) -> BaseModel:
        """
        Send a request to the LLM provider demanding a structured JSON response matching a Pydantic model.
        """
        raise NotImplementedError("Providers must implement the generate_structured method.")


class GeminiProvider(BaseLLMProvider):
    """
    Provider implementation for Google Gemini.
    """
    def __init__(self, api_key: str, model_name: str):
        self.api_key = api_key
        self.model_name = model_name
        self.client = None
        
        if self.api_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self.client = genai.GenerativeModel(self.model_name)
                logger.info("Initialized GeminiProvider.")
            except Exception as e:
                logger.error(f"Failed to initialize google-generativeai client: {e}")
        else:
            logger.info("GeminiProvider initialized without API key.")

    async def generate(self, prompt: str, system_instruction: Optional[str] = None) -> str:
        """
        Call Gemini API with retry and specific key.
        """
        logger.debug(f"GeminiProvider calling generate with model {self.model_name}")
        if not self.api_key or not self.client:
            raise LLMProviderError("No API key configured or client not initialized for Gemini provider.")
        
        try:
            import google.generativeai as genai
            
            def _call():
                if system_instruction:
                    model = genai.GenerativeModel(self.model_name, system_instruction=system_instruction)
                else:
                    model = self.client
                return model.generate_content(prompt)
                
            response = await asyncio.to_thread(_call)
            return response.text
        except Exception as e:
            err_str = str(e).lower()
            if "quota" in err_str or "429" in err_str or "rate limit" in err_str:
                raise QuotaExceededError(f"Gemini quota exceeded: {e}")
            raise LLMProviderError(f"Gemini generation failed: {e}")

    async def generate_structured(self, prompt: str, response_model: Type[BaseModel], system_instruction: Optional[str] = None) -> BaseModel:
        """
        Call Gemini API and return validated Pydantic model.
        """
        logger.debug(f"GeminiProvider structured call with model {self.model_name}")
        if not self.api_key or not self.client:
            raise LLMProviderError("No API key configured or client not initialized for Gemini provider.")
            
        try:
            import google.generativeai as genai
            
            def _call():
                generation_config = {
                    "response_mime_type": "application/json",
                }
                if system_instruction:
                    model = genai.GenerativeModel(self.model_name, system_instruction=system_instruction)
                else:
                    model = self.client
                
                # We inject the JSON schema into the prompt to bypass the SDK's bug with Pydantic default fields
                modified_prompt = f"{prompt}\n\nYou must return a valid JSON object that perfectly matches the following JSON Schema:\n{response_model.model_json_schema()}"
                return model.generate_content(modified_prompt, generation_config=generation_config)
                
            response = await asyncio.to_thread(_call)
            return response_model.model_validate_json(extract_structured_json_payload(response.text))
        except Exception as e:
            err_str = str(e).lower()
            if "quota" in err_str or "429" in err_str or "rate limit" in err_str:
                raise QuotaExceededError(f"Gemini quota exceeded: {e}")
            raise LLMProviderError(f"Gemini structured generation failed: {e}")


class GroqProvider(BaseLLMProvider):
    """
    Provider implementation for Groq (Llama-3 model hosting).
    """
    def __init__(self, api_key: str, model_name: str):
        self.api_key = api_key
        self.model_name = model_name
        self.client = None
        
        if self.api_key:
            try:
                from groq import Groq
                self.client = Groq(api_key=self.api_key)
                logger.info("Initialized GroqProvider.")
            except Exception as e:
                logger.error(f"Failed to initialize Groq client: {e}")
        else:
            logger.info("GroqProvider initialized without API key.")

    async def generate(self, prompt: str, system_instruction: Optional[str] = None) -> str:
        """
        Call Groq API as a fallback.
        """
        logger.debug(f"GroqProvider calling generate with model {self.model_name}")
        if not self.api_key or not self.client:
            raise LLMProviderError("No API key configured or client not initialized for Groq provider.")
            
        try:
            def _call():
                messages = []
                if system_instruction:
                    messages.append({"role": "system", "content": system_instruction})
                messages.append({"role": "user", "content": prompt})
                completion = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=messages,
                )
                return completion.choices[0].message.content
                
            return await asyncio.to_thread(_call)
        except Exception as e:
            raise LLMProviderError(f"Groq generation failed: {e}")

    async def generate_structured(self, prompt: str, response_model: Type[BaseModel], system_instruction: Optional[str] = None) -> BaseModel:
        """
        Call Groq API and return validated Pydantic model.
        """
        logger.debug(f"GroqProvider structured call with model {self.model_name}")
        if not self.api_key or not self.client:
            raise LLMProviderError("No API key configured or client not initialized for Groq provider.")
            
        try:
            def _call():
                messages = []
                if system_instruction:
                    messages.append({"role": "system", "content": system_instruction})
                messages.append({
                    "role": "user", 
                    "content": f"{prompt}\n\nYou must return a JSON object that matches the following JSON Schema:\n{response_model.model_json_schema()}"
                })
                completion = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=messages,
                    response_format={"type": "json_object"}
                )
                return completion.choices[0].message.content
                
            res_text = await asyncio.to_thread(_call)
            return response_model.model_validate_json(extract_structured_json_payload(res_text))
        except Exception as e:
            raise LLMProviderError(f"Groq structured generation failed: {e}")


class ProviderManager:
    """
    Manager responsible for rotating Gemini keys, executing retries with exponential backoff,
    and falling back to Groq if all Gemini keys fail.
    """
    def __init__(self):
        self.gemini_keys: List[str] = settings.gemini_keys
        self.current_key_index = 0
        self.groq_api_key = settings.GROQ_API_KEY
        
        # Instantiate provider structures
        self.providers: List[GeminiProvider] = [
            GeminiProvider(api_key=key, model_name=settings.GEMINI_MODEL_NAME)
            for key in self.gemini_keys
        ]
        self.fallback_provider = GroqProvider(api_key=self.groq_api_key, model_name=settings.GROQ_MODEL_NAME) if self.groq_api_key else None

    def rotate_key(self) -> None:
        """
        Rotate to the next Gemini key in the list.
        """
        if not self.providers:
            return
        old_index = self.current_key_index
        self.current_key_index = (self.current_key_index + 1) % len(self.providers)
        logger.warning(f"Rotating Gemini key from index {old_index} to {self.current_key_index}.")

    async def execute_with_fallback(self, call_type: str, *args, **kwargs) -> Any:
        """
        Executes an LLM call. Automatically handles:
        1. Key rotation on Gemini failures (such as quota exceeded).
        2. Exponential backoff and retry.
        3. Switching to Groq provider if all Gemini keys fail.
        """
        max_retries_per_key = max(1, settings.LLM_MAX_RETRIES_PER_PROVIDER)
        backoff_factor = 2.0
        provider_timeout = max(float(settings.LLM_PROVIDER_TIMEOUT_SECONDS), 0.05)
        
        # 1. Try Gemini providers sequentially
        for provider_idx in range(len(self.providers)):
            current_provider = self.providers[self.current_key_index]
            curr_model = getattr(current_provider, "model_name", current_provider.__class__.__name__)
            for attempt in range(max_retries_per_key):
                request_start_time = asyncio.get_running_loop().time()
                logger.info(f"[LLM] Request start: provider=Gemini model={curr_model} timeout_seconds={provider_timeout} key_index={self.current_key_index} attempt={attempt+1}")
                try:
                    # Execute call dynamically (generate or generate_structured)
                    if call_type == "text":
                        result = await asyncio.wait_for(current_provider.generate(*args, **kwargs), timeout=provider_timeout)
                    elif call_type == "structured":
                        result = await asyncio.wait_for(current_provider.generate_structured(*args, **kwargs), timeout=provider_timeout)
                    elapsed = asyncio.get_running_loop().time() - request_start_time
                    logger.info(f"[LLM] Request success: provider=Gemini model={curr_model} key_index={self.current_key_index} attempt={attempt+1} elapsed_seconds={elapsed:.2f}")
                    return result
                except asyncio.TimeoutError as e:
                    elapsed = asyncio.get_running_loop().time() - request_start_time
                    logger.error(
                        "[LLM] Request failed: exception=%s provider=%s model=%s key_index=%s timeout_seconds=%s elapsed_seconds=%.2f",
                        type(e).__name__,
                        "Gemini",
                        curr_model,
                        self.current_key_index,
                        provider_timeout,
                        elapsed,
                    )
                    if attempt < max_retries_per_key - 1:
                        wait_time = backoff_factor ** attempt
                        await asyncio.sleep(min(wait_time, 1.0))
                except QuotaExceededError as e:
                    elapsed = asyncio.get_running_loop().time() - request_start_time
                    logger.warning(f"[LLM] Request failed: exception={type(e).__name__} provider=Gemini model={curr_model} key_index={self.current_key_index} attempt={attempt+1} elapsed_seconds={elapsed:.2f} error={str(e)}. Rotating key.")
                    self.rotate_key()
                    break  # Break inner loop to try next key immediately
                except Exception as e:
                    elapsed = asyncio.get_running_loop().time() - request_start_time
                    wait_time = backoff_factor ** attempt
                    logger.warning(f"[LLM] Request failed: exception={type(e).__name__} provider=Gemini model={curr_model} key_index={self.current_key_index} attempt={attempt+1} elapsed_seconds={elapsed:.2f} error={str(e)}. Retrying in {wait_time}s...")
                    if attempt < max_retries_per_key - 1:
                        await asyncio.sleep(min(wait_time, 1.0))
            else:
                # If we've exhausted retries on the current key and did not break due to quota, rotate for next provider iteration
                self.rotate_key()

        # 2. Fall back to Groq if all Gemini keys fail
        if self.fallback_provider:
            logger.error("[LLM] All Gemini keys failed. Falling back to Groq Provider...")
            fallback_model = getattr(self.fallback_provider, "model_name", self.fallback_provider.__class__.__name__)
            for attempt in range(max_retries_per_key):
                request_start_time = asyncio.get_running_loop().time()
                logger.info(f"[LLM] Request start: provider=Groq model={fallback_model} timeout_seconds={provider_timeout} attempt={attempt+1}")
                try:
                    if call_type == "text":
                        result = await asyncio.wait_for(self.fallback_provider.generate(*args, **kwargs), timeout=provider_timeout)
                    elif call_type == "structured":
                        result = await asyncio.wait_for(self.fallback_provider.generate_structured(*args, **kwargs), timeout=provider_timeout)
                    elapsed = asyncio.get_running_loop().time() - request_start_time
                    logger.info(f"[LLM] Request success: provider=Groq model={fallback_model} attempt={attempt+1} elapsed_seconds={elapsed:.2f}")
                    return result
                except asyncio.TimeoutError as e:
                    elapsed = asyncio.get_running_loop().time() - request_start_time
                    logger.error(
                        "[LLM] Request failed: exception=%s provider=%s model=%s timeout_seconds=%s elapsed_seconds=%.2f",
                        type(e).__name__,
                        "Groq",
                        fallback_model,
                        provider_timeout,
                        elapsed,
                    )
                    if attempt < max_retries_per_key - 1:
                        wait_time = backoff_factor ** attempt
                        await asyncio.sleep(min(wait_time, 1.0))
                except Exception as e:
                    elapsed = asyncio.get_running_loop().time() - request_start_time
                    wait_time = backoff_factor ** attempt
                    logger.warning(f"[LLM] Request failed: exception={type(e).__name__} provider=Groq model={fallback_model} attempt={attempt+1} elapsed_seconds={elapsed:.2f} error={str(e)}. Retrying in {wait_time}s...")
                    if attempt < max_retries_per_key - 1:
                        await asyncio.sleep(min(wait_time, 1.0))
        
        raise LLMProviderError("All LLM Providers (Gemini and Groq fallback) failed to generate response.")


class LLMService:
    """
    High-level LLM Service.
    This is the only class that graph nodes call directly to generate LLM responses.
    Hides all provider details, fallback, and rotation complexities.
    """
    _manager: ProviderManager = None

    @classmethod
    def get_manager(cls) -> ProviderManager:
        if cls._manager is None:
            cls._manager = ProviderManager()
        return cls._manager

    @classmethod
    def reset_manager(cls) -> None:
        """Reset manager instance (e.g. for testing/config changes)."""
        cls._manager = None

    @classmethod
    async def generate(cls, prompt: str, system_instruction: Optional[str] = None) -> str:
        """
        Unified method to generate plain text using the LLM service.
        """
        manager = cls.get_manager()
        return await manager.execute_with_fallback("text", prompt=prompt, system_instruction=system_instruction)

    @classmethod
    async def generate_structured(
        cls, 
        prompt: str, 
        response_model: Type[BaseModel], 
        system_instruction: Optional[str] = None
    ) -> BaseModel:
        """
        Unified method to generate a Pydantic-validated structured object.
        """
        manager = cls.get_manager()
        return await manager.execute_with_fallback(
            "structured", 
            prompt=prompt, 
            response_model=response_model, 
            system_instruction=system_instruction
        )
