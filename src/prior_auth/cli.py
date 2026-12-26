from __future__ import annotations

import argparse
import json
import sys

from .evals import STRATEGIES, load, score, table
from .llm import ROOT, Caller
from .requests import write


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="prior-auth")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--set", required=True, choices=["dev", "heldout", "fresh"])
    g.add_argument("--good", type=int, required=True)
    g.add_argument("--bad", type=int, required=True)
    g.add_argument("--seed", type=int, default=1)
    e = sub.add_parser("eval")
    e.add_argument("--set", required=True)
    e.add_argument("--strategy", nargs="+", default=list(STRATEGIES), choices=list(STRATEGIES))
    e.add_argument("--mode", default="auto", choices=["auto", "replay"])
    e.add_argument("--limit", type=float, default=2.0, help="most to spend on new calls, in dollars")
    a = ap.parse_args()
    if a.cmd == "generate":
        write(a.set, a.good, a.bad, a.seed, ROOT / "data")
        return
    caller = Caller(ROOT / f"evals/cassettes/{a.set}.jsonl", a.mode, a.limit)
    rows = load(ROOT / f"data/{a.set}.jsonl")
    results = [score(rows, caller, s) for s in a.strategy]
    print(f"spent on new calls: ${caller.budget.spent:.3f}")
    for r in results:
        for x in r["rows"]:
            if x["want"] != x["got"]:
                print(r["strategy"], x["id"], f"should {x['want']}", x["trap"] or x["notes"], [y["criterion"] + ": " + y["detail"] for y in x["reasons"]][:2])
    print(table(results))
    (ROOT / f"evals/{a.set}_results.json").write_text(json.dumps(results, indent=1), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
