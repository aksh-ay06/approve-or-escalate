"""What the models return."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Quote(BaseModel):
    page: int
    text: str = Field(description="Copied exactly from the page, 30 words at most")


class CriterionReading(BaseModel):
    id: str
    status: Literal["met", "not_met", "not_shown", "conflicting"]
    reason: str = Field(description="One short sentence")
    quotes: list[Quote]


class PageName(BaseModel):
    page: int
    patient: str


class Lvef(BaseModel):
    date: str = Field(description="YYYY-MM-DD, or YYYY-MM if the day is not given")
    percent: float
    page: int


class HeartEvent(BaseModel):
    kind: Literal["heart_attack", "bypass", "angioplasty_or_stent"]
    date: str = Field(description="YYYY-MM-DD, or YYYY-MM if the day is not given")


class Values(BaseModel):
    page_patients: list[PageName] = Field(description="Patient name printed on each page")
    lvef: list[Lvef] = Field(description="Every LVEF measurement in the clinical records, not the request form")
    therapy_start: str | None = Field(description="Date heart failure therapy started, YYYY-MM-DD")
    heart_events: list[HeartEvent]
    diary_before: float | None = Field(description="Voiding diary count before test stimulation")
    diary_during: float | None = Field(description="The same count during test stimulation")


class Reading(BaseModel):
    criteria: list[CriterionReading]
    values: Values


class Decision(BaseModel):
    decision: Literal["approve", "escalate"]
    reason: str


class Concern(BaseModel):
    criterion: str = Field(description="Criterion id, or 'record' for a problem with the record itself")
    problem: str = Field(description="One short sentence")
    quotes: list[Quote]


class Challenge(BaseModel):
    concerns: list[Concern]
