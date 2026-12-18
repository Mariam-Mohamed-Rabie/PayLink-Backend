"""Unit tests for the common request/result types (Part 1 code)."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from uuid import uuid4

import pytest

from paylink.integrations.schemas.biller_schemas import (
    BillerError,
    ErrorCode,
    InquiryRequest,
    InquiryResult,
    PaymentOutcome,
    PaymentRequest,
    PaymentResult,
)

ERROR = BillerError(ErrorCode.BILLER_REFUSED, "No.", "electroco")


class TestMoneyRules:
    @pytest.mark.parametrize("bad", [50.0, "50", 50, None])
    def test_amount_must_be_a_decimal(self, bad: object) -> None:
        with pytest.raises(TypeError):
            PaymentRequest(uuid4(), "electroco", "x", bad)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad", ["0", "-1", "1.001", "NaN", "Infinity"])
    def test_amount_must_be_positive_finite_with_two_decimals(self, bad: str) -> None:
        with pytest.raises(ValueError):
            PaymentRequest(uuid4(), "electroco", "x", Decimal(bad))

    def test_inquiry_amount_is_optional_but_checked_when_given(self) -> None:
        assert InquiryRequest("topupnet", "x", {}).amount is None
        with pytest.raises(ValueError):
            InquiryRequest("topupnet", "x", {}, Decimal("-5"))


class TestInquiryResult:
    def test_success_needs_an_amount(self) -> None:
        with pytest.raises(ValueError):
            InquiryResult("electroco")

    def test_failure_must_not_carry_an_amount(self) -> None:
        with pytest.raises(ValueError):
            InquiryResult("electroco", amount_due=Decimal("10"), error=ERROR)

    def test_ok_property(self) -> None:
        assert InquiryResult("electroco", amount_due=Decimal("10.00")).ok
        assert not InquiryResult("electroco", error=ERROR).ok


class TestPaymentResult:
    def test_refused_must_explain_why(self) -> None:
        with pytest.raises(ValueError):
            PaymentResult(uuid4(), "electroco", PaymentOutcome.REFUSED)

    @pytest.mark.parametrize("outcome", [PaymentOutcome.CONFIRMED, PaymentOutcome.ACCEPTED, PaymentOutcome.UNKNOWN])
    def test_other_outcomes_need_no_error(self, outcome: PaymentOutcome) -> None:
        assert PaymentResult(uuid4(), "electroco", outcome).error is None


def test_requests_and_results_are_immutable() -> None:
    request = PaymentRequest(uuid4(), "electroco", "x", Decimal("10"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.amount = Decimal("99")  # type: ignore[misc]


def test_outcome_values() -> None:
    assert {o.value for o in PaymentOutcome} == {"confirmed", "refused", "accepted", "unknown"}
