"""Unit tests for deterministic scoring logic."""

from backend.app.models.enums import ContingencyType, FinancingType
from backend.app.models.offer import OfferDetails
from backend.app.services.scoring import evaluate_offer


def test_cash_over_ask_offer_scores_high():
    details = OfferDetails(
        property_address="123 Main St",
        listing_price=300_000,
        offer_price=315_000,
        financing_type=FinancingType.CASH,
        credit_score=780,
        down_payment_percent=40,
        closing_days=18,
        earnest_money=9_000,
        loan_preapproval=True,
        escalation_clause=True,
        contingencies=[],
    )

    result = evaluate_offer(details)

    assert result.overall_score > 80
    assert not result.risk_flags
    assert result.classification in {"Strong", "Very Strong"}


def test_contingent_slow_offer_scores_low():
    details = OfferDetails(
        property_address="456 Elm St",
        listing_price=450_000,
        offer_price=420_000,
        financing_type=FinancingType.FHA,
        credit_score=620,
        down_payment_percent=3.5,
        closing_days=50,
        earnest_money=2_000,
        loan_preapproval=False,
        escalation_clause=False,
        contingencies=[
            ContingencyType.INSPECTION,
            ContingencyType.APPRAISAL,
            ContingencyType.SALE_OF_HOME,
        ],
    )

    result = evaluate_offer(details)

    assert result.overall_score < 60
    assert len(result.risk_flags) >= 4
