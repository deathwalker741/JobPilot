"""LLM provider wrapper and structured prompts."""

from app.llm.client import LLMError, llm, register_provider

__all__ = ["LLMError", "llm", "register_provider"]
