"""Dataclasses powering the fair value, risk, and recommendation engines."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence


@dataclass(slots=True)
class FairValueBand:
    label: str
    min_price: float
    max_price: float
    confidence: float
    explanation: str


@dataclass(slots=True)
class FairValueReport:
    bands: Sequence[FairValueBand]
    assumptions: Sequence[str] = ()


@dataclass(slots=True)
class MonthlyCostComponent:
    label: str
    amount: float
    note: str


@dataclass(slots=True)
class MonthlyCostSummary:
    total_monthly: float
    cash_to_close_estimate: float
    components: Sequence[MonthlyCostComponent]
    assumptions: Sequence[str] = ()


@dataclass(slots=True)
class RiskEntry:
    name: str
    level: str
    explanation: str


@dataclass(slots=True)
class NegotiationInsight:
    label: str
    detail: str


@dataclass(slots=True)
class RecommendationSummary:
    range_text: str
    reasons: Sequence[str]
    risks_to_watch: Sequence[str]
    next_action: str


@dataclass(slots=True)
class DataProvenance:
    source: str
    last_updated: str | None = None
    confidence_notes: Sequence[str] = field(default_factory=tuple)
