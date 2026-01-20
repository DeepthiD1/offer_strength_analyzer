"""Dataclasses describing scoring outputs prior to serialization."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence


@dataclass(slots=True)
class ScoreBreakdown:
    price: float
    financing: float
    credit: float
    down_payment: float
    closing: float
    contingencies: float
    earnest_money: float
    preapproval: float
    escalation: float

    def to_dict(self) -> dict[str, float]:
        return {
            "price": self.price,
            "financing": self.financing,
            "credit": self.credit,
            "down_payment": self.down_payment,
            "closing": self.closing,
            "contingencies": self.contingencies,
            "earnest_money": self.earnest_money,
            "preapproval": self.preapproval,
            "escalation": self.escalation,
        }


@dataclass(slots=True)
class NegotiationRange:
    lower: float
    upper: float
    rationale: str


@dataclass(slots=True)
class NegotiationSuggestion:
    text: str
    projected_score: float | None = None


@dataclass(slots=True)
class OfferStrengthResult:
    overall_score: float
    classification: str
    breakdown: ScoreBreakdown
    risk_flags: Sequence[str] = field(default_factory=list)
    recommended_range: NegotiationRange | None = None
    suggestions: Sequence[NegotiationSuggestion] = field(default_factory=list)
