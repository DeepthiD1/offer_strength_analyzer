"""Domain utilities for buyer and seller offers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .enums import ContingencyType, FinancingType
from .market import ListingSnapshot


@dataclass(slots=True)
class OfferDetails:
    property_address: str | None
    listing_price: float
    offer_price: float
    financing_type: FinancingType
    credit_score: int
    down_payment_percent: float
    closing_days: int
    earnest_money: float
    loan_preapproval: bool
    escalation_clause: bool
    contingencies: Sequence[ContingencyType] = field(default_factory=list)
    property_id: str | None = None
    listing_url: str | None = None
    reapi_listing: ListingSnapshot | None = None
    user_reference_listing: ListingSnapshot | None = None


@dataclass(slots=True)
class SellerOfferDetails(OfferDetails):
    offer_id: str = "offer"
    buyer_name: str | None = None
