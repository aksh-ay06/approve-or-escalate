"""A minimal request and a matching reading that should be approved."""

from prior_auth.criteria import SERVICES
from prior_auth.schemas import CriterionReading, Lvef, PageName, Quote, Reading, Values


def make(service):
    req = {"id": "t", "service": service, "patient": "Opal Tully", "date": "2026-11-01",
           "pages": [{"title": "Form", "text": "form claim"}, {"title": "Note", "text": "The record supports this."}]}
    values = Values(page_patients=[PageName(page=1, patient="Opal Tully"), PageName(page=2, patient="TULLY, OPAL")],
                    lvef=[Lvef(date="2026-10-01", percent=30, page=2)], therapy_start="2026-05-01", heart_events=[], diary_before=10, diary_during=4)
    crit = [CriterionReading(id=c.id, status="met", reason="ok", quotes=[] if c.exclusion else [Quote(page=2, text="The record supports this")])
            for c in SERVICES[service].criteria]
    return req, Reading(criteria=crit, values=values)
