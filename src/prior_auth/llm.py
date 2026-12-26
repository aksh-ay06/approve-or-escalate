"""Claude calls with recorded responses, so published scores can be re-checked without a key."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

from pydantic import BaseModel

from .criteria import SERVICES
from .schemas import Challenge, Decision, Reading

ROOT = Path(__file__).resolve().parents[2]
MODELS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5"}
PRICES = {"claude-sonnet-5-5": (2.00, 10.00, 0.10), "claude-haiku-5-5": (0.10, 0.50, 0.01)}


def system(prompt: str, service: str) -> str:
    s = SERVICES[service]
    rules = "\n".join(f"- {c.id}: {c.rule}" for c in s.criteria)
    return (ROOT / f"prompts/{prompt}.md").read_text(encoding="utf-8").format(service=s.name, ncd=s.ncd, criteria=rules)


def record_text(request: dict) -> str:
    head = f"Request date: {request['date']}\nPatient on the request: {request['patient']}\n"
    return head + "".join(f"\n<page number=\"{i}\" title=\"{p['title']}\">\n{p['text']}\n</page>\n" for i, p in enumerate(request["pages"], 1))


MAX_TOKENS = 8000


class OverBudget(RuntimeError):
    pass


class NoReply(RuntimeError):
    """The model gave no usable answer. `rec` holds what the attempt cost."""

    def __init__(self, rec: dict):
        super().__init__("no usable answer")
        self.rec = rec


class Budget:
    """A hard limit. The most a call could cost is set aside before it starts, so failed calls cannot slip past."""

    def __init__(self, limit: float):
        self.limit, self.spent, self.held, self.running, self.changed = limit, 0.0, 0.0, 0, threading.Condition()

    def hold(self, most: float) -> None:
        with self.changed:
            while self.spent + self.held + most > self.limit:
                if not self.running:
                    raise OverBudget(f"stopped at ${self.spent:.2f}: the next call could pass the ${self.limit:.2f} limit")
                self.changed.wait()
            self.held, self.running = self.held + most, self.running + 1

    def settle(self, most: float, actual: float) -> None:
        with self.changed:
            self.held, self.running, self.spent = self.held - most, self.running - 1, self.spent + actual
            self.changed.notify_all()


class Caller:
    def __init__(self, cassette: Path | None = None, mode: str = "auto", limit: float = 2.0):
        self.cassette, self.mode, self.lock, self._client, self.budget = cassette, mode, threading.Lock(), None, Budget(limit)
        self.records = {}
        if cassette and cassette.exists():
            self.records = {r["key"]: r for r in map(json.loads, cassette.read_text(encoding="utf-8").splitlines())}

    def direct(self, request: dict, model: str) -> tuple[Decision, dict]:
        return self._call(request, model, "direct_v1", Decision)

    def read(self, request: dict, model: str) -> tuple[Reading, dict]:
        return self._call(request, model, "read_v1", Reading)

    def challenge(self, request: dict, model: str) -> tuple[Challenge, dict]:
        return self._call(request, model, "challenge_v1", Challenge)

    def _call(self, request: dict, model: str, prompt: str, schema: type[BaseModel]) -> tuple:
        sys_text, user = system(prompt, request["service"]), record_text(request)
        blob = json.dumps([MODELS[model], sys_text, user, json.dumps(schema.model_json_schema(), sort_keys=True)])
        key = hashlib.sha256(blob.encode()).hexdigest()[:32]
        rec = self.records.get(key)
        if rec is None:
            if self.mode == "replay":
                raise RuntimeError(f"no recording for {request['id']} {prompt} {model}")
            rec = self._live(key, MODELS[model], sys_text, user, schema)
        if rec["data"] is None:
            raise NoReply(rec)
        return schema.model_validate(rec["data"]), rec

    def _live(self, key: str, model: str, sys_text: str, user: str, schema: type[BaseModel]) -> dict:
        import anthropic

        with self.lock:
            self._client = self._client or anthropic.Anthropic(max_retries=5, timeout=300)
        pi, po, pc = PRICES[model]
        most = ((len(sys_text) + len(user)) * pi + MAX_TOKENS * po) / 1e6  # one token per character is more than it can be
        self.budget.hold(most)
        cost, t0 = most, time.perf_counter()  # if the call fails with no usage reported, assume the most
        try:
            r = self._client.beta.messages.parse(model=model, max_tokens=MAX_TOKENS, output_format=schema, output_config={"effort": "low"},
                                                 system=sys_text, messages=[{"role": "user", "content": user}])
            u = r.usage
            cost = (u.input_tokens * pi + (u.cache_read_input_tokens or 0) * pc + u.output_tokens * po) / 1e6
        except anthropic.APIStatusError:
            cost = 0.0  # refused before running, so not billed
            raise
        finally:
            self.budget.settle(most, cost)
        rec = {"key": key, "model": model, "data": r.parsed_output.model_dump() if r.parsed_output else None,
               "seconds": round(time.perf_counter() - t0, 2), "cost_usd": cost}
        with self.lock:
            self.records[key] = rec
            if self.cassette:
                self.cassette.parent.mkdir(parents=True, exist_ok=True)
                with open(self.cassette, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec) + "\n")
        return rec
