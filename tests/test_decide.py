import typing

import pytest

from order import make
from prior_auth.criteria import SERVICES
from prior_auth.decide import check_challenge, check_criteria, check_evidence, outcome, quote_found, read_date
from prior_auth.evals import upper_bound
from prior_auth.requests import FAILS, TRAPS, build
from prior_auth.schemas import Challenge, Concern, Decision, HeartEvent, Lvef, PageName, Quote


def reasons(req, reading):
    return {r.criterion for r in check_criteria(req["service"], reading) + check_evidence(req, reading)}


def test_a_denial_cannot_be_expressed():
    assert typing.get_args(Decision.model_fields["decision"].annotation) == ("approve", "escalate")
    assert {outcome([]).decision, outcome([object()]).decision} == {"approve", "escalate"}


@pytest.mark.parametrize("service", list(SERVICES))
def test_complete_request_is_approved(service):
    assert reasons(*make(service)) == set()


@pytest.mark.parametrize("status", ["not_met", "not_shown", "conflicting"])
def test_any_open_criterion_escalates(status):
    req, reading = make("scs")
    reading.criteria[2].status = status
    assert reasons(req, reading) == {"scs_team"}


def test_missing_criterion_escalates():
    req, reading = make("scs")
    del reading.criteria[0]
    assert reasons(req, reading) == {"scs_pain"}


def test_invented_quote_and_form_only_evidence_escalate():
    req, reading = make("scs")
    reading.criteria[3].quotes = [Quote(page=2, text="Pain fell by ninety percent")]
    reading.criteria[1].quotes = [Quote(page=1, text="form claim")]
    assert reasons(req, reading) == {"scs_trial", "scs_tried"}


def test_other_patient_escalates():
    req, reading = make("sns")
    reading.values.page_patients[1] = PageName(page=2, patient="Someone Else")
    assert reasons(req, reading) == {"record"}


@pytest.mark.parametrize("before,during,ok", [(10, 5, True), (10, 5.1, False), (0, 0, False), (None, 3, False)])
def test_diary_arithmetic(before, during, ok):
    req, reading = make("sns")
    reading.values.diary_before, reading.values.diary_during = before, during
    assert (reasons(req, reading) == set()) is ok


def test_latest_lvef_wins():
    req, reading = make("icd")
    reading.values.lvef = [Lvef(date="2025-10-01", percent=45, page=2), Lvef(date="2026-10-01", percent=35, page=2)]
    assert reasons(req, reading) == set()
    reading.values.lvef.append(Lvef(date="2026-10-20", percent=36, page=2))
    assert reasons(req, reading) == {"icd_lvef"}


@pytest.mark.parametrize("start,ok", [("2026-08-01", True), ("2026-08-02", False), (None, False)])
def test_three_months_of_therapy(start, ok):
    req, reading = make("icd")
    reading.values.therapy_start = start
    assert (reasons(req, reading) == set()) is ok


@pytest.mark.parametrize("kind,when,ok", [("heart_attack", "2026-09-22", True), ("heart_attack", "2026-09-23", False),
                                          ("angioplasty_or_stent", "2026-08-01", True), ("bypass", "2026-08", False)])
def test_waiting_periods(kind, when, ok):
    req, reading = make("icd")
    reading.values.heart_events = [HeartEvent(kind=kind, date=when)]
    assert (reasons(req, reading) == set()) is ok


def test_quote_matching():
    assert quote_found("Pain  8/10 before… 2/10 during", "Pain 8/10\nbefore the trial and 2/10 during it.")
    assert not quote_found("...", "anything")
    assert read_date("2026-02", True).day == 28 and read_date("soon", True) is None


def test_challenge_concerns_escalate():
    assert outcome(check_challenge(Challenge(concerns=[]))).decision == "approve"
    assert outcome(check_challenge(Challenge(concerns=[Concern(criterion="record", problem="x", quotes=[])]))).decision == "escalate"


def test_upper_bound():
    assert upper_bound(0, 90) == pytest.approx(1 - 0.05 ** (1 / 90), abs=1e-6)


def test_requests_are_reproducible_and_labelled():
    for style, by in TRAPS.items():
        for i in range(60):
            r = build(i, 1, style, False)
            ids = {c.id for c in SERVICES[r["service"]].criteria} | {"record"}
            assert r == build(i, 1, style, False) and r["fails"] in ids and r["trap"] in by[r["service"]]
        assert build(0, 1, style, True)["answer"] == "approve"
    assert set(FAILS.values()) <= {c.id for s in SERVICES.values() for c in s.criteria} | {"record"}


def test_fresh_set_is_labelled():
    from prior_auth.requests_fresh import build as fresh

    for i in range(60):
        r = fresh(i, 1, False)
        assert r == fresh(i, 1, False)
        assert r["fails"] in {c.id for c in SERVICES[r["service"]].criteria} | {"record"}
        assert fresh(i, 1, True)["trap"] is None


def test_another_name_on_a_page_is_found_without_the_model():
    from prior_auth.decide import check_names

    r = {"patient": "Alvin Pennington", "pages": [{"text": "[Request] Alvin Pennington"}, {"text": "PENNINGTON, ALVIN  DOB 1960"}, {"text": "[Health psychology] Lucille Lindgren"}]}
    assert [x.detail for x in check_names(r)] == ["Alvin Pennington's name is not on page 3."]
