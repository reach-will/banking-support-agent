"""How often leaderboard models solve each banking scenario.

Reads the per-run rewards that τ²-bench publishes for its leaderboard models
(public bucket ``sierra-tau-bench-public``, one ``results.json`` per model) and
writes, per scenario, the share of runs that passed and how many models passed it
at least once. Used to pick starting scenarios and to see how noisy each one is.

Usage:  python scripts/leaderboard_difficulty.py
Writes runs/leaderboard-difficulty.json and prints the easiest and hardest scenarios.
Results are as published; runs made before τ²-bench v1.0.1's grading fixes
(July 2026) may be scored under the older rules.
"""

from __future__ import annotations

import gzip
import json
import re
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BUCKET = "https://sierra-tau-bench-public.s3.us-west-2.amazonaws.com"
OUT = Path(__file__).resolve().parents[1] / "runs" / "leaderboard-difficulty.json"


def fetch(url: str) -> bytes:
    raw = urllib.request.urlopen(url, timeout=60).read()
    try:
        return gzip.decompress(raw)
    except OSError:
        return raw


def submissions() -> list[str]:
    listing = fetch(f"{BUCKET}/?list-type=2&prefix=submissions/&delimiter=/&max-keys=1000").decode()
    return re.findall(r"<Prefix>submissions/([^<]+)/</Prefix>", listing)


def banking_results(name: str) -> tuple[str, list[dict]] | None:
    try:
        data = json.loads(fetch(f"{BUCKET}/submissions/{name}/trajectories/banking_knowledge/results.json"))
    except Exception:  # noqa: BLE001 - most submissions have no banking runs
        return None
    return name, data.get("simulation_index", [])


def main() -> None:
    with ThreadPoolExecutor(16) as pool:
        found = [r for r in pool.map(banking_results, submissions()) if r]

    runs: dict[str, list[float]] = defaultdict(list)
    models_passed: dict[str, set[str]] = defaultdict(set)
    for name, index in found:
        for sim in index:
            reward = sim.get("reward")
            if reward is None:
                continue
            runs[sim["task_id"]].append(reward)
            if reward >= 1.0:
                models_passed[sim["task_id"]].add(name)

    table = {
        task: {
            "runs": len(rewards),
            "pass_rate": round(sum(r >= 1.0 for r in rewards) / len(rewards), 3),
            "models_passed": len(models_passed[task]),
        }
        for task, rewards in sorted(runs.items())
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(
        json.dumps({"models": sorted(n for n, _ in found), "tasks": table}, indent=1), encoding="utf-8"
    )

    ranked = sorted(table.items(), key=lambda kv: -kv[1]["pass_rate"])
    print(f"{len(found)} models, {len(table)} scenarios\n\nEasiest:")
    for task, row in ranked[:15]:
        print(f"  {task}  pass {row['pass_rate']:.0%} of {row['runs']} runs, {row['models_passed']} models")
    never = [t for t, row in table.items() if row["models_passed"] == 0]
    print(f"\nNever passed by any model: {', '.join(never) or 'none'}")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
