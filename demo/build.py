"""Builds demo/site from recorded runs. Run: python demo/build.py"""

import json
import shutil
from pathlib import Path

from prior_auth.criteria import SERVICES
from prior_auth.decide import quote_found
from prior_auth.evals import load, run
from prior_auth.llm import Caller

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo"


def sample(rows: list[dict], caller: Caller, spec: dict) -> dict:
    r = next(x for x in rows if x["trap"] == spec["trap"] and x["service"] == spec["service"] and (spec["trap"] or x["notes"]))
    service = SERVICES[r["service"]]
    result, cost, _ = run(caller, r, "names")
    reading, _ = caller.read(r, "haiku")
    seen = {c.id: c for c in reading.criteria}
    by = {}
    for x in result.reasons:
        by.setdefault(x.criterion, []).append({"text": x.detail, "by": x.by})
    items = []
    for c in service.criteria:
        read = seen.get(c.id)
        quotes = [{"page": q.page, "text": q.text} for q in (read.quotes if read else []) if 1 <= q.page <= len(r["pages"]) and quote_found(q.text, r["pages"][q.page - 1]["text"])]
        items.append({"title": c.title, "rule": c.rule, "problems": by.pop(c.id, []), "reason": read.reason if read else "", "quotes": quotes})
    return {"label": spec["label"], "service": service.name, "ncd": service.ncd, "url": service.url, "patient": r["patient"], "date": r["date"],
            "pages": r["pages"], "decision": result.decision, "items": items, "other": [x | {"text": plain(x["text"], service)} for v in by.values() for x in v],
            "unchecked": service.not_checked, "cost": cost}


def plain(text: str, service) -> str:
    for c in service.criteria:
        text = text.replace(c.id, f"“{c.title}”")
    return text


def results(name: str) -> dict | None:
    path = ROOT / f"evals/{name}_results.json"
    if not path.exists():
        return None
    rows = {r["strategy"]: {k: v for k, v in r.items() if k != "rows"} for r in json.loads(path.read_text(encoding="utf-8"))}
    return rows if "agree" in rows else None


def main() -> None:
    rows, caller = load(ROOT / "data/heldout.jsonl"), Caller(ROOT / "evals/cassettes/heldout.jsonl", "replay")
    data = {"orders": [sample(rows, caller, s) for s in json.loads((OUT / "samples.json").read_text(encoding="utf-8"))],
            "first": results("heldout"), "second": results("fresh")}
    shutil.rmtree(OUT / "site", ignore_errors=True)
    (OUT / "site").mkdir()
    html = (OUT / "template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    (OUT / "site/index.html").write_text(html.replace("/*DATA*/null", payload), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
