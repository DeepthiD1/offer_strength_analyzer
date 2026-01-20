"""Pydantic schemas for request and response contracts."""

from __future__ import annotations

from typing import List, Sequence

from pydantic import BaseModel, Field, conlist, field_validator, model_validator

from ..models.enums import ContingencyType, FinancingType


class ListingSnapshotSchema(BaseModel):
    list_price: float | None = None
    status: str | None = None
    beds: float | None = None
    baths: float | None = None
    sqft: float | None = None
    hoa_fee: float | None = None
    property_tax: float | None = None
    days_on_market: int | None = None
    price_reduction_count: int | None = None

    class Config:
        from_attributes = True


class UserReferenceListingSchema(BaseModel):
    list_price: float | None = None
    status: str | None = None
    beds: float | None = None
    baths: float | None = None
    sqft: float | None = None
    hoa_fee: float | None = None
    property_tax: float | None = None
    days_on_market: int | None = None


class ListingVerificationSchema(BaseModel):
    reapi_listing: ListingSnapshotSchema
    user_reference_listing: UserReferenceListingSchema | None = None
    source_label: str = "Verified from market data"
    confidence_notes: Sequence[str] = ()
    missing_fields: Sequence[str] = ()
    verification_level: str = "low_confidence_snapshot"
    estimated_price_label: str | None = None
    estimated_price_confidence: str | None = None
    estimated_price_low: float | None = None
    estimated_price_high: float | None = None
    market_type: str | None = None
    median_price: float | None = None
    comparable_sales_summary: Sequence[str] = ()
    fair_value_ranges: Sequence[FairValueBandSchema] = ()


class ScoreBreakdownSchema(BaseModel):
    price: float
    financing: float
    credit: float
    down_payment: float
    closing: float
    contingencies: float
    earnest_money: float
    preapproval: float
    escalation: float

    class Config:
        from_attributes = True


class NegotiationRangeSchema(BaseModel):
    lower: float
    upper: float
    rationale: str

    class Config:
        from_attributes = True


class NegotiationSuggestionSchema(BaseModel):
    text: str
    projected_score: float | None = None

    class Config:
        from_attributes = True


class DataProvenanceSchema(BaseModel):
    source: str
    last_updated: str | None = None
    confidence_notes: Sequence[str] = ()

    class Config:
        from_attributes = True


class FairValueBandSchema(BaseModel):
    label: str
    min_price: float
    max_price: float
    confidence: float
    explanation: str

    class Config:
        from_attributes = True


class FairValueReportSchema(BaseModel):
    bands: Sequence[FairValueBandSchema]
    assumptions: Sequence[str]

    class Config:
        from_attributes = True


class MonthlyCostComponentSchema(BaseModel):
    label: str
    amount: float
    note: str

    class Config:
        from_attributes = True


class MonthlyCostSummarySchema(BaseModel):
    total_monthly: float
    cash_to_close_estimate: float
    components: Sequence[MonthlyCostComponentSchema]
    assumptions: Sequence[str]

    class Config:
        from_attributes = True


class RiskEntrySchema(BaseModel):
    name: str
    level: str
    explanation: str

    class Config:
        from_attributes = True


class NegotiationInsightSchema(BaseModel):
    label: str
    detail: str

    class Config:
        from_attributes = True


class RecommendationSummarySchema(BaseModel):
    range_text: str
    reasons: Sequence[str]
    risks_to_watch: Sequence[str]
    next_action: str

    class Config:
        from_attributes = True


class BuyerOfferRequest(BaseModel):
    property_id: str | None = Field(default=None, min_length=3, description="Provider-issued listing id.")
    listing_url: str | None = Field(default=None, min_length=5)
    property_address: str | None = Field(default=None, min_length=3)
    listing_price: float | None = Field(
        default=None,
        ge=0,
        description="Displayed listing price, overwritten by REAPI data when available.",
    )
    offer_price: float = Field(gt=0)
    financing_type: FinancingType
    credit_score: int = Field(ge=300, le=850)
    down_payment_percent: float = Field(ge=0, le=100)
    closing_days: int = Field(gt=0)
    contingencies: List[ContingencyType] = Field(default_factory=list)
    earnest_money: float = Field(ge=0)
    loan_preapproval: bool
    escalation_clause: bool = False
    user_reference_listing: UserReferenceListingSchema | None = Field(
        default=None, description="Optional observed data when REAPI is stale."
    )

    @field_validator("offer_price")
    @classmethod
    def offer_cannot_be_zero(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("Offer must be positive.")
        return value

    @model_validator(mode="after")
    def validate_lookup_identifier(cls, values: "BuyerOfferRequest") -> "BuyerOfferRequest":
        if not values.property_id and not values.listing_url and not values.property_address:
            raise ValueError("Provide property_id, listing_url, or property_address.")
        return values


class OfferStrengthResponse(BaseModel):
    overall_score: float
    strength_classification: str
    score_breakdown: ScoreBreakdownSchema
    risk_flags: Sequence[str]
    recommended_range: NegotiationRangeSchema | None
    negotiation_suggestions: Sequence[NegotiationSuggestionSchema]
    ai_summary: str
    data_provenance: DataProvenanceSchema
    fair_value_report: FairValueReportSchema
    monthly_cost_summary: MonthlyCostSummarySchema
    risk_assessment: Sequence[RiskEntrySchema]
    negotiation_insights: Sequence[NegotiationInsightSchema]
    recommendation_summary: RecommendationSummarySchema
    listing_verification: ListingVerificationSchema


class SellerOfferInput(BaseModel):
    offer_id: str = Field(..., min_length=1)
    buyer_name: str | None = None
    offer_price: float = Field(gt=0)
    financing_type: FinancingType
    credit_score: int = Field(ge=300, le=850)
    down_payment_percent: float = Field(ge=0, le=100)
    closing_days: int = Field(gt=0)
    contingencies: List[ContingencyType] = Field(default_factory=list)
    earnest_money: float = Field(ge=0)
    loan_preapproval: bool = False
    escalation_clause: bool = False


class SellerComparisonRequest(BaseModel):
    property_id: str | None = Field(default=None, min_length=3)
    listing_url: str | None = Field(default=None, min_length=5)
    property_address: str | None = Field(default=None, min_length=3)
    listing_price: float | None = Field(default=None, ge=0)
    user_reference_listing: UserReferenceListingSchema | None = None
    offers: conlist(SellerOfferInput, min_length=1)

    @model_validator(mode="after")
    def validate_lookup_identifier(cls, values: "SellerComparisonRequest") -> "SellerComparisonRequest":
        if not values.property_id and not values.listing_url and not values.property_address:
            raise ValueError("Provide property_id, listing_url, or property_address.")
        return values


class SellerRankedOffer(BaseModel):
    offer_id: str
    buyer_name: str | None = None
    overall_score: float
    strength_classification: str
    score_breakdown: ScoreBreakdownSchema
    risk_flags: Sequence[str]
    recommended_range: NegotiationRangeSchema | None


class BestOfferRecommendation(BaseModel):
    offer_id: str
    buyer_name: str | None = None
    summary: str


class SellerComparisonResponse(BaseModel):
    ranked_offers: Sequence[SellerRankedOffer]
    ai_summary: str
    best_offer_recommendation: BestOfferRecommendation
    listing_verification: ListingVerificationSchema


class ListingLookupRequest(BaseModel):
    property_id: str | None = Field(default=None, min_length=3)
    listing_url: str | None = Field(default=None, min_length=5)
    property_address: str | None = Field(default=None, min_length=3)
    user_reference_listing: UserReferenceListingSchema | None = None

    @model_validator(mode="after")
    def validate_lookup_identifier(cls, values: "ListingLookupRequest") -> "ListingLookupRequest":
        if not values.property_id and not values.listing_url and not values.property_address:
            raise ValueError("Provide property_id, listing_url, or property_address to verify listing facts.")
        return values


class ListingLookupResponse(BaseModel):
    listing_verification: ListingVerificationSchema
