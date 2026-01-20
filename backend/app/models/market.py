"""Data structures describing REAPI-derived market context."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .analytics import FairValueBand


@dataclass(slots=True)
class PriceHistoryEntry:
    date: str | None = None
    price: float | None = None
    event: str | None = None


@dataclass(slots=True)
class ComparableSale:
    address: str | None = None
    distance_miles: float | None = None
    sold_date: str | None = None
    sold_price: float | None = None
    beds: float | None = None
    baths: float | None = None
    sqft: float | None = None
    price_per_sqft: float | None = None


@dataclass(slots=True)
class ListingSnapshot:
    list_price: float | None = None
    status: str | None = None
    beds: float | None = None
    baths: float | None = None
    sqft: float | None = None
    year_built: int | None = None
    property_tax: float | None = None
    hoa_fee: float | None = None
    days_on_market: int | None = None
    price_history: list[PriceHistoryEntry] = field(default_factory=list)
    price_reduction_count: int | None = None


@dataclass(slots=True)
class ComparableStats:
    low_price: float | None = None
    median_price: float | None = None
    high_price: float | None = None
    average_ppsqft: float | None = None
    sales: list[ComparableSale] = field(default_factory=list)


@dataclass(slots=True)
class MarketMetrics:
    days_on_market: int | None = None
    area_avg_dom: int | None = None
    market_heat: str | None = None  # hot / neutral / slow
    market_type: str | None = None  # buyer / balanced / seller
    typical_closing_days: int | None = None
    earnest_money_percent: float | None = None  # expressed as decimal
    price_reduction_count: int | None = None


@dataclass(slots=True)
class MarketMeta:
    source: str = "REAPI"
    last_updated: str | None = None
    confidence_notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class MarketContext:
    listing: ListingSnapshot = field(default_factory=ListingSnapshot)
    comparables: ComparableStats = field(default_factory=ComparableStats)
    metrics: MarketMetrics = field(default_factory=MarketMetrics)
    meta: MarketMeta = field(default_factory=MarketMeta)


@dataclass(slots=True)
class ListingVerification:
    listing: ListingSnapshot = field(default_factory=ListingSnapshot)
    meta: MarketMeta = field(default_factory=MarketMeta)
    missing_fields: list[str] = field(default_factory=list)
    user_reference: ListingSnapshot | None = None
    verification_level: str = "low_confidence_snapshot"
    estimated_price_label: str | None = None
    estimated_price_confidence: str | None = None
    estimated_price_low: float | None = None
    estimated_price_high: float | None = None
    market_type: str | None = None
    median_price: float | None = None
    comparable_sales_summary: list[str] = field(default_factory=list)
    fair_value_ranges: Sequence[FairValueBand] = field(default_factory=tuple)


EMPTY_CONTEXT = MarketContext()
