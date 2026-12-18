from decimal import Decimal as D

import pytest

from paylink.biller.domain import (
    Biller,
    BillerDisabled,
    BillerService,
    BillNotPayable,
    DuplicateFieldName,
    DuplicateServiceCode,
    InvalidAmountRange,
    InvalidCode,
    InvalidFieldName,
    InvalidFieldType,
    ServiceDisabled,
    ServiceField,
    validate_amount,
)


def svc(**kw):
    base = dict(id=1, biller_id=1, code="monthly_bill", name="Bill",
                min_amount=D("10.00"), max_amount=D("5000.00"), is_active=True)
    base.update(kw)
    return BillerService(**base)


def biller(services=(), **kw):
    base = dict(id=1, category_id=1, code="electroco", name="ElectroCo", is_active=True,
                services=tuple(services))
    base.update(kw)
    return Biller(**base)


@pytest.mark.parametrize("code", ["A", "1abc", "has space", "x" * 40, "", None])
def test_invalid_codes(code):
    with pytest.raises(InvalidCode):
        biller(code=code)


def test_field_type_string_is_converted_and_checked():
    assert ServiceField("meter_number", "Meter", "number").field_type.value == "number"
    with pytest.raises(InvalidFieldType):
        ServiceField("meter_number", "Meter", "emoji")
    with pytest.raises(InvalidFieldName):
        ServiceField("meter_number", "  ", "text")


def test_required_fields_filter():
    s = svc(fields=(ServiceField("a1", "A", "text"), ServiceField("b1", "B", "text", is_required=False)))
    assert [f.name for f in s.required_fields()] == ["a1"]


def test_duplicate_field_names_rejected():
    f = ServiceField("meter", "Meter", "text")
    with pytest.raises(DuplicateFieldName):
        svc(fields=(f, f))


def test_duplicate_service_codes_rejected():
    with pytest.raises(DuplicateServiceCode):
        biller([svc(id=1), svc(id=2)])


@pytest.mark.parametrize("lo,hi", [(D("0"), D("10")), (D("-1"), D("10")), (D("20"), D("10")), (10, 20)])
def test_invalid_amount_range(lo, hi):
    with pytest.raises(InvalidAmountRange):
        svc(min_amount=lo, max_amount=hi)


def test_active_services_only():
    b = biller([svc(id=1, code="aa"), svc(id=2, code="bb", is_active=False)])
    assert [s.code for s in b.active_services()] == ["aa"]


def test_stricter_of_global_and_service_limits_wins():
    s = svc(min_amount=D("1.00"), max_amount=D("50000.00"))
    assert s.effective_min(D("5.00")) == D("5.00")
    assert s.effective_max(D("10000.00")) == D("10000.00")
    assert s.accepts_amount(D("5.00"), D("5.00"), D("10000.00"))
    assert not s.accepts_amount(D("4.99"), D("5.00"), D("10000.00"))


@pytest.mark.parametrize("amount", [D("10.00"), D("350.00"), D("5000.00")])
def test_validate_amount_accepts_in_range(amount):
    s = svc()
    validate_amount(s, biller([s]), amount)


@pytest.mark.parametrize("amount", [D("9.99"), D("5000.01"), D("NaN"), 100, 100.0])
def test_validate_amount_rejects_out_of_range(amount):
    s = svc()
    with pytest.raises(BillNotPayable):
        validate_amount(s, biller([s]), amount)


def test_validate_amount_rejects_disabled():
    s = svc()
    with pytest.raises(BillerDisabled):
        validate_amount(s, biller([s], is_active=False), D("100"))
    with pytest.raises(ServiceDisabled):
        d = svc(is_active=False)
        validate_amount(d, biller([d]), D("100"))
