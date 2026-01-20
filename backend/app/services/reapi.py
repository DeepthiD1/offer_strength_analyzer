"""Client utilities for interacting with the Real Estate API (REAPI)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..core.config import get_settings
from ..models.market import (
    ComparableSale,
    ComparableStats,
    ListingSnapshot,
    ListingVerification,
    MarketContext,
    MarketMeta,
    MarketMetrics,
    PriceHistoryEntry,
    EMPTY_CONTEXT,
)

logger = logging.getLogger(__name__)


class REAPIClient:
    """Thin wrapper around REAPI endpoints used for listing + market context."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._base_url = (self.settings.reapi_base_url or "").rstrip("/")

    async def fetch_market_context(
        self,
        *,
        property_address: str | None = None,
        property_id: str | None = None,
        listing_url: str | None = None,
    ) -> MarketContext:
        """Return listing, comparable, and market velocity metadata."""
        if not self._base_url or not self.settings.reapi_api_key:
            return EMPTY_CONTEXT
        if not (property_address or property_id or listing_url):
            return EMPTY_CONTEXT

        url = f"{self._base_url}/v1/market/context"
        params: dict[str, str] = {}
        if property_address:
            params["address"] = property_address
        if property_id:
            params["property_id"] = property_id
        if listing_url:
            params["listing_url"] = listing_url
        headers = {
            "Authorization": f"Bearer {self.settings.reapi_api_key}",
            "Accept": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.settings.reapi_timeout_seconds) as client:
                response = await client.get(url, params=params, headers=headers)
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
        except httpx.HTTPError as exc:  # pragma: no cover - network variability
            logger.warning("REAPI request failed: %s", exc)
            return EMPTY_CONTEXT

        return self._parse_market_context(payload)

    async def fetch_listing(
        self, *, property_id: str | None = None, listing_url: str | None = None
    ) -> ListingVerification:
        """Return authoritative listing facts for UI prefill."""
        if not self._base_url or not self.settings.reapi_api_key:
            return _blank_verification("REAPI credentials missing; unable to verify listing facts.")
        if not (property_id or listing_url):
            return _blank_verification("Provide property_id or listing_url to verify listing facts.")

        url = f"{self._base_url}/v1/listings/lookup"
        params: dict[str, str] = {}
        if property_id:
            params["property_id"] = property_id
        if listing_url:
            params["listing_url"] = listing_url
        headers = {
            "Authorization": f"Bearer {self.settings.reapi_api_key}",
            "Accept": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.settings.reapi_timeout_seconds) as client:
                response = await client.get(url, params=params, headers=headers)
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
        except httpx.HTTPError as exc:  # pragma: no cover - network variability
            logger.warning("REAPI listing lookup failed: %s", exc)
            return _blank_verification("Unable to verify listing facts from REAPI at this time.")

        property_data = payload.get("property") or payload.get("listing") or payload
        taxes_data = payload.get("taxes") or property_data.get("taxes") or {}
        fees_data = payload.get("fees") or property_data.get("fees") or {}
        metrics_data = payload.get("market") or payload.get("metrics") or {}
        listing = _build_listing_snapshot(
            property_data,
            taxes_data=taxes_data,
            fees_data=fees_data,
            metrics_data=metrics_data,
            price_history_data=payload.get("price_history"),
        )
        meta = MarketMeta(
            source=_safe_str(payload.get("source")) or "REAPI",
            last_updated=_safe_str(payload.get("last_updated")),
            confidence_notes=_listing_confidence_notes(listing),
        )
        return ListingVerification(
            listing=listing,
            meta=meta,
            missing_fields=_listing_missing_fields(listing),
        )

    @staticmethod
    def _parse_market_context(payload: dict[str, Any]) -> MarketContext:
        property_data = payload.get("property") or payload.get("listing") or {}
        comps_data = payload.get("comparables") or payload.get("comps") or {}
        metrics_data = payload.get("market") or {}
        taxes_data = payload.get("taxes") or {}
        fees_data = payload.get("fees") or {}

        listing = _build_listing_snapshot(
            property_data,
            taxes_data=taxes_data,
            fees_data=fees_data,
            metrics_data=metrics_data,
            price_history_data=payload.get("price_history"),
        )
        sales = _parse_comparables(comps_data.get("sales") or comps_data.get("recent") or [])
        avg_ppsqft = comps_data.get("avg_price_per_sqft")
        if avg_ppsqft is None and sales:
            values = [sale.price_per_sqft for sale in sales if sale.price_per_sqft]
            avg_ppsqft = sum(values) / len(values) if values else None
        comparables = ComparableStats(
            low_price=_safe_float(comps_data.get("low_price") or comps_data.get("low")),
            median_price=_safe_float(comps_data.get("median_price") or comps_data.get("median")),
            high_price=_safe_float(comps_data.get("high_price") or comps_data.get("high")),
            average_ppsqft=_safe_float(avg_ppsqft),
            sales=sales,
        )
        metrics = MarketMetrics(
            days_on_market=_safe_int(metrics_data.get("days_on_market") or property_data.get("days_on_market")),
            area_avg_dom=_safe_int(metrics_data.get("area_average_dom")),
            market_heat=_safe_str(metrics_data.get("market_heat")),
            market_type=_safe_str(metrics_data.get("market_type")),
            typical_closing_days=_safe_int(metrics_data.get("typical_closing_days")),
            earnest_money_percent=_safe_float(metrics_data.get("earnest_money_percent")),
            price_reduction_count=_safe_int(metrics_data.get("price_cuts")),
        )
        meta = MarketMeta(
            source=_safe_str(payload.get("source")) or "REAPI",
            last_updated=_safe_str(payload.get("last_updated")),
            confidence_notes=_build_market_confidence_notes(listing, comparables),
        )

        return MarketContext(listing=listing, comparables=comparables, metrics=metrics, meta=meta)


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _safe_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_price_history(entries: Any) -> list[PriceHistoryEntry]:
    history: list[PriceHistoryEntry] = []
    if not isinstance(entries, list):
        return history
    for entry in entries:
        history.append(
            PriceHistoryEntry(
                date=_safe_str(entry.get("date")) if isinstance(entry, dict) else None,
                price=_safe_float(entry.get("price")) if isinstance(entry, dict) else None,
                event=_safe_str(entry.get("event")) if isinstance(entry, dict) else None,
            )
        )
    return history


def _parse_comparables(entries: Any) -> list[ComparableSale]:
    comps: list[ComparableSale] = []
    if not isinstance(entries, list):
        return comps
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        comps.append(
            ComparableSale(
                address=_safe_str(entry.get("address")),
                distance_miles=_safe_float(entry.get("distance_miles") or entry.get("distance")),
                sold_date=_safe_str(entry.get("sold_date")),
                sold_price=_safe_float(entry.get("sold_price") or entry.get("price")),
                beds=_safe_float(entry.get("beds")),
                baths=_safe_float(entry.get("baths")),
                sqft=_safe_float(entry.get("sqft")),
                price_per_sqft=_safe_float(entry.get("price_per_sqft")),
            )
        )
    return comps


def _build_listing_snapshot(
    property_data: dict[str, Any] | None,
    *,
    taxes_data: dict[str, Any] | None = None,
    fees_data: dict[str, Any] | None = None,
    metrics_data: dict[str, Any] | None = None,
    price_history_data: Any = None,
) -> ListingSnapshot:
    property_data = property_data or {}
    taxes_data = taxes_data or {}
    fees_data = fees_data or {}
    metrics_data = metrics_data or {}
    price_history = price_history_data if price_history_data is not None else property_data.get("price_history")
    return ListingSnapshot(
        list_price=_safe_float(property_data.get("list_price") or property_data.get("price")),
        status=_safe_str(property_data.get("status")),
        beds=_safe_float(property_data.get("beds")),
        baths=_safe_float(property_data.get("baths")),
        sqft=_safe_float(property_data.get("sqft")),
        year_built=_safe_int(property_data.get("year_built")),
        property_tax=_safe_float(taxes_data.get("annual") or property_data.get("property_tax")),
        hoa_fee=_safe_float(fees_data.get("hoa_monthly") or property_data.get("hoa_fee")),
        days_on_market=_safe_int(property_data.get("days_on_market") or metrics_data.get("days_on_market")),
        price_history=_parse_price_history(price_history),
        price_reduction_count=_safe_int(property_data.get("price_reduction_count") or metrics_data.get("price_cuts")),
    )


_LISTING_FIELD_ATTRS: dict[str, str] = {
    "listing_price": "list_price",
    "status": "status",
    "days_on_market": "days_on_market",
    "beds": "beds",
    "baths": "baths",
    "sqft": "sqft",
    "hoa_fee": "hoa_fee",
    "property_tax": "property_tax",
}

_LISTING_FIELD_NOTES: dict[str, str] = {
    "listing_price": "Listing price missing from REAPI response",
    "status": "Listing status missing from REAPI response",
    "days_on_market": "Days on market missing from REAPI response",
    "beds": "Bedroom count missing from REAPI response",
    "baths": "Bathroom count missing from REAPI response",
    "sqft": "Square footage missing from REAPI response",
    "hoa_fee": "HOA fees missing from REAPI response",
    "property_tax": "Property tax data missing from REAPI response",
}


def _listing_missing_fields(listing: ListingSnapshot) -> list[str]:
    missing: list[str] = []
    for key, attr in _LISTING_FIELD_ATTRS.items():
        if getattr(listing, attr) is None:
            missing.append(key)
    return missing


def _listing_confidence_notes(listing: ListingSnapshot) -> list[str]:
    notes = [_LISTING_FIELD_NOTES[field] for field in _listing_missing_fields(listing) if field in _LISTING_FIELD_NOTES]
    return _dedupe_notes(notes)


def _build_market_confidence_notes(listing: ListingSnapshot, comps: ComparableStats) -> list[str]:
    notes = _listing_confidence_notes(listing)
    if not comps.sales:
        notes.append("Comparable sales unavailable")
    elif len(comps.sales) < 3:
        notes.append("Fewer than 3 comparable sales")
    return _dedupe_notes(notes)


def _blank_verification(note: str) -> ListingVerification:
    return ListingVerification(
        listing=ListingSnapshot(),
        meta=MarketMeta(confidence_notes=[note]),
        missing_fields=list(_LISTING_FIELD_ATTRS.keys()),
    )


def _dedupe_notes(notes: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for note in notes:
        if note and note not in seen:
            ordered.append(note)
            seen.add(note)
    return ordered
