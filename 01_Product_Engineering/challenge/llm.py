"""The model call.

One function, one job: take a conversation, stream back the assistant's reply.

Everything provider-specific lives in environment variables, so switching from
OpenAI to Azure to a self-hosted model is a config change, not a code change.
That property matters more than it looks like it does right now -- see the
"Where does this live?" section of the README.
"""

import json
import os

from litellm import completion, token_counter

# LiteLLM picks the provider from the model string:
#   "gpt-4.1-mini"                    -> OpenAI
#   "azure/my-deployment"             -> Azure OpenAI
#   "anthropic/claude-sonnet-5"       -> Anthropic
#   "ollama/llama3.2"                 -> a model running on your laptop
#   "openai/my-model" + LLM_API_BASE  -> any OpenAI-compatible server (vLLM, LM Studio, ...)
MODEL = os.getenv("LLM_MODEL", "gpt-4.1-mini")
API_BASE = os.getenv("LLM_API_BASE")  # only needed for self-hosted / gateway endpoints
EXTRA_HEADERS = json.loads(os.getenv("LLM_EXTRA_HEADERS") or "{}")
# Week 8: provider switches like Ollama's {"think": false} go through the environment too, so the code stays the same.
EXTRA_ARGS = json.loads(os.getenv("LLM_EXTRA_ARGS") or "{}")
# Week 8: the parser can run on its own model (the fine-tune) while the answers stay on LLM_MODEL.
# Only the parser sends a schema, so that is how a call is told apart.
PARSE_MODEL = os.getenv("LLM_PARSE_MODEL")
PARSE_ARGS = json.loads(os.getenv("LLM_PARSE_EXTRA_ARGS") or "{}")

SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "You are a helpful assistant. Be concise and concrete.",
)


def build_messages(message: str, history: list[dict] | None = None) -> list[dict]:
    """The exact message list the model receives: system prompt, history, new turn.

    `history` is a list of {"role": ..., "content": ...} dicts. We rebuild the
    full message list on every turn -- the model is stateless, so the
    conversation only exists because we keep sending it.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history or [])
    messages.append({"role": "user", "content": message})
    return messages


def count_tokens(message: str, history: list[dict] | None = None) -> int:
    """Count the prompt tokens this turn would cost, without calling the model.

    Counts the same list `stream_reply` sends, system prompt and per-message
    overhead included, so the number matches what you would be billed for on
    the input side.

    It is only exact when LiteLLM knows the model's tokenizer. For models it
    cannot map (many Ollama, Anthropic, and self-hosted model strings) it falls
    back to an OpenAI tokenizer, which makes the result an estimate.
    """
    return token_counter(model=MODEL, messages=build_messages(message, history))


def complete(system: str, messages: list[dict], max_tokens: int = 2000, schema: dict | None = None) -> tuple[str, dict]:
    """One call without streaming. Returns the text, the token counts the provider reported and the price in $.
    With a schema the provider can only return JSON that fits it (Anthropic structured output, Ollama's format)."""
    model, extra = (PARSE_MODEL, PARSE_ARGS) if schema and PARSE_MODEL else (MODEL, EXTRA_ARGS)
    kwargs = {
        "model": model,
        "messages": [{"role": "system", "content": system}, *messages],
        "max_tokens": max_tokens,
        "timeout": 60,
    }
    if schema:
        kwargs["response_format"] = {"type": "json_schema", "json_schema": {"name": "reply", "schema": schema, "strict": True}}
    if API_BASE:
        kwargs["api_base"] = API_BASE
    if EXTRA_HEADERS:
        kwargs["extra_headers"] = EXTRA_HEADERS

    response = completion(**kwargs, **extra)
    usage = {"in": response.usage.prompt_tokens, "out": response.usage.completion_tokens,
             "usd": response._hidden_params.get("response_cost") or 0.0}
    return response.choices[0].message.content or "", usage


def stream_reply(message: str, history: list[dict] | None = None):
    """Yield the assistant's reply as it arrives, one growing string at a time."""
    messages = build_messages(message, history)

    kwargs = {"model": MODEL, "messages": messages, "stream": True}
    if API_BASE:
        kwargs["api_base"] = API_BASE
    if EXTRA_HEADERS:
        kwargs["extra_headers"] = EXTRA_HEADERS

    reply = ""
    for chunk in completion(**kwargs):
        piece = chunk.choices[0].delta.content
        if piece:
            reply += piece
            yield reply
