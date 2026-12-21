"""Tracing with a no-op default.

Phoenix/OpenTelemetry is an optional extra. When it isn't installed or isn't configured, ``setup_tracing``
returns a ``NoopTracer`` whose ``span`` is a do-nothing context manager — so the extractor can wrap every
call in ``tracer.span(...)`` unconditionally and the test suite never needs the obs stack. When the extra
is present and an endpoint is set, we register the OTel span exporter and attach OpenInference attributes.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Protocol


class Tracer(Protocol):
    """Minimal tracing surface used by the extractor."""

    def span(self, name: str, **attributes: Any) -> Any:
        """A context manager for one traced unit of work."""
        ...


class NoopTracer:
    """Does nothing; keeps call sites unconditional."""

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[None]:
        yield None


def noop_tracer() -> NoopTracer:
    return NoopTracer()


def setup_tracing(endpoint: str | None, enabled: bool, project_name: str = "docintel") -> Tracer:
    """Return a real tracer if Phoenix is installed, configured, and enabled; else a no-op.

    Kept defensive on purpose: a missing optional dependency or a down collector must never break a run.
    """
    if not enabled or not endpoint:
        return NoopTracer()
    try:  # pragma: no cover - requires the optional 'obs' extra + a running collector
        from openinference.instrumentation.anthropic import AnthropicInstrumentor
        from openinference.instrumentation.openai import OpenAIInstrumentor
        from phoenix.otel import register

        tracer_provider = register(project_name=project_name, endpoint=endpoint)
        OpenAIInstrumentor().instrument(tracer_provider=tracer_provider)
        AnthropicInstrumentor().instrument(tracer_provider=tracer_provider)
        return _OtelTracer(tracer_provider.get_tracer(__name__))
    except Exception:  # noqa: BLE001 - tracing is best-effort; fall back silently
        return NoopTracer()


class _OtelTracer:  # pragma: no cover - requires the optional 'obs' extra
    def __init__(self, tracer: Any):
        self._tracer = tracer

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[None]:
        with self._tracer.start_as_current_span(name) as span:
            for k, v in attributes.items():
                span.set_attribute(k, v)
            yield None
