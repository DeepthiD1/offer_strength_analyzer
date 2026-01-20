"""Buyer focused API endpoints."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter

from ...core.ai_client import AIClient
from ...models.offer import OfferDetails
from ...schemas.offer import (
    BuyerOfferRequest,
    DataProvenanceSchema,
    FairValueReportSchema,
    ListingVerificationSchema,
    MonthlyCostSummarySchema,
    NegotiationInsightSchema,
    NegotiationRangeSchema,
    NegotiationSuggestionSchema,
    OfferStrengthResponse,
    RecommendationSummarySchema,
    RiskEntrySchema,
    ScoreBreakdownSchema,
)
from ...services.advisory import (
    assess_offer_risks,
    build_data_provenance,
    build_negotiation_insights,
    build_recommendation_summary,
    calculate_monthly_cost,
    compute_fair_value,
)
from ...services.market_adapter import (
    build_market_flags,
    build_user_reference_snapshot,
    combine_listing_verification,
    describe_market_velocity,
    merge_market_data,
    serialize_listing_verification,
    summarize_market_position,
)
from ...services.reapi import REAPIClient
from ...services.scoring import evaluate_offer

router = APIRouter(prefix="/buyer", tags=["buyer"])
ai_client = AIClient()
reapi_client = REAPIClient()


@router.post("/score", response_model=OfferStrengthResponse)
async def score_offer(payload: BuyerOfferRequest) -> OfferStrengthResponse:
    user_reference_snapshot = build_user_reference_snapshot(
        payload.user_reference_listing.model_dump(exclude_none=True) if payload.user_reference_listing else None
    )
    listing_lookup = await reapi_client.fetch_listing(
        property_id=payload.property_id,
        listing_url=payload.listing_url,
        property_address=payload.property_address,
    )
    if user_reference_snapshot:
        listing_lookup.user_reference = user_reference_snapshot
    market_context = await reapi_client.fetch_market_context(
        property_address=payload.property_address,
        property_id=payload.property_id,
        listing_url=payload.listing_url,
    )
    base_listing_price = (
        listing_lookup.listing.list_price
        or market_context.listing.list_price
        or payload.listing_price
        or (user_reference_snapshot.list_price if user_reference_snapshot else None)
        or payload.offer_price
    )
    details = OfferDetails(
        property_address=payload.property_address,
        listing_price=base_listing_price,
        offer_price=payload.offer_price,
        financing_type=payload.financing_type,
        credit_score=payload.credit_score,
        down_payment_percent=payload.down_payment_percent,
        closing_days=payload.closing_days,
        earnest_money=payload.earnest_money,
        loan_preapproval=payload.loan_preapproval,
        escalation_clause=payload.escalation_clause,
        contingencies=payload.contingencies,
        property_id=payload.property_id,
        listing_url=payload.listing_url,
        user_reference_listing=user_reference_snapshot,
    )

    enriched_details = merge_market_data(details, market_context, verification=listing_lookup)
    result = evaluate_offer(enriched_details, market_context=market_context)
    market_flags = build_market_flags(enriched_details, market_context)
    combined_flags = list(dict.fromkeys([*result.risk_flags, *market_flags]))
    context_summary = (
        f"{summarize_market_position(enriched_details, market_context)} {describe_market_velocity(market_context)}"
    ).strip()
    fair_value_report = compute_fair_value(enriched_details, market_context)
    monthly_cost = calculate_monthly_cost(enriched_details, market_context)
    risk_assessment = assess_offer_risks(enriched_details, fair_value_report, market_context)
    negotiation_insights = build_negotiation_insights(enriched_details, market_context)
    recommendation_summary = build_recommendation_summary(
        fair_value_report, risk_assessment, negotiation_insights, monthly_cost
    )
    listing_verification = combine_listing_verification(market_context, listing_lookup, user_reference_snapshot)
    data_provenance = build_data_provenance(market_context, listing_verification)

    prompt = (
        "You are advising a buyer about their offer strength. "
        f"The deterministic engine produced an overall score of {result.overall_score:.1f}% "
        f"({result.classification}). "
        f"Score breakdown: {result.breakdown.to_dict()}. "
        f"Risks: {combined_flags}. "
        f"Suggestions: {[s.text for s in result.suggestions]}. "
        f"Market context: {context_summary}. "
        f"Fair value bands: {[asdict(band) for band in fair_value_report.bands]}. "
        f"Monthly cost: ${monthly_cost.total_monthly:,.0f} "
        "In 2 sentences, explain why the score looks this way and the next best move."
    )
    fallback = (
        f"Offer strength is {result.overall_score:.1f}% ({result.classification}) based on price pressure, financing certainty, "
        f"and contingency load. {context_summary or 'Focus on the listed suggestions to stay competitive.'}"
    )
    ai_summary = await ai_client.generate_explanation(prompt=prompt, fallback=fallback)
    listing_verification_schema = ListingVerificationSchema.model_validate(
        serialize_listing_verification(listing_verification)
    )

    return OfferStrengthResponse(
        overall_score=result.overall_score,
        strength_classification=result.classification,
        score_breakdown=ScoreBreakdownSchema.model_validate(result.breakdown),
        risk_flags=combined_flags,
        recommended_range=(
            NegotiationRangeSchema.model_validate(result.recommended_range) if result.recommended_range else None
        ),
        negotiation_suggestions=[
            NegotiationSuggestionSchema.model_validate(suggestion) for suggestion in result.suggestions
        ],
        ai_summary=ai_summary,
        data_provenance=DataProvenanceSchema.model_validate(data_provenance),
        fair_value_report=FairValueReportSchema.model_validate(fair_value_report),
        monthly_cost_summary=MonthlyCostSummarySchema.model_validate(monthly_cost),
        risk_assessment=[RiskEntrySchema.model_validate(risk) for risk in risk_assessment],
        negotiation_insights=[NegotiationInsightSchema.model_validate(insight) for insight in negotiation_insights],
        recommendation_summary=RecommendationSummarySchema.model_validate(recommendation_summary),
        listing_verification=listing_verification_schema,
    )
