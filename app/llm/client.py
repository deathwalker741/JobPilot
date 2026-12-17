"""Provider-agnostic LLM wrapper with fallback, caching, and Pydantic JSON validation."""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, Callable, Dict, List, Optional, Type, TypeVar, overload

import httpx
from pydantic import BaseModel, ValidationError
from sqlmodel import Session, select

from app.config import logger, settings
from app.db import engine as default_engine
from app.models import LLMCache

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when all configured LLM providers fail or return invalid responses."""


def _compute_input_hash(
    prompt: str,
    system_prompt: Optional[str],
    schema: Optional[Type[BaseModel]],
    task: str,
) -> str:
    schema_str = json.dumps(schema.model_json_schema(), sort_keys=True) if schema else ""
    payload = f"{task}||{system_prompt or ''}||{schema_str}||{prompt}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _extract_json_block(text: str) -> str:
    """Extract JSON object or array from raw LLM text (strips markdown fences if present,
    and unwraps 1-element list `[{...}]` when an object schema is expected).
    """
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    first_brace = cleaned.find("{")
    first_bracket = cleaned.find("[")
    starts = [idx for idx in (first_brace, first_bracket) if idx != -1]
    if not starts:
        return cleaned
    start = min(starts)
    end_char = "}" if cleaned[start] == "{" else "]"
    end = cleaned.rfind(end_char)
    candidate = cleaned[start : end + 1] if (end != -1 and end >= start) else cleaned

    if candidate.startswith("["):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, list) and len(parsed) >= 1 and isinstance(parsed[0], dict):
                return json.dumps(parsed[0])
        except Exception:
            pass
    return candidate


def call_ollama(
    prompt: str,
    system_prompt: Optional[str] = None,
    json_mode: bool = False,
    timeout: float = 45.0,
) -> str:
    """Call local Ollama instance via /api/generate."""
    url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
    payload: Dict[str, Any] = {
        "model": settings.ollama_model,
        "prompt": prompt,
        "stream": False,
    }
    if system_prompt:
        payload["system"] = system_prompt
    if json_mode:
        payload["format"] = "json"

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return str(data.get("response", "")).strip()


def call_gemini(
    prompt: str,
    system_prompt: Optional[str] = None,
    json_mode: bool = False,
    timeout: float = 45.0,
) -> str:
    """Call Google Gemini free-tier REST API with resilient model fallback."""
    if not settings.gemini_api_key:
        raise LLMError("GEMINI_API_KEY is not configured")

    candidate_models = [settings.gemini_model]
    for fallback in ("gemini-flash-lite-latest", "gemini-3.1-flash-lite-preview", "gemini-flash-latest"):
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    last_exc: Optional[Exception] = None
    with httpx.Client(timeout=timeout) as client:
        for model in candidate_models:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent"
            )
            payload: Dict[str, Any] = {
                "contents": [{"parts": [{"text": prompt}]}],
            }
            if system_prompt:
                payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
            gen_config: Dict[str, Any] = {"temperature": 0.2}
            if json_mode:
                gen_config["responseMimeType"] = "application/json"
            if "gemini-3" in model or "gemini-2.5" in model:
                gen_config["thinkingConfig"] = {"thinkingBudget": 0}
            payload["generationConfig"] = gen_config

            try:
                resp = client.post(url, params={"key": settings.gemini_api_key}, json=payload)
                resp.raise_for_status()
                data = resp.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    raise LLMError(f"Gemini returned no candidates: {data}")
                parts = candidates[0].get("content", {}).get("parts", [])
                return "".join(
                    str(p.get("text", "")) for p in parts if not p.get("thought")
                ).strip()
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if exc.response.status_code in (503, 404, 429):
                    logger.warning("Gemini model %s returned HTTP %s, trying fallback model...", model, exc.response.status_code)
                    continue
                raise
            except Exception as exc:
                last_exc = exc
                continue

    if last_exc:
        raise last_exc
    raise LLMError("Gemini call failed on all candidate models")


def _call_openai_compatible(
    url: str,
    api_key: str,
    model: str,
    prompt: str,
    system_prompt: Optional[str] = None,
    json_mode: bool = False,
    timeout: float = 45.0,
) -> str:
    """Call an OpenAI-compatible chat completions endpoint (Groq, OpenRouter)."""
    messages: List[Dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            raise LLMError(f"Provider returned no choices: {data}")
        return str(choices[0].get("message", {}).get("content", "")).strip()


def call_groq(
    prompt: str,
    system_prompt: Optional[str] = None,
    json_mode: bool = False,
    timeout: float = 45.0,
) -> str:
    """Call Groq free-tier API."""
    if not settings.groq_api_key:
        raise LLMError("GROQ_API_KEY is not configured")
    return _call_openai_compatible(
        url="https://api.groq.com/openai/v1/chat/completions",
        api_key=settings.groq_api_key,
        model=settings.groq_model,
        prompt=prompt,
        system_prompt=system_prompt,
        json_mode=json_mode,
        timeout=timeout,
    )


def call_openrouter(
    prompt: str,
    system_prompt: Optional[str] = None,
    json_mode: bool = False,
    timeout: float = 45.0,
) -> str:
    """Call OpenRouter free models API."""
    if not settings.openrouter_api_key:
        raise LLMError("OPENROUTER_API_KEY is not configured")
    return _call_openai_compatible(
        url="https://openrouter.ai/api/v1/chat/completions",
        api_key=settings.openrouter_api_key,
        model=settings.openrouter_model,
        prompt=prompt,
        system_prompt=system_prompt,
        json_mode=json_mode,
        timeout=timeout,
    )


ProviderFn = Callable[[str, Optional[str], bool, float], str]

PROVIDER_REGISTRY: Dict[str, ProviderFn] = {
    "ollama": call_ollama,
    "gemini": call_gemini,
    "groq": call_groq,
    "openrouter": call_openrouter,
}


def register_provider(name: str, fn: ProviderFn) -> None:
    """Register or override an LLM provider (useful for testing or custom providers)."""
    PROVIDER_REGISTRY[name.lower()] = fn


@overload
def llm(
    prompt: str,
    schema: None = None,
    task: str = "general",
    *,
    system_prompt: Optional[str] = None,
    providers: Optional[List[str]] = None,
    use_cache: bool = True,
    max_retries: int = 2,
    timeout: float = 45.0,
    db_session: Optional[Session] = None,
) -> str: ...


@overload
def llm(
    prompt: str,
    schema: Type[T],
    task: str = "general",
    *,
    system_prompt: Optional[str] = None,
    providers: Optional[List[str]] = None,
    use_cache: bool = True,
    max_retries: int = 2,
    timeout: float = 45.0,
    db_session: Optional[Session] = None,
) -> T: ...


def llm(
    prompt: str,
    schema: Optional[Type[T]] = None,
    task: str = "general",
    *,
    system_prompt: Optional[str] = None,
    providers: Optional[List[str]] = None,
    use_cache: bool = True,
    max_retries: int = 2,
    timeout: float = 45.0,
    db_session: Optional[Session] = None,
) -> str | T:
    """Execute an LLM call across the fallback provider chain with caching and schema validation.

    Args:
        prompt: The user prompt to send.
        schema: Optional Pydantic model class to validate JSON output against.
        task: Logical task name for logging and SQLite caching.
        system_prompt: Optional system instructions.
        providers: Override provider fallback order (defaults to settings.providers).
        use_cache: Whether to check/store results in SQLite `llm_cache`.
        max_retries: Number of retries per provider when JSON validation fails.
        timeout: HTTP timeout in seconds per call.
        db_session: Optional SQLModel session for cache lookup/write.

    Returns:
        Validated Pydantic model instance if `schema` is provided, else raw string.
    """
    active_providers = providers if providers is not None else settings.providers
    input_hash = _compute_input_hash(prompt, system_prompt, schema, task)

    # 1. Check SQLite cache
    if use_cache:
        cached_text = _get_cached_response(input_hash, db_session)
        if cached_text is not None:
            logger.info("LLM cache hit | task=%s | hash=%s", task, input_hash[:10])
            if schema is None:
                return cached_text
            try:
                return schema.model_validate_json(_extract_json_block(cached_text))
            except ValidationError:
                logger.warning("Cached response failed schema validation; re-fetching.")

    # Augment prompt with JSON schema instructions if a Pydantic schema is requested
    effective_prompt = prompt
    if schema is not None:
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        effective_prompt = (
            f"{prompt}\n\n"
            f"Respond ONLY with valid JSON conforming to this JSON Schema:\n{schema_json}"
        )

    errors: List[str] = []

    for provider_name in active_providers:
        p_low = provider_name.lower()
        if p_low == "groq" and not settings.groq_api_key:
            continue
        if p_low == "openrouter" and not settings.openrouter_api_key:
            continue
        if p_low == "ollama" and settings.gemini_api_key and "ollama" not in (providers or []):
            continue
        provider_fn = PROVIDER_REGISTRY.get(p_low)
        if provider_fn is None:
            errors.append(f"{provider_name}: unknown provider")
            continue

        attempt_prompt = effective_prompt
        for attempt in range(1, max_retries + 1):
            try:
                raw_output = provider_fn(
                    attempt_prompt,
                    system_prompt,
                    schema is not None,
                    timeout,
                )
                if schema is not None:
                    json_str = _extract_json_block(raw_output)
                    validated = schema.model_validate_json(json_str)
                    if use_cache:
                        _save_cached_response(
                            task, input_hash, provider_name, json_str, db_session
                        )
                    logger.info(
                        "LLM call succeeded | task=%s | provider=%s | attempt=%d",
                        task,
                        provider_name,
                        attempt,
                    )
                    return validated

                if use_cache:
                    _save_cached_response(
                        task, input_hash, provider_name, raw_output, db_session
                    )
                logger.info(
                    "LLM call succeeded | task=%s | provider=%s | attempt=%d",
                    task,
                    provider_name,
                    attempt,
                )
                return raw_output

            except ValidationError as val_err:
                err_msg = f"{provider_name} (attempt {attempt}) invalid JSON: {val_err}"
                logger.warning("LLM schema validation failed | %s", err_msg)
                errors.append(err_msg)
                # Append correction instruction for retry on the same provider
                attempt_prompt = (
                    f"{effective_prompt}\n\n"
                    f"Previous response failed validation with error:\n{val_err}\n"
                    f"Please fix the JSON and return ONLY valid JSON."
                )
            except Exception as exc:
                err_msg = f"{provider_name} (attempt {attempt}) error: {exc}"
                logger.warning("LLM provider failed | %s", err_msg)
                errors.append(err_msg)
                if attempt < max_retries:
                    time.sleep(0.2 * (2 ** (attempt - 1)))
                else:
                    break

    raise LLMError(f"All LLM providers failed for task '{task}': {'; '.join(errors)}")


def _get_cached_response(input_hash: str, db_session: Optional[Session]) -> Optional[str]:
    try:
        if db_session is not None:
            stmt = select(LLMCache).where(LLMCache.input_hash == input_hash)
            record = db_session.exec(stmt).first()
            return record.response_text if record else None

        with Session(default_engine) as session:
            stmt = select(LLMCache).where(LLMCache.input_hash == input_hash)
            record = session.exec(stmt).first()
            return record.response_text if record else None
    except Exception:
        return None


def _save_cached_response(
    task: str,
    input_hash: str,
    provider: str,
    response_text: str,
    db_session: Optional[Session],
) -> None:
    try:
        if db_session is not None:
            existing = db_session.exec(
                select(LLMCache).where(LLMCache.input_hash == input_hash)
            ).first()
            if existing:
                existing.response_text = response_text
                existing.provider = provider
            else:
                db_session.add(
                    LLMCache(
                        task=task,
                        input_hash=input_hash,
                        provider=provider,
                        response_text=response_text,
                    )
                )
            db_session.commit()
            return

        with Session(default_engine) as session:
            existing = session.exec(
                select(LLMCache).where(LLMCache.input_hash == input_hash)
            ).first()
            if existing:
                existing.response_text = response_text
                existing.provider = provider
            else:
                session.add(
                    LLMCache(
                        task=task,
                        input_hash=input_hash,
                        provider=provider,
                        response_text=response_text,
                    )
                )
            session.commit()
    except Exception as exc:
        logger.debug("Could not write to LLM cache: %s", exc)

