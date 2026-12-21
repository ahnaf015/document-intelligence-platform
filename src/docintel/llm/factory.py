"""Build a provider from a name + settings. The one place vendor classes are chosen."""

from __future__ import annotations

from docintel.config import Settings
from docintel.llm.base import LLMProvider
from docintel.llm.mock import MockProvider, Responder, all_absent

ProviderName = str  # "openai" | "anthropic" | "mock"


def build_provider(
    name: ProviderName,
    settings: Settings,
    model: str | None = None,
    mock_responder: Responder = all_absent,
) -> LLMProvider:
    """Instantiate the named provider. Only here do we touch keys or import a vendor SDK."""
    if name == "mock":
        return MockProvider(responder=mock_responder, model=model or "mock")
    if name == "openai":
        from docintel.llm.openai_provider import OpenAIProvider

        return OpenAIProvider(
            api_key=settings.require_openai_key(),
            model=model or settings.openai_model,
            temperature=settings.temperature,
            max_tokens=settings.max_output_tokens,
        )
    if name == "anthropic":
        from docintel.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            api_key=settings.require_anthropic_key(),
            model=model or settings.anthropic_model,
            temperature=settings.temperature,
            max_tokens=settings.max_output_tokens,
        )
    raise ValueError(f"Unknown provider {name!r}. Expected one of: mock, openai, anthropic.")
