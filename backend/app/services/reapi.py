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
        self,
        *,
        property_id: str | None = None,
        listing_url: str | None = None,
        property_address: str | None = None,
    ) -> ListingVerification:
        """Return authoritative listing facts for UI prefill."""
        if not self._base_url or not self.settings.reapi_api_key:
            return _blank_verification("REAPI credentials missing; unable to verify listing facts.")
        if not (property_id or listing_url or property_address):
            return _blank_verification("Provide property_id, listing_url, or property_address to verify listing facts.")

        url = f"{self._base_url}/v1/listings/lookup"
        params: dict[str, str] = {}
        if property_id:
            params["property_id"] = property_id
        if listing_url:
            params["listing_url"] = listing_url
        if property_address:
            params["address"] = property_address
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
        metrics_data = payload.get("market") or payload.get("metrics") or {}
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
        avg_ppsqft = _coalesce(comps_data, "avg_price_per_sqft", "avgPricePerSqft")
        if avg_ppsqft is None and sales:
            values = [sale.price_per_sqft for sale in sales if sale.price_per_sqft]
            avg_ppsqft = sum(values) / len(values) if values else None
        comparables = ComparableStats(
            low_price=_safe_float(_coalesce(comps_data, "low_price", "lowPrice", "low")),
            median_price=_safe_float(_coalesce(comps_data, "median_price", "medianPrice", "median")),
            high_price=_safe_float(_coalesce(comps_data, "high_price", "highPrice", "high")),
            average_ppsqft=_safe_float(avg_ppsqft),
            sales=sales,
        )
        dom_value = _pick(
            _coalesce(metrics_data, "days_on_market", "daysOnMarket", "dom"),
            _coalesce(property_data, "days_on_market", "daysOnMarket", "dom"),
        )
        metrics = MarketMetrics(
            days_on_market=_safe_int(dom_value),
            area_avg_dom=_safe_int(_coalesce(metrics_data, "area_average_dom", "areaAverageDom")),
            market_heat=_safe_str(_coalesce(metrics_data, "market_heat", "marketHeat")),
            market_type=_safe_str(_coalesce(metrics_data, "market_type", "marketType")),
            typical_closing_days=_safe_int(_coalesce(metrics_data, "typical_closing_days", "typicalClosingDays")),
            earnest_money_percent=_safe_float(
                _coalesce(metrics_data, "earnest_money_percent", "earnestMoneyPercent")
            ),
            price_reduction_count=_safe_int(
                _coalesce(metrics_data, "price_cuts", "priceCuts", "price_reduction_count", "priceReductionCount")
            ),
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


def _coalesce(mapping: Any, *keys: str) -> Any:
    if not isinstance(mapping, dict):
        return None
    for key in keys:
        if key in mapping and mapping[key] not in (None, ""):
            return mapping[key]
    return None


def _pick(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return None


def _parse_price_history(entries: Any) -> list[PriceHistoryEntry]:
    history: list[PriceHistoryEntry] = []
    if not isinstance(entries, list):
        return history
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        history.append(
            PriceHistoryEntry(
                date=_safe_str(_coalesce(entry, "date", "eventDate")),
                price=_safe_float(_coalesce(entry, "price", "listPrice", "amount")),
                event=_safe_str(_coalesce(entry, "event", "type")),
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
                distance_miles=_safe_float(_coalesce(entry, "distance_miles", "distanceMiles", "distance")),
                sold_date=_safe_str(_coalesce(entry, "sold_date", "soldDate")),
                sold_price=_safe_float(_coalesce(entry, "sold_price", "soldPrice", "price")),
                beds=_safe_float(_coalesce(entry, "beds", "bedrooms")),
                baths=_safe_float(_coalesce(entry, "baths", "bathrooms")),
                sqft=_safe_float(_coalesce(entry, "sqft", "square_feet", "squareFeet")),
                price_per_sqft=_safe_float(_coalesce(entry, "price_per_sqft", "pricePerSqft")),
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
    hoa_section = fees_data.get("hoa") if isinstance(fees_data.get("hoa"), dict) else {}
    return ListingSnapshot(
        list_price=_safe_float(
            _coalesce(
                property_data,
                "list_price",
                "listPrice",
                "listing_price",
                "listingPrice",
                "price",
            )
        ),
        status=_safe_str(_coalesce(property_data, "status", "listing_status", "listingStatus")),
        beds=_safe_float(_coalesce(property_data, "beds", "bedrooms", "bed_count", "bedroomsTotal")),
        baths=_safe_float(_coalesce(property_data, "baths", "bathrooms", "bath_count", "bathroomsTotal")),
        sqft=_safe_float(
            _coalesce(
                property_data,
                "sqft",
                "square_feet",
                "squareFeet",
                "living_area",
                "livingArea",
            )
        ),
        year_built=_safe_int(_coalesce(property_data, "year_built", "yearBuilt")),
        property_tax=_safe_float(
            _pick(
                _coalesce(taxes_data, "annual", "annual_amount", "annualAmount", "property_tax", "propertyTax"),
                _coalesce(property_data, "property_tax", "propertyTax"),
            )
        ),
        hoa_fee=_safe_float(
            _pick(
                _coalesce(fees_data, "hoa_monthly", "hoaMonthly", "hoa_fee", "hoaFee", "hoa"),
                _coalesce(hoa_section, "monthly", "monthly_fee", "monthlyFee", "amount"),
                _coalesce(property_data, "hoa_fee", "hoaFee"),
            )
        ),
        days_on_market=_safe_int(
            _pick(
                _coalesce(property_data, "days_on_market", "daysOnMarket", "dom"),
                _coalesce(metrics_data, "days_on_market", "daysOnMarket", "dom"),
            )
        ),
        price_history=_parse_price_history(price_history),
        price_reduction_count=_safe_int(
            _pick(
                _coalesce(
                    property_data,
                    "price_reduction_count",
                    "priceReductionCount",
                    "price_cuts",
                    "priceCuts",
                ),
                _coalesce(metrics_data, "price_cuts", "priceCuts", "price_reduction_count", "priceReductionCount"),
            )
        ),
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
