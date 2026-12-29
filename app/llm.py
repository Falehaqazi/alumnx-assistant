"""One small wrapper around Gemini. Every call goes through ask(), so every token is counted."""
import json
import logging
import time
from dataclasses import dataclass, field

from google import genai
from google.genai import types

from . import config


log = logging.getLogger("uvicorn.error")  # shows in the server's log


class ModelUnavailable(Exception):
    """No key, over budget, or Gemini did not give a usable reply."""


@dataclass
class Usage:
    stage: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


@dataclass
class TokenLog:
    """Collects the calls made for one user message."""
    calls: list[Usage] = field(default_factory=list)


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = config.PRICES.get(model, config.PRICES["gemini-3.5-flash-lite"])
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


_client = None


def client():
    global _client
    if not config.GEMINI_API_KEY:
        raise ModelUnavailable("GEMINI_API_KEY is not set")
    if _client is None:
        _client = genai.Client(api_key=config.GEMINI_API_KEY, http_options=types.HttpOptions(timeout=30_000))  # 30 seconds
    return _client


def ask(stage: str, instructions: str, prompt: str, schema, tokens: TokenLog):
    """Ask Gemini for an answer in a fixed shape (a pydantic class) and record its tokens."""
    settings = types.GenerateContentConfig(
        system_instruction=instructions,
        response_mime_type="application/json",
        response_schema=schema,
        max_output_tokens=4000,  # room for the model's thinking as well as the answer
    )
    gemini, problem = client(), None
    for attempt in range(2):
        if attempt:
            time.sleep(1.5)
        try:
            reply = gemini.models.generate_content(
                model=config.GEMINI_MODEL, contents=prompt, config=settings
            )
        except Exception as error:  # rate limit, timeout or server error: try once more
            problem = error
            continue
        used = reply.usage_metadata
        tokens_in = (used.prompt_token_count or 0) if used else 0
        # Thinking tokens are billed as output, so they are counted as output.
        tokens_out = ((used.candidates_token_count or 0) + (used.thoughts_token_count or 0)) if used else 0
        tokens.calls.append(
            Usage(stage, config.GEMINI_MODEL, tokens_in, tokens_out, cost(config.GEMINI_MODEL, tokens_in, tokens_out))
        )
        try:
            return schema.model_validate(json.loads(reply.text))
        except Exception as error:  # cut off or badly formed reply
            problem = error
    # Only the kind of error is logged, because its full text could hold part of a message.
    log.warning("Gemini failed at %s: %s %s", stage, type(problem).__name__, getattr(problem, "code", ""))
    raise ModelUnavailable(type(problem).__name__)
