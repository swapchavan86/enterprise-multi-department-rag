"""Per-request model usage accounting and optional OpenTelemetry spans."""
import contextlib
import logging
from contextvars import ContextVar

from opentelemetry import trace

from backend.config import settings

logger = logging.getLogger("telemetry")
tracer = trace.get_tracer("rag")
_usage: ContextVar[list | None] = ContextVar("model_usage", default=None)


def configure_tracing() -> None:
    if not settings.OTEL_CONSOLE_EXPORT:
        return
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
    provider = TracerProvider()
    provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)


@contextlib.contextmanager
def track_usage():
    """Collect the model calls made inside this block, including ones run in worker threads."""
    calls: list[dict] = []
    token = _usage.set(calls)
    try:
        yield calls
    finally:
        _usage.reset(token)


def record_model_call(model: str, input_tokens: int, output_tokens: int, latency_ms: float) -> None:
    call = {"model": model, "input_tokens": input_tokens, "output_tokens": output_tokens,
            "latency_ms": round(latency_ms, 1)}
    calls = _usage.get()
    if calls is not None:
        calls.append(call)
    logger.info("model_call_completed", extra=call)


def summarize(calls: list[dict]) -> dict:
    input_tokens = sum(call["input_tokens"] for call in calls)
    output_tokens = sum(call["output_tokens"] for call in calls)
    summary = {"model_calls": len(calls), "input_tokens": input_tokens, "output_tokens": output_tokens,
               "model_latency_ms": round(sum(call["latency_ms"] for call in calls), 1)}
    prices = (settings.LLM_INPUT_COST_PER_MTOK, settings.LLM_OUTPUT_COST_PER_MTOK)
    if None not in prices:
        summary["estimated_cost_usd"] = round(
            (input_tokens * prices[0] + output_tokens * prices[1]) / 1_000_000, 6)
    return summary
