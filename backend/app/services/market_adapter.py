"""Utilities for applying REAPI market context to offer evaluations."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence

from ..models.analytics import FairValueBand
from ..models.market import ComparableSale, ListingSnapshot, ListingVerification, MarketContext, MarketMeta
from ..models.offer import OfferDetails

ACTIVE_LISTING_STATUSES = {"active", "coming soon", "new", "back on market", "live"}


def merge_market_data(
    details: OfferDetails,
    context: MarketContext,
    verification: ListingVerification | None = None,
) -> OfferDetails:
    """Override listing-derived values with the best REAPI-driven anchor."""
    authoritative_listing = verification.listing if verification else context.listing
    anchor_price = details.listing_price or effective_listing_anchor(details, context, authoritative_listing)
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
    if status and status not in ACTIVE_LISTING_STATUSES:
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
    lookup_listing = lookup.listing if lookup else None
    use_context_listing = not lookup_listing or not _listing_has_values(lookup_listing)
    listing_snapshot = context.listing if use_context_listing else lookup_listing
    combined_notes = [
        *(lookup_meta.confidence_notes or []),
        *(context_meta.confidence_notes or []),
    ]
    if use_context_listing and lookup:
        combined_notes.append("Listing verification derived from REAPI market context using address lookup.")
    verification_level = _determine_verification_level(lookup, context)
    missing_fields = _listing_missing_fields(listing_snapshot)
    if user_reference and missing_fields:
        combined_notes.append("Observed listing detail manually entered; treated as unverified reference.")
    if verification_level == "market_snapshot":
        combined_notes.append("No active MLS listing returned; showing area-based snapshot.")
    elif verification_level == "low_confidence_snapshot":
        combined_notes.append("Market data insufficient for MLS verification; provide observed values as reference.")
    market_type = _coerce_str(context.metrics.market_type) or _coerce_str(context.metrics.market_heat)
    median_price = context.comparables.median_price
    estimated_label = None
    estimated_confidence = None
    estimated_low = None
    estimated_high = None
    comparable_summary = _summarize_comps(context.comparables.sales)
    fair_value_ranges: Sequence[FairValueBand] = ()
    if verification_level != "listing_verified":
        anchor, low, high = _market_price_estimate(context)
        comps_count = len(context.comparables.sales)
        estimated_confidence = _confidence_label_from_count(comps_count)
        if anchor:
            estimated_label = "Estimated market price (area-based)"
            estimated_low = low
            estimated_high = high
            fair_value_ranges = _build_market_value_bands(anchor, comps_count)
    meta = MarketMeta(
        source=lookup_meta.source or context_meta.source,
        last_updated=lookup_meta.last_updated or context_meta.last_updated,
        confidence_notes=_dedupe(combined_notes),
    )
    return ListingVerification(
        listing=listing_snapshot,
        meta=meta,
        missing_fields=missing_fields,
        user_reference=user_reference,
        verification_level=verification_level,
        estimated_price_label=estimated_label,
        estimated_price_confidence=estimated_confidence,
        estimated_price_low=estimated_low,
        estimated_price_high=estimated_high,
        market_type=market_type,
        median_price=median_price,
        comparable_sales_summary=list(comparable_summary),
        fair_value_ranges=fair_value_ranges,
    )


def serialize_listing_verification(verification: ListingVerification) -> dict[str, Any]:
    """Return a dict ready for ListingVerificationSchema."""
    return {
        "reapi_listing": verification.listing,
        "user_reference_listing": verification.user_reference,
        "source_label": "Verified from market data",
        "confidence_notes": list(verification.meta.confidence_notes),
        "missing_fields": list(verification.missing_fields),
        "verification_level": verification.verification_level,
        "estimated_price_label": verification.estimated_price_label,
        "estimated_price_confidence": verification.estimated_price_confidence,
        "estimated_price_low": verification.estimated_price_low,
        "estimated_price_high": verification.estimated_price_high,
        "market_type": verification.market_type,
        "median_price": verification.median_price,
        "comparable_sales_summary": list(verification.comparable_sales_summary),
        "fair_value_ranges": list(verification.fair_value_ranges),
    }


LISTING_FIELD_MAP: dict[str, str] = {
    "listing_price": "list_price",
    "status": "status",
    "days_on_market": "days_on_market",
    "beds": "beds",
    "baths": "baths",
    "sqft": "sqft",
    "hoa_fee": "hoa_fee",
    "property_tax": "property_tax",
}


def _listing_has_values(listing: ListingSnapshot | None) -> bool:
    if not listing:
        return False
    return any(getattr(listing, attr) is not None for attr in LISTING_FIELD_MAP.values())


def _listing_missing_fields(listing: ListingSnapshot) -> list[str]:
    missing: list[str] = []
    for field_name, attr in LISTING_FIELD_MAP.items():
        if getattr(listing, attr) is None:
            missing.append(field_name)
    return missing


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


def _determine_verification_level(lookup: ListingVerification | None, context: MarketContext | None = None) -> str:
    if lookup and lookup.listing:
        status = (lookup.listing.status or "").lower()
        if status in ACTIVE_LISTING_STATUSES and lookup.listing.list_price is not None:
            return "listing_verified"
    if context and (context.comparables.median_price or context.comparables.sales):
        return "market_snapshot"
    return "low_confidence_snapshot"


def _market_price_estimate(context: MarketContext) -> tuple[float | None, float | None, float | None]:
    comps = context.comparables
    median = comps.median_price
    sqft = context.listing.sqft
    ppsqft = comps.average_ppsqft
    sqft_value = sqft * ppsqft if sqft and ppsqft else None
    if median and sqft_value:
        anchor = (median * 0.6) + (sqft_value * 0.4)
    else:
        anchor = median or sqft_value
    if anchor:
        low = round(anchor * 0.97, 2)
        high = round(anchor * 1.03, 2)
    else:
        low = high = None
    return anchor, low, high


def _confidence_label_from_count(count: int) -> str:
    if count >= 6:
        return "high"
    if count >= 3:
        return "medium"
    if count >= 1:
        return "low"
    return "insufficient"


def _confidence_score_from_count(count: int) -> float:
    if count <= 0:
        return 0.35
    base = 0.45 + min(0.4, count * 0.08)
    return round(min(base, 0.95), 2)


def _build_market_value_bands(anchor: float | None, comps_count: int) -> Sequence[FairValueBand]:
    if not anchor:
        return ()
    adjustments = [
        ("Conservative", -0.05, -0.015, "Negotiation cushion based on cooler comp outcomes."),
        ("Fair Market", -0.015, 0.015, "Centered on REAPI comp median and price-per-sqft blend."),
        ("Aggressive / Winning", 0.015, 0.05, "Reflects competitive positioning for hotter listings."),
    ]
    confidence = _confidence_score_from_count(comps_count)
    bands = []
    for label, low, high, explanation in adjustments:
        min_price = round(anchor * (1 + low), 2)
        max_price = round(anchor * (1 + high), 2)
        bands.append(FairValueBand(label=label, min_price=min_price, max_price=max_price, confidence=confidence, explanation=explanation))
    return tuple(bands)


def _summarize_comps(entries: Sequence[ComparableSale]) -> list[str]:
    summary: list[str] = []
    for sale in entries[:3]:
        price = f"${sale.sold_price:,.0f}" if sale.sold_price else "Unknown price"
        address = sale.address or "Comparable sale"
        distance = f"{sale.distance_miles:.1f} mi" if sale.distance_miles else None
        beds = f"{int(sale.beds)} bd" if sale.beds else None
        baths = f"{int(sale.baths)} ba" if sale.baths else None
        sqft = f"{int(sale.sqft)} sq ft" if sale.sqft else None
        attributes = ", ".join(filter(None, [beds, baths, sqft, distance]))
        note = f"{address}: {price}"
        if attributes:
            note = f"{note} ({attributes})"
        summary.append(note)
    return summary


def _dedupe(flags: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for flag in flags:
        if flag not in seen:
            ordered.append(flag)
            seen.add(flag)
    return ordered
