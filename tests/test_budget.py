import threading
from types import SimpleNamespace as NS

import pytest

from prior_auth.evals import run
from prior_auth.llm import Budget, Caller, OverBudget
from prior_auth.requests import build


def test_limit_holds_with_many_calls_at_once():
    b, stopped = Budget(1.0), []

    def work():
        for _ in range(50):
            try:
                b.hold(0.09)
            except OverBudget:
                return stopped.append(1)
            b.settle(0.09, 0.05)

    threads = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in threads]
    [t.join(10) for t in threads]
    assert len(stopped) == 8 and 0.9 < b.spent <= 1.0 and b.held == pytest.approx(0)


def test_failed_attempts_are_counted_and_go_to_a_clinician(tmp_path):
    usage = NS(input_tokens=0, cache_read_input_tokens=0, output_tokens=8000)
    c = Caller(tmp_path / "c.jsonl", limit=0.5)
    c._client = NS(beta=NS(messages=NS(parse=lambda **k: NS(parsed_output=None, usage=usage))))
    request = build(0, 1, "dev", True)
    out, cost, _ = run(c, request, "direct-sonnet")
    assert out.decision == "escalate" and cost == pytest.approx(0.08) == c.budget.spent
    assert run(Caller(tmp_path / "c.jsonl", "replay"), request, "direct-sonnet")[0].decision == "escalate"
