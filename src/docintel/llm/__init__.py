"""The LLM layer: one provider interface, two vendors + a mock, pricing, and a factory.

Nothing above this package imports a vendor SDK; everything speaks ``LLMResult``.
"""

from docintel.llm.base import LLMProvider, LLMResult, Usage
from docintel.llm.factory import build_provider
from docintel.llm.mock import MockProvider, Responder, all_absent
from docintel.llm.pricing import cost_usd, is_known

__all__ = [
    "LLMProvider",
    "LLMResult",
    "MockProvider",
    "Responder",
    "Usage",
    "all_absent",
    "build_provider",
    "cost_usd",
    "is_known",
]
