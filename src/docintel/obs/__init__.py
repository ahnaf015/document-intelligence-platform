"""Observability: tracing that degrades to a no-op when Phoenix isn't installed/configured."""

from docintel.obs.tracing import Tracer, noop_tracer, setup_tracing

__all__ = ["Tracer", "noop_tracer", "setup_tracing"]
