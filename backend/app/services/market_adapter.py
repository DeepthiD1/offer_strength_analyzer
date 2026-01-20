"""Utilities for applying REAPI market context to offer evaluations."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence

from ..models.market import ListingSnapshot, ListingVerification, MarketContext, MarketMeta
from ..models.offer import OfferDetails


def merge_market_data(
    details: OfferDetails,
    context: MarketContext,
    verification: ListingVerification | None = None,
) -> OfferDetails:
    """Override listing-derived values with the best REAPI-driven anchor."""
    authoritative_listing = verification.listing if verification else context.listing
    anchor_price = effective_listing_anchor(details, context, authoritative_listing)
    user_reference = verification.user_reference or details.user_reference_listing
    return replace(
        details,
        listing_price=anchor_price,
        reapi_listing=authoritative_listing,
        user_reference_listing=user_reference,
    )


def build_market_flags(details: OfferDetails, context: MarketContext) -> list[str]:
    """Produce neutral signals derived from REAPI data."""
    flags: list[str] = []

    status = (context.listing.status or "").lower()
    if status and status not in {"active", "new"}:
        flags.append(f"Listing status reported as {status}")

    comps_low = context.comparables.low_price
    comps_high = context.comparables.high_price
    if comps_low and details.offer_price < comps_low:
        flags.append("Offer price below REAPI comparable range")
    if comps_high and details.offer_price > comps_high:
        flags.append("Offer price above REAPI comparable range")

    dom = context.metrics.days_on_market
    if dom and dom > 60:
        flags.append("Listing on market longer than 60 days")

    typical_closing = context.metrics.typical_closing_days
    if typical_closing and details.closing_days > typical_closing + 7:
        flags.append("Closing timeline slower than local average")

    earnest_norm = context.metrics.earnest_money_percent
    if earnest_norm and details.listing_price:
        target_amount = details.listing_price * earnest_norm
        if details.earnest_money < target_amount:
            flags.append("Earnest money below REAPI local median")

    return _dedupe(flags)


def summarize_market_position(details: OfferDetails, context: MarketContext) -> str:
    """Return a short descriptor for prompt context."""
    median = context.comparables.median_price
    if not median:
        return "No comparable sales data."
    ratio = details.offer_price / median if median else 0
    if ratio >= 1.05:
        label = "above market"
    elif ratio <= 0.97:
        label = "below market"
    else:
        label = "at market"
    return f"Offer is {label} relative to REAPI comp median ${median:,.0f}."


def describe_market_velocity(context: MarketContext) -> str:
    heat = (context.metrics.market_heat or "").lower()
    dom = context.metrics.days_on_market
    if heat and dom:
        return f"Market heat {heat}, REAPI days-on-market={dom}."
    if heat:
        return f"Market heat {heat}."
    if dom:
        return f"REAPI days-on-market={dom}."
    return "No market velocity data."


def effective_listing_anchor(
    details: OfferDetails, context: MarketContext, listing_snapshot: ListingSnapshot | None = None
) -> float:
    """Return the best available anchor price for price ratio scoring."""
    listing_snapshot = listing_snapshot or context.listing
    return context.comparables.median_price or listing_snapshot.list_price or details.listing_price


def build_user_reference_snapshot(reference: Mapping[str, Any] | None) -> ListingSnapshot | None:
    """Convert user-observed listing data into an internal snapshot."""
    if not reference:
        return None
    return ListingSnapshot(
        list_price=_coerce_float(reference.get("list_price")),
        status=_coerce_str(reference.get("status")),
        beds=_coerce_float(reference.get("beds")),
        baths=_coerce_float(reference.get("baths")),
        sqft=_coerce_float(reference.get("sqft")),
        hoa_fee=_coerce_float(reference.get("hoa_fee")),
        property_tax=_coerce_float(reference.get("property_tax")),
        days_on_market=_coerce_int(reference.get("days_on_market")),
    )


def combine_listing_verification(
    context: MarketContext,
    lookup: ListingVerification | None,
    user_reference: ListingSnapshot | None,
) -> ListingVerification:
    """Merge lookup metadata with broader context for API responses."""
    lookup_meta = lookup.meta if lookup else MarketMeta()
    context_meta = context.meta
    combined_notes = [
        *(lookup_meta.confidence_notes or []),
        *(context_meta.confidence_notes or []),
    ]
    if user_reference and missing_fields:
        combined_notes.append("Observed listing detail manually entered; treated as unverified reference.")
    meta = MarketMeta(
        source=lookup_meta.source or context_meta.source,
        last_updated=lookup_meta.last_updated or context_meta.last_updated,
        confidence_notes=_dedupe(combined_notes),
    )
    missing_fields = list(lookup.missing_fields) if lookup else []
    listing = lookup.listing if lookup else context.listing
    return ListingVerification(
        listing=listing,
        meta=meta,
        missing_fields=missing_fields,
        user_reference=user_reference,
    )


def serialize_listing_verification(verification: ListingVerification) -> dict[str, Any]:
    """Return a dict ready for ListingVerificationSchema."""
    return {
        "reapi_listing": verification.listing,
        "user_reference_listing": verification.user_reference,
        "source_label": "Verified from market data",
        "confidence_notes": tuple(verification.meta.confidence_notes),
        "missing_fields": tuple(verification.missing_fields),
    }


def _coerce_float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _coerce_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _coerce_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _dedupe(flags: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for flag in flags:
        if flag not in seen:
            ordered.append(flag)
            seen.add(flag)
    return ordered
