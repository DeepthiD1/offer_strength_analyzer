"""Seller oriented endpoints for comparing multiple offers."""

from __future__ import annotations

from fastapi import APIRouter

from ...core.ai_client import AIClient
from ...models.offer import SellerOfferDetails
from ...schemas.offer import (
    BestOfferRecommendation,
    ListingVerificationSchema,
    SellerComparisonRequest,
    SellerComparisonResponse,
    SellerRankedOffer,
    NegotiationRangeSchema,
    ScoreBreakdownSchema,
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
from ...services.seller import rank_offers, summarize_offer_strength

router = APIRouter(prefix="/seller", tags=["seller"])
ai_client = AIClient()
reapi_client = REAPIClient()


@router.post("/compare", response_model=SellerComparisonResponse)
async def compare_offers(payload: SellerComparisonRequest) -> SellerComparisonResponse:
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
    first_offer_price = payload.offers[0].offer_price if payload.offers else 0.0
    base_listing_price = (
        listing_lookup.listing.list_price
        or market_context.listing.list_price
        or payload.listing_price
        or (user_reference_snapshot.list_price if user_reference_snapshot else None)
        or first_offer_price
    )
    offer_objects: list[SellerOfferDetails] = []
    market_flag_map: dict[str, list[str]] = {}
    for offer in payload.offers:
        enriched = merge_market_data(
            SellerOfferDetails(
                offer_id=offer.offer_id,
                buyer_name=offer.buyer_name,
                property_address=payload.property_address,
                listing_price=base_listing_price,
                offer_price=offer.offer_price,
                financing_type=offer.financing_type,
                credit_score=offer.credit_score,
                down_payment_percent=offer.down_payment_percent,
                closing_days=offer.closing_days,
                earnest_money=offer.earnest_money,
                loan_preapproval=offer.loan_preapproval,
                escalation_clause=offer.escalation_clause,
                contingencies=offer.contingencies,
                property_id=payload.property_id,
                listing_url=payload.listing_url,
                user_reference_listing=user_reference_snapshot,
            ),
            market_context,
            verification=listing_lookup,
        )
        offer_objects.append(enriched)
        market_flag_map[enriched.offer_id] = build_market_flags(enriched, market_context)

    ranked = rank_offers(offer_objects, market_context=market_context)
    ranked_payload = [
        SellerRankedOffer(
            offer_id=offer.offer_id,
            buyer_name=offer.buyer_name,
            overall_score=result.overall_score,
            strength_classification=result.classification,
            score_breakdown=ScoreBreakdownSchema.model_validate(result.breakdown),
            risk_flags=list(dict.fromkeys([*result.risk_flags, *market_flag_map.get(offer.offer_id, [])])),
            recommended_range=(
                NegotiationRangeSchema.model_validate(result.recommended_range) if result.recommended_range else None
            ),
        )
        for offer, result in ranked
    ]

    best_offer = ranked[0] if ranked else None
    best_summary = (
        summarize_offer_strength(best_offer[0], best_offer[1]) if best_offer else "No offers provided."
    )

    market_desc = describe_market_velocity(market_context)
    position_desc = summarize_market_position(offer_objects[0], market_context) if offer_objects else ""

    prompt = (
        "You are advising a seller choosing between multiple offers. "
        f"Ranked offers with scores: {[{'id': r.offer_id, 'score': r.overall_score} for r in ranked_payload]}. "
        f"Market context: {market_desc} {position_desc} "
        "Highlight strengths (price vs certainty vs speed) and call out any risks."
    )
    fallback = (
        "Offers have been ordered by composite score; prioritize top entries for strongest price-certainty mix "
        f"and use provided risk flags when countering. {market_desc}"
    )
    ai_summary = await ai_client.generate_explanation(prompt=prompt, fallback=fallback)
    listing_verification = combine_listing_verification(market_context, listing_lookup, user_reference_snapshot)
    listing_verification_schema = ListingVerificationSchema.model_validate(
        serialize_listing_verification(listing_verification)
    )

    best_offer_recommendation = (
        BestOfferRecommendation(
            offer_id=best_offer[0].offer_id,
            buyer_name=best_offer[0].buyer_name,
            summary=best_summary,
        )
        if best_offer
        else BestOfferRecommendation(offer_id="n/a", buyer_name=None, summary="No offers submitted yet.")
    )

    return SellerComparisonResponse(
        ranked_offers=ranked_payload,
        ai_summary=ai_summary,
        best_offer_recommendation=best_offer_recommendation,
        listing_verification=listing_verification_schema,
    )
