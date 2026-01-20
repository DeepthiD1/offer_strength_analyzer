"""Seller-specific helpers for ranking multiple offers."""

from __future__ import annotations

from typing import Sequence

from ..models.enums import FinancingType
from ..models.market import MarketContext
from ..models.offer import SellerOfferDetails
from ..models.scoring import OfferStrengthResult
from .scoring import evaluate_offer


def rank_offers(
    offers: Sequence[SellerOfferDetails], market_context: MarketContext | None = None
) -> list[tuple[SellerOfferDetails, OfferStrengthResult]]:
    """Return offers paired with their scores, ordered strongest-first."""
    evaluated = [(offer, evaluate_offer(offer, market_context=market_context)) for offer in offers]
    evaluated.sort(key=lambda item: item[1].overall_score, reverse=True)
    return evaluated


def summarize_offer_strength(offer: SellerOfferDetails, result: OfferStrengthResult) -> str:
    """Generate a text summary highlighting why an offer stands out."""
    reasons: list[str] = []
    ratio = offer.offer_price / offer.listing_price if offer.listing_price else 0
    if ratio >= 1.02:
        reasons.append("beats asking price")
    elif ratio >= 1.0:
        reasons.append("matches asking price")
    if offer.financing_type == FinancingType.CASH:
        reasons.append("all-cash certainty")
    elif offer.financing_type == FinancingType.CONVENTIONAL and offer.down_payment_percent >= 20:
        reasons.append("conventional + 20% down")
    if offer.closing_days <= 25:
        reasons.append(f"{offer.closing_days}-day close")
    if not offer.contingencies:
        reasons.append("no contingencies")
    elif len(offer.contingencies) == 1:
        reasons.append("only one contingency")
    earnest_ratio = offer.earnest_money / offer.listing_price if offer.listing_price else 0
    if earnest_ratio >= 0.02:
        reasons.append("earnest money ≥2%")
    if offer.loan_preapproval:
        reasons.append("full pre-approval attached")
    if offer.escalation_clause:
        reasons.append("includes escalation clause")

    if not reasons:
        reasons.append("balanced mix of price and certainty")

    return f"{result.classification} because it " + ", ".join(reasons)
