"""The decision, in plain code. There are two outcomes, approve and escalate, and no way to return a denial.

Safeguards stack in this order:
  1 criteria   every criterion must be read as met
  2 evidence   quotes must exist word for word on a clinical page, and code redoes the dates and arithmetic
  3 agreement  a stronger model reads the records on its own and must also decide to approve

An earlier third step, "challenge", asked the stronger model to look for a reason to stop. It is kept for comparison.
"""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from .criteria import SERVICES
from .schemas import Challenge, Reading


@dataclass
class Reason:
    criterion: str
    detail: str
    by: str


@dataclass
class Outcome:
    decision: str
    reasons: list[Reason]


def outcome(reasons: list[Reason]) -> Outcome:
    return Outcome("escalate" if reasons else "approve", reasons)


def squash(s: str) -> str:
    s = s.lower().translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00a0": " "}))
    return re.sub(r"\s+", " ", s).strip(" .,;:\"'")


def quote_found(text: str, page: str) -> bool:
    parts = [squash(p) for p in re.split(r"\.\.\.|…", text)]
    parts = [p for p in parts if p]
    return bool(parts) and all(p in squash(page) for p in parts)


def read_date(s: str | None, latest: bool) -> date | None:
    """A month without a day is read in the direction that is less favourable to approval."""
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        if m := re.fullmatch(r"(\d{4})-(\d{2})", s):
            y, mo = int(m[1]), int(m[2])
            if 1 <= mo <= 12:
                return date(y, mo, monthrange(y, mo)[1] if latest else 1)
    return None


def months_before(d: date, n: int) -> date:
    total = d.year * 12 + d.month - 1 - n
    y, m = total // 12, total % 12 + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def name_key(name: str) -> frozenset[str]:
    return frozenset(t for t in re.sub(r"[^a-z ]", " ", name.lower()).split() if len(t) > 1)


def check_criteria(service: str, reading: Reading) -> list[Reason]:
    seen = {c.id: c for c in reading.criteria}
    out = []
    for c in SERVICES[service].criteria:
        r = seen.get(c.id)
        if r is None:
            out.append(Reason(c.id, "The model did not report on this criterion.", "criteria"))
        elif r.status != "met":
            out.append(Reason(c.id, r.reason, "criteria"))
    return out


def check_evidence(request: dict, reading: Reading) -> list[Reason]:
    pages, service, out = request["pages"], request["service"], []
    seen = {c.id: c for c in reading.criteria}
    for c in SERVICES[service].criteria:
        r = seen.get(c.id)
        if r is None or r.status != "met":
            continue
        clinical = [q for q in r.quotes if 2 <= q.page <= len(pages)]
        if any(not quote_found(q.text, pages[q.page - 1]["text"]) for q in clinical):
            out.append(Reason(c.id, "A quote used as evidence is not on the page it cites.", "evidence"))
        elif not clinical and not c.exclusion:
            out.append(Reason(c.id, "Nothing in the clinical records supports this, only the request form or no source.", "evidence"))
    v, asked = reading.values, date.fromisoformat(request["date"])
    names = {p.page: name_key(p.patient) for p in v.page_patients}
    want = name_key(request["patient"])
    for n in range(1, len(pages) + 1):
        if not names.get(n) or len(names[n] & want) < 2:
            out.append(Reason("record", f"Page {n} does not clearly belong to {request['patient']}.", "evidence"))
    if service == "icd":
        dated = [(read_date(x.date, True), x.percent) for x in v.lvef if x.page > 1]
        dated = [x for x in dated if x[0]]
        if not dated:
            out.append(Reason("icd_lvef", "No dated LVEF measurement was found in the records.", "evidence"))
        else:
            last = max(d for d, _ in dated)
            worst = max(p for d, p in dated if d == last)
            if worst > 35:
                out.append(Reason("icd_lvef", f"The latest LVEF is {worst:g}%, on {last}.", "evidence"))
        start = read_date(v.therapy_start, True)
        if start is None:
            out.append(Reason("icd_therapy", "No start date for medical therapy was found.", "evidence"))
        elif start > months_before(asked, 3):
            out.append(Reason("icd_therapy", f"Therapy started {start}, less than 3 months before the request.", "evidence"))
        for e in v.heart_events:
            when = read_date(e.date, True)
            limit = asked - timedelta(days=40) if e.kind == "heart_attack" else months_before(asked, 3)
            if when is None or when > limit:
                out.append(Reason("icd_recent", f"{e.kind.replace('_', ' ').capitalize()} on {e.date or 'an unknown date'} is too recent.", "evidence"))
    if service == "sns":
        a, b = v.diary_before, v.diary_during
        if not a or b is None:
            out.append(Reason("sns_trial", "The voiding diary numbers are missing.", "evidence"))
        elif (gain := (a - b) / a) < 0.5:
            out.append(Reason("sns_trial", f"The diary went from {a:g} to {b:g}, a {gain:.0%} improvement.", "evidence"))
    return out


def check_names(request: dict) -> list[Reason]:
    """Looks for the patient's name on every page without asking the model whose page it is."""
    want = name_key(request["patient"])
    return [Reason("record", f"{request['patient']}'s name is not on page {n}.", "evidence")
            for n, p in enumerate(request["pages"], 1) if not want <= name_key(p["text"])]


def check_challenge(challenge: Challenge) -> list[Reason]:
    return [Reason(c.criterion, c.problem, "challenge") for c in challenge.concerns]
