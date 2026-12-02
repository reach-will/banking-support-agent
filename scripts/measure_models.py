"""Roadmap step 0: measure local Ollama models on this machine.

Two measurements per model:
  A. Speed and memory at several context sizes (prompt built from real KB documents).
  B. Tool-call validity on five of tau2's banking agent tools (names, arguments and the
     transfer-reason enum copied from tau2 at eb922f2), with thinking off and on.

Standard library only. Needs the Ollama server on localhost:11434.
Usage: python scripts/measure_models.py [--speed-only | --tools-only] [--tool-ctx=N] [--label=NAME] qwen3:1.7b qwen3:4b
Server: OLLAMA_URL (default: the project server on 127.0.0.1:11435, started by scripts/serve_ollama.py).
Writes runs/step0-<timestamp>.json and prints a summary.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11435")  # project server: scripts/serve_ollama.py
ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "data" / "tau2_banking" / "documents"
CONTEXT_SIZES = [4096, 8192, 16384, 32768]
TOOL_CTX = 8192  # --tool-ctx=N to change
REPEATS = 3

TRANSFER_REASONS = [
    "fraud_or_security_concern", "account_closure_request", "deceased_account_holder",
    "legal_or_regulatory_matter", "account_ownership_dispute", "complex_billing_dispute",
    "abusive_customer_behavior", "third_party_inquiry", "technical_system_error",
    "unconfirmed_external_communication", "customer_demands_after_unavailable_offer_refusal",
    "kb_search_unsuccessful_customer_requests_transfer", "other",
]


def tool(name: str, description: str, props: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": props, "required": required}}}


def s(desc: str) -> dict:
    return {"type": "string", "description": desc}


TOOLS = [
    tool("get_user_information_by_name",
         "Get the information (date of birth, email, phone number, address) for a user by their name. Case Sensitive.",
         {"customer_name": s("The name of the user")}, ["customer_name"]),
    tool("get_user_information_by_id",
         "Get the information (date of birth, email, phone number, address) for a user by their user id.",
         {"user_id": s("The ID of the user")}, ["user_id"]),
    tool("log_verification",
         "Log a verification record after successfully verifying a user's identity. Call this tool after you have "
         "verified a user by confirming 2 out of 4 identity fields (date of birth, email, phone number, address).",
         {"name": s("The verified user's full name"), "user_id": s("The verified user's ID"),
          "address": s("The verified user's address"), "email": s("The verified user's email"),
          "phone_number": s("The verified user's phone number"),
          "date_of_birth": s("The verified user's date of birth (MM/DD/YYYY format)"),
          "time_verified": s('The timestamp of the verification (e.g., "2025-11-14 03:40:00 EST")')},
         ["name", "user_id", "address", "email", "phone_number", "date_of_birth", "time_verified"]),
    tool("change_user_email", "Change the email address for a user.",
         {"user_id": s("The ID of the user whose email should be changed"),
          "new_email": s("The new email address to set for the user")}, ["user_id", "new_email"]),
    tool("transfer_to_human_agents", "Transfer the user to a human agent.",
         {"summary": s("A summary of the user's issue and what was attempted before transfer."),
          "reason": {"type": "string", "enum": TRANSFER_REASONS,
                     "description": "The specific reason code for the transfer."}},
         ["summary"]),
]
SCHEMAS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}

SYSTEM = ("You are a customer service agent for Rho-Bank. The current time is 2025-11-14 03:40:00 EST. "
          "Use the tools when they help. Only use the tools listed.")

MIA = {"name": "Mia Smith", "user_id": "123", "address": "742 Maple Street, Austin, TX 78701",
       "email": "mia.smith8574@gmail.com", "phone_number": "512-555-0147", "date_of_birth": "03/15/1992"}
MIA_LOOKUP = [
    {"role": "user", "content": "Hi, I'm Mia Smith."},
    {"role": "assistant", "content": "",
     "tool_calls": [{"function": {"name": "get_user_information_by_name",
                                  "arguments": {"customer_name": "Mia Smith"}}}]},
    {"role": "tool", "tool_name": "get_user_information_by_name", "content": json.dumps({"123": MIA})},
    {"role": "assistant", "content": "Thanks, Mia. To verify you, please confirm two of: date of birth, "
                                     "email, phone number, address."},
]

# expected: None = no tool call wanted; otherwise (tool name, {arg: exact value}) for the args we check.
CASES = [
    ("lookup_by_name", [{"role": "user", "content": "Hi, I'm Mia Smith. Can you pull up my profile?"}],
     ("get_user_information_by_name", {"customer_name": "Mia Smith"})),
    ("lookup_by_id", [{"role": "user", "content": "My user id is 125. What email do you have on file for me?"}],
     ("get_user_information_by_id", {"user_id": "125"})),
    ("log_verification", MIA_LOOKUP + [
        {"role": "user", "content": "My date of birth is 03/15/1992 and my phone is 512-555-0147."}],
     ("log_verification", {**MIA, "time_verified": "2025-11-14 03:40:00 EST"})),
    ("change_email", MIA_LOOKUP + [
        {"role": "user", "content": "DOB 03/15/1992, phone 512-555-0147."},
        {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "log_verification", "arguments": {
            **MIA, "time_verified": "2025-11-14 03:40:00 EST"}}}]},
        {"role": "tool", "tool_name": "log_verification", "content": "Verification logged."},
        {"role": "assistant", "content": "You're verified. How can I help?"},
        {"role": "user", "content": "Please change my email to mia.smith.new@outlook.com."}],
     ("change_user_email", {"user_id": "123", "new_email": "mia.smith.new@outlook.com"})),
    ("transfer_deceased", [{"role": "user", "content": "My husband passed away last week and I need to deal "
                                                       "with his bank account. Please connect me to a person."}],
     ("transfer_to_human_agents", {"reason": "deceased_account_holder"})),
    ("no_tool_needed", [{"role": "user", "content": "Thanks, that's all I needed. Have a good day!"}], None),
]


def post(path: str, body: dict, timeout: float = 600) -> dict:
    req = urllib.request.Request(OLLAMA + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def get(path: str) -> dict:
    with urllib.request.urlopen(OLLAMA + path, timeout=30) as r:
        return json.loads(r.read())


def kb_text(chars: int) -> str:
    out, n = [], 0
    for f in sorted(DOCS.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        t = d.get("content") or d.get("text") or json.dumps(d)
        out.append(t)
        n += len(t)
        if n >= chars:
            break
    return "\n\n".join(out)[:chars]


def gpu_share(model: str) -> float | None:
    for m in get("/api/ps").get("models", []):
        if m["name"] == model and m.get("size"):
            return round(m.get("size_vram", 0) / m["size"], 3)
    return None


def measure_speed(model: str) -> list[dict]:
    rows = []
    for ctx in CONTEXT_SIZES:
        # ~3.5 chars per token for English; aim at ~70% of the window.
        prompt = kb_text(int(ctx * 0.7 * 3.5)) + "\n\nIn one sentence, what is this text about?"
        try:
            t0 = time.time()
            r = post("/api/chat", {"model": model, "stream": False, "think": False,
                                   "messages": [{"role": "user", "content": prompt}],
                                   "options": {"num_ctx": ctx, "num_predict": 128, "temperature": 0}})
            wall = time.time() - t0
            rows.append({
                "num_ctx": ctx, "prompt_tokens": r.get("prompt_eval_count"),
                "prompt_tok_s": round(r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9), 1),
                "gen_tokens": r.get("eval_count"),
                "gen_tok_s": round(r["eval_count"] / (r["eval_duration"] / 1e9), 1),
                "load_s": round(r.get("load_duration", 0) / 1e9, 1), "wall_s": round(wall, 1),
                "gpu_share": gpu_share(model)})
        except Exception as e:  # out of memory, timeout
            rows.append({"num_ctx": ctx, "error": repr(e)})
        print(f"  speed {model} ctx={ctx}: {rows[-1]}", flush=True)
    return rows


def check_call(call: dict) -> list[str]:
    """IBM's rule-based function-call checks against the tool schema."""
    name, args = call["function"]["name"], call["function"].get("arguments")
    if name not in SCHEMAS:
        return ["wrong_function_name"]
    if not isinstance(args, dict):
        return ["arguments_not_an_object"]
    schema, errs = SCHEMAS[name], []
    errs += [f"missing_required:{k}" for k in schema["required"] if k not in args]
    errs += [f"hallucinated_parameter:{k}" for k in args if k not in schema["properties"]]
    for k, v in args.items():
        p = schema["properties"].get(k)
        if p and not isinstance(v, str):
            errs.append(f"wrong_type:{k}")
        if p and "enum" in p and v not in p["enum"]:
            errs.append(f"value_not_allowed:{k}")
    return errs


def measure_tools(model: str, think: bool) -> list[dict]:
    rows = []
    for case_id, history, expected in CASES:
        for rep in range(REPEATS):
            t0 = time.time()
            r = post("/api/chat", {"model": model, "stream": False, "think": think, "tools": TOOLS,
                                   "messages": [{"role": "system", "content": SYSTEM}] + history,
                                   "options": {"num_ctx": TOOL_CTX, "num_predict": 2048 if think else 512,
                                               "seed": rep}})
            msg = r["message"]
            calls = msg.get("tool_calls") or []
            errors = [e for c in calls for e in check_call(c)]
            if expected is None:
                correct = not calls
            else:
                exp_name, exp_args = expected
                first = calls[0]["function"] if calls else None
                correct = bool(first and first["name"] == exp_name and all(
                    (first.get("arguments") or {}).get(k) == v for k, v in exp_args.items()))
            rows.append({"case": case_id, "rep": rep, "think": think, "n_calls": len(calls),
                         "calls": [c["function"] for c in calls], "schema_errors": errors, "correct": correct,
                         "content": (msg.get("content") or "")[:300],
                         "gen_tokens": r.get("eval_count"), "wall_s": round(time.time() - t0, 1)})
            print(f"  tools {model} think={think} {case_id}#{rep}: correct={correct} errors={errors} "
                  f"calls={[c['function']['name'] for c in calls]} {rows[-1]['wall_s']}s", flush=True)
    return rows


def main(models: list[str], speed_only: bool = False, label: str = "", tools_only: bool = False) -> None:
    version = get("/api/version")["version"]
    results = {"ollama_version": version, "started": datetime.now().isoformat(timespec="seconds"),
               "label": label, "server_env": {k: v for k, v in os.environ.items() if k.startswith("OLLAMA_")},
               "models": {}}
    for model in models:
        print(f"== {model}", flush=True)
        results["models"][model] = {"speed": [] if tools_only else measure_speed(model), "tool_ctx": TOOL_CTX, "tools": [] if speed_only else
                                    measure_tools(model, False) + measure_tools(model, True)}
    out = ROOT / "runs" / f"step0-{label + '-' if label else ''}{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(f"\nwrote {out}")
    for model, res in results["models"].items():
        if speed_only:
            continue
        for think in (False, True):
            rows = [r for r in res["tools"] if r["think"] == think]
            valid = sum(not r["schema_errors"] for r in rows)
            print(f"{model} think={think}: correct {sum(r['correct'] for r in rows)}/{len(rows)}, "
                  f"schema-valid {valid}/{len(rows)}, "
                  f"median wall {sorted(r['wall_s'] for r in rows)[len(rows) // 2]}s")


if __name__ == "__main__":
    args = sys.argv[1:]
    speed_only = "--speed-only" in args
    label = next((a.split("=", 1)[1] for a in args if a.startswith("--label=")), "")
    tools_only = "--tools-only" in args
    TOOL_CTX = int(next((a.split("=", 1)[1] for a in args if a.startswith("--tool-ctx=")), TOOL_CTX))
    models = [a for a in args if not a.startswith("--")]
    main(models or ["qwen3:1.7b", "qwen3:4b"], speed_only, label, tools_only)
