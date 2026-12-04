"""Run the agent on scenarios and print one row per run.

Usage:
  python -m bankagent.run --tasks task_036 task_076 --customer scripted
  python -m bankagent.run --scripted-all            # every scenario with scripted messages
  python -m bankagent.run --scripted-all --guardrail  # with the identity guardrail

Needs an Ollama server (python scripts/serve_ollama.py) and the retrieval extra.
Writes runs/agent-<timestamp>/<task>-<trial>.json (full transcript, grade,
checklist, tool-call problems, searches, token use) and summary.json.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime

from bankagent.data import DATA, ROOT
from bankagent.models.ollama import OllamaModel
from bankagent.simulation import ScriptedCustomer, run_conversation


def build_retriever():
    from bankagent.retrieval.bm25 import BM25Retriever
    from bankagent.retrieval.corpus import load_documents
    from bankagent.retrieval.dense import DenseRetriever
    from bankagent.retrieval.hybrid import HybridRetriever

    docs = load_documents()
    return HybridRetriever([BM25Retriever(docs), DenseRetriever(docs)]), docs


def main() -> None:
    scripts = {k: v for k, v in json.loads((DATA / "scripted_customers.json").read_text(encoding="utf-8")).items()
               if not k.startswith("_")}
    p = argparse.ArgumentParser()
    p.add_argument("--tasks", nargs="*", default=[])
    p.add_argument("--scripted-all", action="store_true")
    p.add_argument("--model", default="qwen3:1.7b")
    p.add_argument("--think", action="store_true")
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--num-ctx", type=int, default=16384)
    p.add_argument("--guardrail", action="store_true", help="block data changes until the customer is verified")
    args = p.parse_args()

    tasks = sorted(scripts) if args.scripted_all else args.tasks
    missing = [t for t in tasks if t not in scripts]
    if missing:
        p.error(f"no scripted customer for {', '.join(missing)}; the simulated customer comes later")

    retriever, docs = build_retriever()
    out_dir = ROOT / "runs" / f"agent-{datetime.now():%Y%m%d-%H%M%S}"
    out_dir.mkdir(parents=True)
    rows = []
    header = f"{'task':<10}{'trial':>6}{'pass':>6}{'progress':>10}{'breaks':>7}{'refused':>8}{'call errs':>10}{'searches':>9}{'tokens in':>10}{'max ctx':>8}{'secs':>7}  end"
    print(header + "\n" + "-" * len(header), flush=True)
    for task_id in tasks:
        for trial in range(args.trials):
            model = OllamaModel(args.model, think=args.think, seed=trial, num_ctx=args.num_ctx)
            run = run_conversation(task_id, model, ScriptedCustomer(scripts[task_id]), retriever, docs, top_k=args.top_k,
                                   guardrail=args.guardrail)
            (out_dir / f"{task_id}-{trial}.json").write_text(json.dumps(run, indent=1, default=str), encoding="utf-8")
            u = run["usage"]
            row = {"task": task_id, "trial": trial, "passed": run["passed"], "progress": run["progress"],
                   "call_problems": len(run["call_problems"]),
                   "rule_breaks": len(run["rule_breaks"]), "refusals": len(run["refusals"]), "searches": len(run["searches"]),
                   "input_tokens": u["input_tokens"], "max_input_tokens": u["max_input_tokens"],
                   "seconds": u["wall_seconds"], "termination": run["termination"]}
            rows.append(row)
            print(f"{task_id:<10}{trial:>6}{str(run['passed']):>6}{run['progress']:>10.2f}{row['rule_breaks']:>7}{row['refusals']:>8}{row['call_problems']:>10}"
                  f"{row['searches']:>9}{u['input_tokens']:>10}{u['max_input_tokens']:>8}{u['wall_seconds']:>7.0f}  {run['termination']}",
                  flush=True)
    (out_dir / "summary.json").write_text(
        json.dumps({"model": args.model, "think": args.think, "top_k": args.top_k, "guardrail": args.guardrail,
                    "rows": rows}, indent=1), encoding="utf-8")
    print(f"\nwrote {out_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
