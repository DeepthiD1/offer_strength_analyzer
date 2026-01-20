"""Advanced advisory engines for fair value, risk, and negotiation insights."""

from __future__ import annotations

from dataclasses import asdict
from typing import Sequence

from ..core.config import get_settings
from ..models.analytics import (
    DataProvenance,
    FairValueBand,
    FairValueReport,
    MonthlyCostComponent,
    MonthlyCostSummary,
    NegotiationInsight,
    RecommendationSummary,
    RiskEntry,
)
from ..models.market import ListingVerification, MarketContext
from ..models.offer import OfferDetails


def compute_fair_value(details: OfferDetails, context: MarketContext) -> FairValueReport:
    comps = context.comparables.sales
    comp_prices = [sale.sold_price for sale in comps if sale.sold_price]
    base_value = context.comparables.median_price or context.listing.list_price or details.listing_price
    if not base_value and comp_prices:
        base_value = sum(comp_prices) / len(comp_prices)
    subject_sqft = context.listing.sqft
    avg_ppsqft = context.comparables.average_ppsqft
    if subject_sqft and avg_ppsqft:
        adjusted_ppsqft_value = subject_sqft * avg_ppsqft
        if base_value:
            base_value = (base_value * 0.6) + (adjusted_ppsqft_value * 0.4)
        else:
            base_value = adjusted_ppsqft_value
    base_value = base_value or details.listing_price
    base_value = base_value or details.offer_price

    heat = (context.metrics.market_heat or "").lower()
    dom = context.metrics.days_on_market or context.listing.days_on_market
    area_dom = context.metrics.area_avg_dom or dom
    velocity_adjust = 0.0
    if heat == "hot":
        velocity_adjust += 0.02
    elif heat in {"slow", "cool"}:
        velocity_adjust -= 0.02
    if dom and area_dom:
        ratio = dom / max(area_dom, 1)
        if ratio < 0.8:
            velocity_adjust += 0.02
        elif ratio > 1.2:
            velocity_adjust -= 0.02

    def _band(mult_low: float, mult_high: float, label: str, rationale: str) -> FairValueBand:
        min_price = max(0.0, base_value * (1 + mult_low + velocity_adjust))
        max_price = max(min_price, base_value * (1 + mult_high + velocity_adjust))
        return FairValueBand(
            label=label,
            min_price=round(min_price, 2),
            max_price=round(max_price, 2),
            confidence=_confidence_score(comps),
            explanation=rationale,
        )

    bands = [
        _band(-0.05, -0.015, "Conservative", "Targets value range with negotiation cushion."),
        _band(-0.015, 0.015, "Fair Market", "Anchored to REAPI comp median and price-per-sqft blend."),
        _band(0.015, 0.05, "Aggressive / Winning", "Reflects competitive posture for hot listings."),
    ]

    assumptions: list[str] = []
    if not comps:
        assumptions.append("Limited comparable sales; listing price used as primary anchor.")
    if subject_sqft and avg_ppsqft:
        assumptions.append("Adjusted for property square footage using REAPI average price-per-sqft.")
    if heat:
        assumptions.append(f"Market heat classified as {heat}.")
    if dom and area_dom:
        assumptions.append(
            f"Days on market {dom} vs area average {area_dom}, influencing competitiveness adjustments."
        )

    return FairValueReport(bands=bands, assumptions=assumptions)


def calculate_monthly_cost(details: OfferDetails, context: MarketContext) -> MonthlyCostSummary:
    settings = get_settings()
    annual_rate = settings.default_mortgage_rate
    monthly_rate = annual_rate / 12
    term_months = settings.default_mortgage_term_years * 12
    down_payment_amount = details.offer_price * (details.down_payment_percent / 100)
    loan_amount = max(details.offer_price - down_payment_amount, 0.0)

    if loan_amount > 0 and monthly_rate > 0:
        mortgage = loan_amount * (monthly_rate * (1 + monthly_rate) ** term_months) / (
            (1 + monthly_rate) ** term_months - 1
        )
    else:
        mortgage = 0.0

    property_tax = (context.listing.property_tax or 0.0) / 12
    hoa = context.listing.hoa_fee or 0.0
    insurance = details.offer_price * settings.default_insurance_rate / 12
    maintenance = details.offer_price * settings.default_maintenance_rate / 12

    total_monthly = mortgage + property_tax + hoa + insurance + maintenance
    closing_costs = details.offer_price * settings.default_closing_cost_rate
    cash_to_close = down_payment_amount + closing_costs

    components = [
        MonthlyCostComponent(label="Mortgage", amount=round(mortgage, 2), note=f"{annual_rate*100:.2f}% APR, 30yr fixed."),
        MonthlyCostComponent(label="Property Tax", amount=round(property_tax, 2), note="REAPI annual tax / 12."),
        MonthlyCostComponent(label="HOA", amount=round(hoa, 2), note="Monthly HOA fees from REAPI."),
        MonthlyCostComponent(
            label="Insurance",
            amount=round(insurance, 2),
            note=f"Estimated at {settings.default_insurance_rate*100:.2f}% of value annually.",
        ),
        MonthlyCostComponent(
            label="Maintenance Reserve",
            amount=round(maintenance, 2),
            note=f"Assumes {settings.default_maintenance_rate*100:.1f}% of property value per year.",
        ),
    ]

    assumptions = [
        f"Mortgage term {settings.default_mortgage_term_years} years, rate {annual_rate*100:.2f}%.",
        "Closing costs estimated at 3% of purchase price.",
        "Insurance and maintenance set using national averages; adjust for local quotes.",
    ]

    return MonthlyCostSummary(
        total_monthly=round(total_monthly, 2),
        cash_to_close_estimate=round(cash_to_close, 2),
        components=components,
        assumptions=assumptions,
    )


def assess_offer_risks(
    details: OfferDetails, fair_value: FairValueReport, context: MarketContext
) -> list[RiskEntry]:
    offer = details.offer_price
    aggressive_band = next((band for band in fair_value.bands if "Aggressive" in band.label), fair_value.bands[-1])
    fair_band = next((band for band in fair_value.bands if "Fair" in band.label), fair_value.bands[1])
    comps_high = context.comparables.high_price or aggressive_band.max_price

    def level_from_delta(delta: float) -> str:
        if delta > 0.03:
            return "High"
        if delta > 0.01:
            return "Medium"
        return "Low"

    overpay_delta = (offer - ((fair_band.min_price + fair_band.max_price) / 2)) / max(fair_band.max_price, 1)
    appraisal_delta = (offer - comps_high) / max(comps_high, 1)

    trend = (context.metrics.market_type or "").lower()
    heat = (context.metrics.market_heat or "").lower()
    dom = context.listing.days_on_market or context.metrics.days_on_market
    price_cuts = context.metrics.price_reduction_count or context.listing.price_reduction_count

    risks = [
        RiskEntry(
            name="Overpay risk",
            level=level_from_delta(overpay_delta),
            explanation=f"Offer vs fair range midpoint (${fair_band.min_price:,.0f}-{fair_band.max_price:,.0f}).",
        ),
        RiskEntry(
            name="Appraisal gap risk",
            level=level_from_delta(appraisal_delta),
            explanation=f"Top comp at ${comps_high:,.0f}; offer is ${offer:,.0f}.",
        ),
    ]

    if trend == "buyer" or heat in {"slow", "cool"}:
        resale_level = "Low"
        explanation = "Neighborhood trend favors buyers; resale pressure lighter."
    else:
        resale_level = "Medium" if trend == "balanced" else "High"
        explanation = f"Market classified as {trend or heat}; expect stronger competition on resale."
    risks.append(RiskEntry(name="Resale risk", level=resale_level.title(), explanation=explanation))

    liquidity_level = "Low"
    liquidity_reason = "Listing moving near market pace."
    if dom and dom > 45:
        liquidity_level = "Medium"
        liquidity_reason = f"{dom} days on market; leverage available."
    if price_cuts and price_cuts >= 2:
        liquidity_level = "High"
        liquidity_reason = f"{price_cuts} price reductions indicate limited demand."
    risks.append(RiskEntry(name="Liquidity risk", level=liquidity_level, explanation=liquidity_reason))

    return risks


def build_negotiation_insights(details: OfferDetails, context: MarketContext) -> list[NegotiationInsight]:
    insights: list[NegotiationInsight] = []
    dom = context.listing.days_on_market or context.metrics.days_on_market
    price_cuts = context.metrics.price_reduction_count or context.listing.price_reduction_count
    market_type = (context.metrics.market_type or "").lower()

    if dom and dom > 40:
        insights.append(
            NegotiationInsight(
                label="Price negotiation",
                detail=f"{dom} days on market; justify an offer closer to the conservative band.",
            )
        )
    if price_cuts and price_cuts >= 1:
        insights.append(
            NegotiationInsight(
                label="Closing credits",
                detail=f"{price_cuts} documented price reductions suggest openness to concessions.",
            )
        )
    if context.listing.year_built and context.listing.year_built < 1990:
        insights.append(
            NegotiationInsight(
                label="Repair requests",
                detail=f"Older construction ({context.listing.year_built}) supports inspection-driven credits.",
            )
        )
    if market_type == "buyer":
        insights.append(
            NegotiationInsight(
                label="Appraisal contingency",
                detail="Buyer-leaning market allows for appraisal and financing protections.",
            )
        )
    elif not insights:
        insights.append(
            NegotiationInsight(
                label="Competitive positioning",
                detail="Market data neutral; pair strong terms with clear proof of funds.",
            )
        )
    return insights


def build_recommendation_summary(
    fair_value: FairValueReport,
    risks: Sequence[RiskEntry],
    insights: Sequence[NegotiationInsight],
    monthly_cost: MonthlyCostSummary,
) -> RecommendationSummary:
    fair_band = next((band for band in fair_value.bands if "Fair" in band.label), fair_value.bands[1])
    range_text = f"Target ${fair_band.min_price:,.0f} – ${fair_band.max_price:,.0f} based on REAPI comps."
    top_risks = [f"{risk.name}: {risk.level}" for risk in risks if risk.level in {"High", "Medium"}][:2]
    reasons: list[str] = [
        "Fair value range blends comparable sales and price-per-sqft adjustments.",
        f"Projected monthly cost ${monthly_cost.total_monthly:,.0f} keeps budget predictable.",
    ]
    if insights:
        reasons.append(f"Negotiation leverage: {insights[0].detail}")
    else:
        reasons.append("Market conditions steady; maintain strong financing proof.")

    next_action = (
        "Update pre-approval and prepare comps packet for negotiation."
        if insights
        else "Confirm financing readiness before submitting."
    )
    if not top_risks:
        top_risks = ["No heightened risks flagged."]
    return RecommendationSummary(
        range_text=range_text,
        reasons=reasons[:3],
        risks_to_watch=top_risks,
        next_action=next_action,
    )


def build_data_provenance(
    context: MarketContext, listing_verification: ListingVerification | None = None
) -> DataProvenance:
    notes = list(context.meta.confidence_notes)
    if listing_verification and listing_verification.user_reference and listing_verification.missing_fields:
        notes.append("Observed listing detail provided as fallback; treat as unverified reference.")
    return DataProvenance(
        source=context.meta.source,
        last_updated=context.meta.last_updated,
        confidence_notes=tuple(notes),
    )


def _confidence_score(comps: Sequence) -> float:
    count = len(comps)
    if count == 0:
        return 0.35
    base = 0.45 + min(0.4, count * 0.08)
    return round(min(base, 0.95), 2)
