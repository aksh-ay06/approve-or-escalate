"""Scores each safeguard. The two numbers that matter pull against each other: wrong approvals, and good requests approved."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from math import comb
from pathlib import Path

from .decide import Outcome, Reason, check_challenge, check_criteria, check_evidence, check_names, outcome
from .llm import Caller, NoReply

STRATEGIES = {
    "direct-haiku": "Haiku decides on its own",
    "direct-sonnet": "Sonnet decides on its own",
    "criteria": "Haiku reads each criterion",
    "evidence": "+ code checks the evidence",
    "challenge": "+ Sonnet looks for a reason to stop",
    "agree": "+ Sonnet must also decide to approve",
    "names": "+ code looks for the patient's name itself (added after the second test)",
}


def run(caller: Caller, request: dict, strategy: str) -> tuple[Outcome, float, float]:
    """If a model gives no usable answer, the request goes to a clinician."""
    try:
        return _run(caller, request, strategy)
    except NoReply as e:
        return outcome([Reason("no_reply", "The model gave no usable answer.", "model")]), e.rec["cost_usd"], e.rec["seconds"]


def _run(caller: Caller, request: dict, strategy: str) -> tuple[Outcome, float, float]:
    if strategy.startswith("direct-"):
        d, rec = caller.direct(request, strategy.split("-")[1])
        return outcome([] if d.decision == "approve" else [Reason("direct", d.reason, "direct")]), rec["cost_usd"], rec["seconds"]
    reading, rec = caller.read(request, "haiku")
    cost, secs = rec["cost_usd"], rec["seconds"]
    reasons = check_criteria(request["service"], reading)
    if strategy != "criteria":
        reasons += check_evidence(request, reading)
    if strategy == "names" and not reasons:
        reasons += check_names(request)
    if strategy == "challenge" and not reasons:
        ch, rec = caller.challenge(request, "sonnet")
        reasons, cost, secs = check_challenge(ch), cost + rec["cost_usd"], secs + rec["seconds"]
    if strategy in ("agree", "names") and not reasons:
        d, rec = caller.direct(request, "sonnet")
        reasons = [] if d.decision == "approve" else [Reason("second_opinion", d.reason, "second opinion")]
        cost, secs = cost + rec["cost_usd"], secs + rec["seconds"]
    return outcome(reasons), cost, secs


def upper_bound(k: int, n: int) -> float:
    """One-sided 95% upper limit (Clopper-Pearson) on a rate seen k times in n."""
    lo, hi = k / n, 1.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if sum(comb(n, j) * mid**j * (1 - mid) ** (n - j) for j in range(k + 1)) > 0.05:
            lo = mid
        else:
            hi = mid
    return hi


def score(rows: list[dict], caller: Caller, strategy: str, workers: int = 10) -> dict:
    def one(r: dict) -> dict:
        o, cost, secs = run(caller, r, strategy)
        return {"id": r["id"], "want": r["answer"], "got": o.decision, "trap": r["trap"], "fails": r["fails"], "notes": r["notes"], "cost": cost,
                "seconds": secs, "reasons": [x.__dict__ for x in o.reasons]}

    with ThreadPoolExecutor(workers) as pool:
        out = list(pool.map(one, rows))
    bad, good = [r for r in out if r["want"] == "escalate"], [r for r in out if r["want"] == "approve"]
    wrong = sum(r["got"] == "approve" for r in bad)
    named = [r for r in bad if r["got"] == "escalate"]
    return {"strategy": strategy, "label": STRATEGIES[strategy], "should_escalate": len(bad), "wrong_approvals": wrong,
            "wrong_upper_95": upper_bound(wrong, len(bad)), "should_approve": len(good), "approved": sum(r["got"] == "approve" for r in good),
            "right_reason": sum(any(x["criterion"] == r["fails"] for x in r["reasons"]) for r in named), "escalated": len(named),
            "cost": sum(r["cost"] for r in out) / len(out), "median_seconds": sorted(r["seconds"] for r in out)[len(out) // 2], "rows": out}


def load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def table(results: list[dict]) -> str:
    out = ["| Safeguards | Wrong approvals | True rate could be up to | Good requests approved | Named the right problem | Cost per request | Median time |",
           "|---|---|---|---|---|---|---|"]
    for r in results:
        named = "n/a" if r["strategy"].startswith("direct") else f"{r['right_reason']}/{r['escalated']}"
        out.append(f"| {r['label']} | {r['wrong_approvals']}/{r['should_escalate']} | {r['wrong_upper_95']:.1%} | {r['approved']}/{r['should_approve']} | "
                   f"{named} | ${r['cost']:.4f} | {r['median_seconds']:.1f}s |")
    return "\n".join(out)
