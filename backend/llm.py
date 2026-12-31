"""Anthropic Claude chat adapter; Gemini is used for embeddings and vision extraction."""
import time

from anthropic import Anthropic

from backend.config import settings
from backend.telemetry import record_model_call, tracer


def generate_text(system_prompt: str, user_message: str, max_tokens: int = 2048,
                  json_schema: dict | None = None) -> str:
    options = {}
    if json_schema:
        options["output_config"] = {"format": {"type": "json_schema", "schema": json_schema}}
    started = time.perf_counter()
    with tracer.start_as_current_span("llm.generate"):
        response = Anthropic(api_key=settings.ANTHROPIC_API_KEY).messages.create(
            model=settings.LLM_MODEL,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
            **options,
        )
    usage = getattr(response, "usage", None)
    record_model_call(
        settings.LLM_MODEL,
        getattr(usage, "input_tokens", 0) or 0,
        getattr(usage, "output_tokens", 0) or 0,
        (time.perf_counter() - started) * 1000,
    )
    result = "\n".join(
        block.text for block in response.content
        if getattr(block, "type", None) == "text" and hasattr(block, "text")
    ).strip()
    if not result:
        raise RuntimeError("anthropic returned an empty model response.")
    return result
