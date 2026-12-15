"""The server.

`gradio.Server` is a FastAPI app with Gradio's API engine bolted in. You get
queueing, streaming, and MCP for free, but you bring your own frontend. That
split is the point: the API is the product, the UI is disposable.
"""

import os
from pathlib import Path

import gradio as gr
import jwt
from fastapi.responses import HTMLResponse
from gradio import Server

import records
from fiberly import solve, solve_from_records, why
from llm import stream_reply
from schema import Request

app = Server()

FRONTEND = Path(__file__).parent / "frontend" / "index.html"

# Week 9: Entra ID signs the operator in before the app, and every request brings its token. With no tenant set,
# as on a laptop, there is no login: nobody is named and every area is open.
TENANT = os.getenv("ENTRA_TENANT_ID")
KEYS = jwt.PyJWKClient(f"https://login.microsoftonline.com/{TENANT}/discovery/v2.0/keys") if TENANT else None


def operator(request: gr.Request | None) -> tuple[str | None, list[str] | None]:
    """Who asks and which areas they may read, from the token's object ID and app roles. A bad token raises."""
    if not TENANT:
        return None, None
    token = ((request.headers.get("authorization") if request else None) or "").removeprefix("Bearer ")
    claims = jwt.decode(token, KEYS.get_signing_key_from_jwt(token).key, algorithms=["RS256"],
                        audience=os.environ["ENTRA_CLIENT_ID"], issuer=f"https://login.microsoftonline.com/{TENANT}/v2.0")
    roles = claims.get("roles", [])
    areas = None if "Fiberly.All" in roles else [r.removeprefix("Fiberly.Area.") for r in roles if r.startswith("Fiberly.Area.")]
    return claims["oid"], areas


# --- The API -----------------------------------------------------------------
# The `-> str` return annotation is REQUIRED. Without it Gradio infers zero
# output components and silently returns nothing. Ask us how we know.


# Week 9: in prod, where Fiberly reads the databases, only the records endpoint and why() are served. The plain chat
# with the model and the nine invented Week 1 buildings stay on the laptop.
DEMO = os.getenv("FIBERLY_SOURCE") != "databases"


def chat(message: str, history: list | None = None, request: gr.Request = None) -> str:
    """Stream a reply to one user message."""
    operator(request)
    yield from stream_reply(message, history)


def answer_fibre_question(message: str, history: list | None = None, request: gr.Request = None) -> str:
    """Answer an operator's question about fibre at an address, an ADM ID or an AAMS request number.

    Returns the Response from schema.py as JSON: the outcome (answered, needs
    clarification, not found, out of scope, error), the Croatian answer, the
    buildings found and at most one next step.
    """
    operator(request)
    return solve(Request(message=message, history=history or [])).model_dump_json()


if DEMO:
    app.api(chat, name="chat")
    app.api(answer_fibre_question, name="answer_fibre_question")


@app.api(name="answer_from_records")
def answer_from_records(message: str, history: list | None = None, request: gr.Request = None) -> str:
    """Answer an operator's fibre question from the FTTH records, and name the records it used.

    message is the operator's text as typed: an ADM ID, an AAMS or card number, or an address
    with street, house number and city. history holds the earlier turns, for a follow-up with
    no ID in it. Returns the Response from schema.py as JSON:
    - "answered": the answer comes only from the records listed in sources (IDs like r0305).
    - "not_found": no record has that ID or that street, number and city; sources is empty.
      Ask the operator to check what they typed instead of calling again with the same input.
    - "needs_clarification": the answer is the one question to put to the operator.
    - "out_of_scope" or "error": nothing to look up, or a technical failure.
    A field no record holds, such as acquisition or the project phase, comes back as not
    recorded, never inferred. buildings stays empty: the records are text, and sources names them.
    """
    who, areas = operator(request)
    return solve_from_records(Request(message=message, history=history or [], operator_id=who, areas=areas)).model_dump_json()


@app.api(name="why")
def explain(at: str = "9999", request: gr.Request = None) -> str:
    """Why Fiberly answered the signed-in operator's last request before `at` (ISO time) as it did: what was asked,
    what it looked up and which records came back, from the log Fiberly writes, with no model call."""
    who, _ = operator(request)
    return why(who, at) if who else "Bez prijave nema objašnjenja: zapis se veže uz operatera."


# --- The frontend ------------------------------------------------------------
# Defining a route at "/" replaces Gradio's default UI with ours.


@app.get("/", response_class=HTMLResponse)
def homepage() -> str:
    return FRONTEND.read_text(encoding="utf-8")


@app.get("/health")
def health() -> dict:
    """Your future ops team will thank you. Load balancers need this."""
    return {"status": "ok", "model": os.getenv("LLM_MODEL", "gpt-4.1-mini")}


if __name__ == "__main__":
    # 0.0.0.0 so the container is reachable from the host. On your laptop this
    # is fine. On a firm network, "reachable from where, exactly?" is the
    # question this challenge wants you to go ask.
    #
    # Read the port rather than hardcoding it, so a machine that already has
    # something on 7860 can move this one without editing code.
    port = int(os.getenv("GRADIO_SERVER_PORT", "7860"))

    # Gradio announces the address it BOUND to, which is 0.0.0.0 -- not an
    # address a browser can open. Windows rejects it outright; macOS and Linux
    # quietly redirect it to localhost, which is why it looks fine on some
    # machines and broken on others. Print the one that always works.
    print(f"\n  Open http://localhost:{port} in your browser\n", flush=True)
    print(f"  Records: {records.CORPUS}{'' if records.CORPUS.exists() else ' is missing, answer_from_records returns error'}\n", flush=True)
    app.launch(server_name="0.0.0.0", server_port=port)
