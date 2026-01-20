"""Deterministic scoring engine for buyer and seller workflows."""

from __future__ import annotations

from dataclasses import asdict
from typing import Sequence

from ..models.enums import ContingencyType, FinancingType
from ..models.market import MarketContext
from ..models.offer import OfferDetails
from ..models.scoring import (
    NegotiationRange,
    NegotiationSuggestion,
    OfferStrengthResult,
    ScoreBreakdown,
)

PRICE_WEIGHT = 0.3
FINANCING_WEIGHT = 0.15
CREDIT_WEIGHT = 0.15
DOWN_PAYMENT_WEIGHT = 0.1
CLOSING_WEIGHT = 0.1
CONTINGENCY_WEIGHT = 0.1
EARNEST_MONEY_WEIGHT = 0.05
PREAPPROVAL_WEIGHT = 0.025
ESCALATION_WEIGHT = 0.025


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))


def evaluate_offer(
    details: OfferDetails, include_suggestions: bool = True, market_context: MarketContext | None = None
) -> OfferStrengthResult:
    """Return the weighted offer strength in a deterministic manner."""
    breakdown = ScoreBreakdown(
        price=_score_price_ratio(details.offer_price, details.listing_price),
        financing=_score_financing(details.financing_type),
        credit=_score_credit(details.credit_score),
        down_payment=_score_down_payment(details.down_payment_percent),
        closing=_score_closing(details.closing_days),
        contingencies=_score_contingencies(details.contingencies),
        earnest_money=_score_earnest_money(details.earnest_money, details.listing_price),
        preapproval=_score_preapproval(details.loan_preapproval),
        escalation=_score_escalation(details.escalation_clause),
    )

    overall = (
        breakdown.price * PRICE_WEIGHT
        + breakdown.financing * FINANCING_WEIGHT
        + breakdown.credit * CREDIT_WEIGHT
        + breakdown.down_payment * DOWN_PAYMENT_WEIGHT
        + breakdown.closing * CLOSING_WEIGHT
        + breakdown.contingencies * CONTINGENCY_WEIGHT
        + breakdown.earnest_money * EARNEST_MONEY_WEIGHT
        + breakdown.preapproval * PREAPPROVAL_WEIGHT
        + breakdown.escalation * ESCALATION_WEIGHT
    ) * 100

    risk_flags = _build_risk_flags(details, breakdown, market_context)
    recommended_range = _recommend_range(details, overall)
    suggestions = (
        _build_negotiation_suggestions(details, overall, breakdown, market_context) if include_suggestions else []
    )

    return OfferStrengthResult(
        overall_score=round(overall, 2),
        classification=_classify_score(overall),
        breakdown=ScoreBreakdown(**breakdown.to_dict()),
        risk_flags=risk_flags,
        recommended_range=recommended_range,
        suggestions=suggestions,
    )


def _score_price_ratio(offer_price: float, listing_price: float) -> float:
    if listing_price <= 0:
        return 0.0
    ratio = offer_price / listing_price
    if ratio >= 1.08:
        return 1.0
    if ratio <= 0.9:
        return 0.0
    return clamp((ratio - 0.9) / (1.08 - 0.9))


def _score_financing(financing_type: FinancingType) -> float:
    mapping = {
        FinancingType.CASH: 1.0,
        FinancingType.CONVENTIONAL: 0.85,
        FinancingType.JUMBO: 0.75,
        FinancingType.VA: 0.65,
        FinancingType.FHA: 0.6,
        FinancingType.USDA: 0.55,
        FinancingType.OTHER: 0.5,
    }
    return mapping.get(financing_type, 0.5)


def _score_credit(credit_score: int) -> float:
    if credit_score >= 780:
        return 1.0
    if credit_score >= 740:
        return 0.9
    if credit_score >= 700:
        return 0.8
    if credit_score >= 660:
        return 0.65
    if credit_score >= 620:
        return 0.5
    if credit_score >= 580:
        return 0.35
    return 0.15


def _score_down_payment(percent: float) -> float:
    if percent >= 30:
        return 1.0
    if percent >= 20:
        return 0.85
    if percent >= 10:
        return 0.65
    if percent >= 5:
        return 0.4
    return 0.2


def _score_closing(days: int) -> float:
    if days <= 15:
        return 1.0
    if days <= 25:
        return 0.85
    if days <= 35:
        return 0.65
    if days <= 45:
        return 0.45
    return 0.25


def _score_contingencies(contingencies: Sequence[ContingencyType]) -> float:
    penalty_map = {
        ContingencyType.FINANCING: 0.35,
        ContingencyType.INSPECTION: 0.2,
        ContingencyType.APPRAISAL: 0.25,
        ContingencyType.SALE_OF_HOME: 0.4,
        ContingencyType.TITLE: 0.15,
        ContingencyType.OTHER: 0.1,
    }
    total_penalty = sum(penalty_map.get(cont, 0.1) for cont in contingencies)
    return clamp(1 - total_penalty)


def _score_earnest_money(earnest_money: float, listing_price: float) -> float:
    if listing_price <= 0:
        return 0.0
    percent = (earnest_money / listing_price) * 100
    if percent >= 3:
        return 1.0
    if percent >= 2:
        return 0.85
    if percent >= 1:
        return 0.65
    if percent >= 0.5:
        return 0.45
    return 0.25


def _score_preapproval(has_preapproval: bool) -> float:
    return 1.0 if has_preapproval else 0.4


def _score_escalation(has_escalation: bool) -> float:
    return 0.9 if has_escalation else 0.4


def _classify_score(score: float) -> str:
    if score >= 85:
        return "Very Strong"
    if score >= 70:
        return "Strong"
    if score >= 55:
        return "Competitive"
    return "Weak"


def _build_risk_flags(
    details: OfferDetails, breakdown: ScoreBreakdown, market_context: MarketContext | None = None
) -> list[str]:
    flags: list[str] = []
    ratio = details.offer_price / details.listing_price if details.listing_price else 0
    if ratio < 0.95:
        flags.append("Offer price more than 5% below list")
    if details.financing_type not in {FinancingType.CASH, FinancingType.CONVENTIONAL}:
        flags.append(f"{details.financing_type.value.upper()} financing with additional underwriting steps")
    if details.credit_score < 640:
        flags.append("Credit score below 640 threshold")
    if details.closing_days > 35:
        flags.append("Closing timeline longer than 35 days")
    if details.contingencies:
        flags.append("Multiple contingencies included")
    if breakdown.down_payment < 0.5:
        flags.append("Down payment percentage below preferred range")
    if not details.loan_preapproval:
        flags.append("Pre-approval letter not provided")
    earnest_ratio = details.earnest_money / details.listing_price if details.listing_price else 0
    if earnest_ratio < 0.01:
        flags.append("Earnest money deposit below 1% of list price")
    if not details.escalation_clause and ratio >= 0.98:
        flags.append("Escalation clause not included")
    if market_context:
        status = (market_context.listing.status or "").lower()
        if status and status not in {"active", "new"}:
            flags.append(f"Listing status reported as {status}")
        comps_low = market_context.comparables.low_price
        comps_high = market_context.comparables.high_price
        if comps_low and details.offer_price < comps_low:
            flags.append("Offer price below REAPI comparable range")
        if comps_high and details.offer_price > comps_high:
            flags.append("Offer price above REAPI comparable range")
        dom = market_context.metrics.days_on_market
        if dom and dom > 60:
            flags.append("Listing on market longer than 60 days")
        typical_closing = market_context.metrics.typical_closing_days
        if typical_closing and details.closing_days > typical_closing + 7:
            flags.append("Closing timeline slower than local average")
        earnest_norm = market_context.metrics.earnest_money_percent
        if earnest_norm and details.listing_price and details.earnest_money < details.listing_price * earnest_norm:
            flags.append("Earnest money below REAPI local median")
    return _dedupe(flags)


def _recommend_range(details: OfferDetails, overall: float) -> NegotiationRange:
    ratio = details.offer_price / details.listing_price if details.listing_price else 0
    if overall >= 80:
        lower = details.offer_price
        upper = max(details.offer_price, details.listing_price * 1.01)
        rationale = "Already strong; only escalate if competition surfaces."
    elif overall >= 60:
        lower = max(details.offer_price, details.listing_price * 0.99)
        upper = max(lower, details.listing_price * 1.015)
        rationale = "Moderate strength; a modest bump or earnest money sweetener helps."
    else:
        target_ratio = max(ratio, 1.0)
        lower = max(details.offer_price, details.listing_price * target_ratio)
        upper = max(lower, details.listing_price * 1.03)
        rationale = "Below-market strength; plan to match list price and tighten terms."
    return NegotiationRange(lower=round(lower, 2), upper=round(upper, 2), rationale=rationale)


def _build_negotiation_suggestions(
    details: OfferDetails, overall: float, breakdown: ScoreBreakdown, market_context: MarketContext | None = None
) -> list[NegotiationSuggestion]:
    suggestions: list[NegotiationSuggestion] = []

    if breakdown.price < 0.9:
        new_price = details.offer_price * 1.02
        projected = _projected_score(details, market_context, offer_price=new_price)
        suggestions.append(
            NegotiationSuggestion(
                text=f"Increase offer to ${new_price:,.0f} to stay competitive near asking.",
                projected_score=projected,
            )
        )

    if ContingencyType.INSPECTION in details.contingencies:
        projected = _projected_score(
            details,
            market_context,
            contingencies=[c for c in details.contingencies if c != ContingencyType.INSPECTION],
        )
        suggestions.append(
            NegotiationSuggestion(
                text="Shorten or waive inspection contingency with pre-inspection findings.",
                projected_score=projected,
            )
        )

    if details.closing_days > 30:
        target_days = details.closing_days - 10
        if market_context and market_context.metrics.typical_closing_days:
            target_days = min(target_days, market_context.metrics.typical_closing_days)
        faster = max(21, target_days)
        projected = _projected_score(details, market_context, closing_days=faster)
        suggestions.append(
            NegotiationSuggestion(
                text=f"Offer closing in {faster} days backed by lender readiness letter.",
                projected_score=projected,
            )
        )

    earnest_ratio = details.earnest_money / details.listing_price if details.listing_price else 0
    if earnest_ratio < 0.015:
        target_percent = (
            market_context.metrics.earnest_money_percent if market_context and market_context.metrics.earnest_money_percent else 0.02
        )
        target_amount = round(details.listing_price * target_percent, -2)
        projected = _projected_score(details, market_context, earnest_money=target_amount)
        suggestions.append(
            NegotiationSuggestion(
                text=f"Increase earnest money to approximately ${target_amount:,.0f} (≈{target_percent*100:.1f}% of list).",
                projected_score=projected,
            )
        )

    if not details.loan_preapproval:
        projected = _projected_score(details, market_context, loan_preapproval=True)
        suggestions.append(
            NegotiationSuggestion(
                text="Provide a fully underwritten pre-approval letter to bolster certainty.",
                projected_score=projected,
            )
        )

    heat = (market_context.metrics.market_heat if market_context else None) or ""
    if not details.escalation_clause and (breakdown.price >= 0.8 or heat.lower() == "hot"):
        projected = _projected_score(details, market_context, escalation_clause=True)
        suggestions.append(
            NegotiationSuggestion(
                text="Add an escalation clause (e.g., up to 2% above the next best offer) to stay competitive.",
                projected_score=projected,
            )
        )

    if not suggestions:
        suggestions.append(
            NegotiationSuggestion(
                text="Maintain current terms; focus on clear communication and proof of funds.",
                projected_score=overall,
            )
        )

    return suggestions


def _projected_score(details: OfferDetails, market_context: MarketContext | None, **updates) -> float:
    payload = asdict(details)
    payload.update(updates)
    updated = details.__class__(**payload)
    return evaluate_offer(updated, include_suggestions=False, market_context=market_context).overall_score


def _dedupe(flags: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for flag in flags:
        if flag not in seen:
            ordered.append(flag)
            seen.add(flag)
    return ordered
