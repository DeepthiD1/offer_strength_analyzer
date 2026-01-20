"""Listing verification endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from ...schemas.offer import ListingLookupRequest, ListingLookupResponse, ListingVerificationSchema
from ...services.market_adapter import (
    build_user_reference_snapshot,
    combine_listing_verification,
    serialize_listing_verification,
)
from ...services.reapi import REAPIClient

router = APIRouter(prefix="/listings", tags=["listing"])
reapi_client = REAPIClient()


@router.post("/verify", response_model=ListingLookupResponse)
async def verify_listing(payload: ListingLookupRequest) -> ListingLookupResponse:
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
    listing_verification = combine_listing_verification(market_context, listing_lookup, user_reference_snapshot)
    listing_verification_schema = ListingVerificationSchema.model_validate(
        serialize_listing_verification(listing_verification)
    )
    return ListingLookupResponse(listing_verification=listing_verification_schema)
