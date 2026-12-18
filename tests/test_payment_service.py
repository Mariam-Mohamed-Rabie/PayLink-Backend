
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import ANY, Mock

import pytest

from app.modules.payments.clients.biller_client import (
    BillerPaymentRequest,
    BillerPaymentResult,
    BillerPaymentStatus,
)
from app.modules.payments.clients.integration_exceptions import (
    IntegrationError,
    IntegrationOutcomeUnknownError,
)
from app.modules.payments.clients.wallet_client import WalletOperationResult
from app.modules.payments.services.fraud_context import FraudContext
from app.modules.payments.services.payment_service import PaymentService
from app.modules.payments.services.payment_state_manager import PaymentStatus


@pytest.fixture
def promotion_dependencies():
    service_repository = Mock()

    mock_service = Mock()
    mock_service.biller_id = 1
    mock_service.name = "electricity"

    service_repository.get_by_id.return_value = mock_service

    promotion_repository = Mock()
    promotion_repository.get_active_promotion.return_value = None

    return service_repository, promotion_repository


@pytest.fixture
def successful_wallet():
    wallet = Mock()
    wallet.hold_funds.return_value = WalletOperationResult(
        success=True,
        operation_reference="hold-001",
    )
    return wallet

@pytest.fixture
def successful_biller():
    biller = Mock()
    biller.submit_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.CONFIRMED,
        biller_reference="BILLER-001",
    )
    return biller

def test_create_payment_with_new_request(
    promotion_dependencies,
    successful_wallet,
    successful_biller,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-001"
    payment.service_id = 1
    payment.amount = Decimal("100.00")
    payment.payment_reference = "PAY-001"

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=Mock(),
        fee_calculator=fee_calculator,
        wallet_client=successful_wallet,
        biller_client=successful_biller,
        fraud_context_provider=Mock(),
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    result = service.create_payment(payment)

    assert result == payment
    assert payment.fee == Decimal("2.50")
    assert payment.total_amount == Decimal("102.50")
    assert payment.status == PaymentStatus.COMPLETED.value

    repository.get_by_idempotency_key.assert_called_once_with(
        1,
        "request-001",
    )
    service_repository.get_by_id.assert_called_once_with(1)

    promotion_repository.get_active_promotion.assert_called_once_with(
        1,
        ANY,
    )

    fee_calculator.calculate_fee.assert_called_once_with(
        "electricity",
        Decimal("100.00"),
        promotion_active=False,
    )

    repository.create.assert_called_once_with(payment)

    successful_wallet.hold_funds.assert_called_once_with(
        customer_id=1,
        amount=Decimal("102.50"),
        payment_reference="PAY-001",
    )


def test_create_payment_with_duplicate_request(
    promotion_dependencies,
    successful_wallet,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()

    existing_payment = Mock()
    existing_payment.customer_id = 1
    existing_payment.idempotency_key = "request-001"

    repository.get_by_idempotency_key.return_value = existing_payment

    new_payment = Mock()
    new_payment.customer_id = 1
    new_payment.idempotency_key = "request-001"

    fee_calculator = Mock()

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=Mock(),
        fee_calculator=fee_calculator,
        wallet_client=successful_wallet,
        biller_client=Mock(),
        fraud_context_provider=Mock(),
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    result = service.create_payment(new_payment)

    assert result is existing_payment

    repository.get_by_idempotency_key.assert_called_once_with(
        1,
        "request-001",
    )
    repository.create.assert_not_called()
    fee_calculator.calculate_fee.assert_not_called()
    service_repository.get_by_id.assert_not_called()
    promotion_repository.get_active_promotion.assert_not_called()
    successful_wallet.hold_funds.assert_not_called()


def test_same_idempotency_key_for_different_customers(
    promotion_dependencies,
    successful_wallet,
    successful_biller,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 2
    payment.idempotency_key = "request-001"
    payment.service_id = 1
    payment.amount = Decimal("100.00")
    payment.payment_reference = "PAY-002"

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=Mock(),
        fee_calculator=fee_calculator,
        wallet_client=successful_wallet,
        biller_client=successful_biller,
        fraud_context_provider=Mock(),
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    result = service.create_payment(payment)

    assert result == payment
    assert payment.fee == Decimal("2.50")
    assert payment.total_amount == Decimal("102.50")
    assert payment.status == PaymentStatus.COMPLETED.value

    repository.get_by_idempotency_key.assert_called_once_with(
        2,
        "request-001",
    )

    service_repository.get_by_id.assert_called_once_with(1)

    promotion_repository.get_active_promotion.assert_called_once_with(
        1,
        ANY,
    )

    fee_calculator.calculate_fee.assert_called_once_with(
        "electricity",
        Decimal("100.00"),
        promotion_active=False,
    )

    repository.create.assert_called_once_with(payment)


def test_create_payment_when_fraud_checks_pass(
    promotion_dependencies,
    successful_wallet,
    successful_biller,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-002"
    payment.service_id = 1
    payment.amount = Decimal("100.00")
    payment.payment_reference = "PAY-003"

    fraud_context = FraudContext(
        customer_id=1,
        amount=Decimal("100.00"),
        daily_total=Decimal("200.00"),
        daily_limit=Decimal("5000.00"),
        recent_payment_count=2,
        is_blocked=False,
    )

    fraud_context_provider = Mock()
    fraud_context_provider.build_context.return_value = fraud_context

    fraud_checker = Mock()
    fraud_checker.check_payment.return_value = True

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    repository.create.return_value = payment

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_client=successful_wallet,
        biller_client=successful_biller,
        fraud_context_provider=fraud_context_provider,
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    result = service.create_payment(payment)

    assert result == payment
    assert payment.status == PaymentStatus.COMPLETED.value
    assert payment.fee == Decimal("2.50")
    assert payment.total_amount == Decimal("102.50")

    service_repository.get_by_id.assert_called_once_with(1)

    promotion_repository.get_active_promotion.assert_called_once_with(
        1,
        ANY,
    )

    fee_calculator.calculate_fee.assert_called_once_with(
        "electricity",
        Decimal("100.00"),
        promotion_active=False,
    )

    fraud_context_provider.build_context.assert_called_once_with(payment)
    fraud_checker.check_payment.assert_called_once_with(fraud_context)

    repository.create.assert_called_once_with(payment)

    successful_wallet.hold_funds.assert_called_once_with(
        customer_id=1,
        amount=Decimal("102.50"),
        payment_reference="PAY-003",
    )


def test_create_payment_when_fraud_checks_fail(
    promotion_dependencies,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-003"
    payment.service_id = 1
    payment.amount = Decimal("15000.00")

    fraud_context = FraudContext(
        customer_id=1,
        amount=Decimal("15000.00"),
        daily_total=Decimal("0.00"),
        daily_limit=Decimal("5000.00"),
        recent_payment_count=0,
        is_blocked=False,
        rejection_reason=(
            "Payment amount exceeds the maximum allowed amount."
        ),
    )

    fraud_context_provider = Mock()
    fraud_context_provider.build_context.return_value = fraud_context

    fraud_checker = Mock()
    fraud_checker.check_payment.return_value = False

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    wallet_client = Mock()

    repository.create.return_value = payment

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_client=wallet_client,
        biller_client=Mock(),
        fraud_context_provider=fraud_context_provider,
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    result = service.create_payment(payment)

    assert result == payment
    assert payment.status == PaymentStatus.REJECTED.value
    assert payment.failure_reason == fraud_context.rejection_reason
    assert payment.fee == Decimal("2.50")
    assert payment.total_amount == Decimal("15002.50")

    service_repository.get_by_id.assert_called_once_with(1)

    promotion_repository.get_active_promotion.assert_called_once_with(
        1,
        ANY,
    )

    fraud_checker.check_payment.assert_called_once_with(fraud_context)
    repository.create.assert_called_once_with(payment)

    wallet_client.hold_funds.assert_not_called()


def test_create_payment_when_wallet_hold_fails(
    promotion_dependencies,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-wallet-fail"
    payment.service_id = 1
    payment.amount = Decimal("100.00")
    payment.payment_id = 103
    payment.payment_reference = "PAY-004"

    fraud_context = FraudContext(
        customer_id=1,
        amount=Decimal("100.00"),
        daily_total=Decimal("200.00"),
        daily_limit=Decimal("5000.00"),
        recent_payment_count=2,
        is_blocked=False,
    )

    fraud_context_provider = Mock()
    fraud_context_provider.build_context.return_value = fraud_context

    fraud_checker = Mock()
    fraud_checker.check_payment.return_value = True

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    wallet_client = Mock()
    wallet_client.hold_funds.return_value = WalletOperationResult(
        success=False,
        failure_reason="Insufficient wallet balance.",
    )

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_client=wallet_client,
        biller_client=Mock(),
        fraud_context_provider=fraud_context_provider,
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    result = service.create_payment(payment)

    assert result == payment
    assert payment.status == PaymentStatus.REJECTED.value
    assert payment.failure_reason == "Insufficient wallet balance."

    wallet_client.hold_funds.assert_called_once_with(
        customer_id=1,
        amount=Decimal("102.50"),
        payment_reference="PAY-004",
    )

    assert repository.add_state_history.call_count == 2

    assert repository.add_state_history.call_args_list[0].kwargs == {
        "payment_id": 103,
        "from_state": None,
        "to_state": PaymentStatus.INITIATED.value,
    }

    assert repository.add_state_history.call_args_list[1].kwargs == {
        "payment_id": 103,
        "from_state": PaymentStatus.INITIATED.value,
        "to_state": PaymentStatus.REJECTED.value,
    }


def test_create_payment_with_unknown_service(
    promotion_dependencies,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    service_repository.get_by_id.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-unknown"
    payment.service_id = 99
    payment.amount = Decimal("100.00")

    fee_calculator = Mock()

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=Mock(),
        fee_calculator=fee_calculator,
        wallet_client=Mock(),
        biller_client=Mock(),
        fraud_context_provider=Mock(),
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    with pytest.raises(ValueError, match="Unknown service ID: 99"):
        service.create_payment(payment)

    service_repository.get_by_id.assert_called_once_with(99)
    promotion_repository.get_active_promotion.assert_not_called()
    fee_calculator.calculate_fee.assert_not_called()
    repository.create.assert_not_called()


def test_create_payment_records_successful_lifecycle_states(
    promotion_dependencies,
    successful_wallet,
    successful_biller,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-history-001"
    payment.service_id = 1
    payment.amount = Decimal("100.00")
    payment.payment_id = 101
    payment.payment_reference = "PAY-005"

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    fraud_context = FraudContext(
        customer_id=1,
        amount=Decimal("100.00"),
        daily_total=Decimal("200.00"),
        daily_limit=Decimal("5000.00"),
        recent_payment_count=2,
        is_blocked=False,
    )

    fraud_context_provider = Mock()
    fraud_context_provider.build_context.return_value = fraud_context

    fraud_checker = Mock()
    fraud_checker.check_payment.return_value = True

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_client=successful_wallet,
        biller_client=successful_biller,
        fraud_context_provider=fraud_context_provider,
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    service.create_payment(payment)

    assert payment.status == PaymentStatus.COMPLETED.value

    assert repository.add_state_history.call_count == 4

    # Initial state
    assert repository.add_state_history.call_args_list[0].kwargs == {
        "payment_id": 101,
        "from_state": None,
        "to_state": PaymentStatus.INITIATED.value,
    }

    # Initiated -> FundsHeld
    assert repository.add_state_history.call_args_list[1].kwargs == {
        "payment_id": 101,
        "from_state": PaymentStatus.INITIATED.value,
        "to_state": PaymentStatus.FUNDS_HELD.value,
    }

    # FundsHeld -> SentToBiller
    assert repository.add_state_history.call_args_list[2].kwargs == {
        "payment_id": 101,
        "from_state": PaymentStatus.FUNDS_HELD.value,
        "to_state": PaymentStatus.SENT_TO_BILLER.value,
    }

    # SentToBiller -> Completed
    assert repository.add_state_history.call_args_list[3].kwargs == {
        "payment_id": 101,
        "from_state": PaymentStatus.SENT_TO_BILLER.value,
        "to_state": PaymentStatus.COMPLETED.value,
    }


def test_create_payment_records_rejected_transition(
    promotion_dependencies,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-history-002"
    payment.service_id = 1
    payment.amount = Decimal("15000.00")
    payment.payment_id = 102

    fraud_context = FraudContext(
        customer_id=1,
        amount=Decimal("15000.00"),
        daily_total=Decimal("0.00"),
        daily_limit=Decimal("5000.00"),
        recent_payment_count=0,
        is_blocked=False,
        rejection_reason=(
            "Payment amount exceeds the maximum allowed amount."
        ),
    )

    fraud_context_provider = Mock()
    fraud_context_provider.build_context.return_value = fraud_context

    fraud_checker = Mock()
    fraud_checker.check_payment.return_value = False

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    wallet_client = Mock()

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_client=wallet_client,
        biller_client=Mock(),
        fraud_context_provider=fraud_context_provider,
        service_repository=service_repository,
        promotion_repository=promotion_repository,
    )

    service.create_payment(payment)

    assert payment.status == PaymentStatus.REJECTED.value

    assert repository.add_state_history.call_count == 2

    assert repository.add_state_history.call_args_list[0].kwargs == {
        "payment_id": 102,
        "from_state": None,
        "to_state": PaymentStatus.INITIATED.value,
    }

    assert repository.add_state_history.call_args_list[1].kwargs == {
        "payment_id": 102,
        "from_state": PaymentStatus.INITIATED.value,
        "to_state": PaymentStatus.REJECTED.value,
    }

    wallet_client.hold_funds.assert_not_called()

def build_biller_test_service(
    promotion_dependencies,
    successful_wallet,
    biller_result,
    commission_service=None,
):
    service_repository, promotion_repository = promotion_dependencies

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    biller_client = Mock()
    biller_client.submit_payment.return_value = biller_result

    fraud_context_provider = Mock()
    fraud_checker = Mock()
    fraud_checker.check_payment.return_value = True

    fee_calculator = Mock()
    fee_calculator.calculate_fee.return_value = Decimal("2.50")

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=fraud_checker,
        fee_calculator=fee_calculator,
        wallet_client=successful_wallet,
        biller_client=biller_client,
        fraud_context_provider=fraud_context_provider,
        service_repository=service_repository,
        promotion_repository=promotion_repository,
        commission_service=commission_service,
    )

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "biller-request-001"
    payment.service_id = 1
    payment.amount = Decimal("100.00")
    payment.payment_reference = "PAY-BILLER-001"
    payment.payment_id = 201

    input_data = {
        "account_number": "123456789",
    }

    return (
        service,
        repository,
        biller_client,
        successful_wallet,
        payment,
        input_data,
    )


def test_biller_confirms_payment(
    promotion_dependencies,
    successful_wallet,
):
    service, _repository, biller, wallet, payment, input_data = (
        build_biller_test_service(
            promotion_dependencies,
            successful_wallet,
            BillerPaymentResult(
                status=BillerPaymentStatus.CONFIRMED,
                biller_reference="BILLER-001",
            ),
        )
    )

    result = service.create_payment(payment, input_data=input_data)

    assert result.status == PaymentStatus.COMPLETED.value

    biller.submit_payment.assert_called_once_with(
        BillerPaymentRequest(
            payment_reference="PAY-BILLER-001",
            service_id=1,
            amount=Decimal("100.00"),
            input_data=input_data,
        )
    )

    wallet.hold_funds.assert_called_once_with(
        customer_id=1,
        amount=Decimal("102.50"),
        payment_reference="PAY-BILLER-001",
    )

    wallet.release_hold.assert_not_called()


def test_biller_rejects_payment_and_wallet_releases_hold(
    promotion_dependencies,
    successful_wallet,
):
    successful_wallet.release_hold.return_value = WalletOperationResult(
        success=True,
        operation_reference="release-001",
    )

    service, _repository, _biller, wallet, payment, input_data = (
        build_biller_test_service(
            promotion_dependencies,
            successful_wallet,
            BillerPaymentResult(
                status=BillerPaymentStatus.REJECTED,
                failure_reason="Biller rejected the payment.",
            ),
        )
    )

    result = service.create_payment(payment, input_data=input_data)

    assert result.status == PaymentStatus.REFUNDED.value
    assert result.failure_reason == "Biller rejected the payment."

    wallet.release_hold.assert_called_once_with(
        customer_id=1,
        payment_reference="PAY-BILLER-001",
    )


def test_biller_timeout_keeps_payment_unknown_and_hold_active(
    promotion_dependencies,
    successful_wallet,
):
    service, _repository, _biller, wallet, payment, input_data = (
        build_biller_test_service(
            promotion_dependencies,
            successful_wallet,
            BillerPaymentResult(
                status=BillerPaymentStatus.TIMEOUT,
            ),
        )
    )

    result = service.create_payment(payment, input_data=input_data)

    assert result.status == PaymentStatus.UNKNOWN.value

    wallet.hold_funds.assert_called_once()
    wallet.release_hold.assert_not_called()


def test_biller_pending_keeps_payment_sent_to_biller(
    promotion_dependencies,
    successful_wallet,
):
    service, _repository, _biller, wallet, payment, input_data = (
        build_biller_test_service(
            promotion_dependencies,
            successful_wallet,
            BillerPaymentResult(
                status=BillerPaymentStatus.PENDING,
            ),
        )
    )

    result = service.create_payment(payment, input_data=input_data)

    assert result.status == PaymentStatus.SENT_TO_BILLER.value

    wallet.hold_funds.assert_called_once()
    wallet.release_hold.assert_not_called()

def test_biller_rejection_when_wallet_release_fails(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        _biller_client,
        wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.REJECTED,
            failure_reason="Biller rejected payment.",
        ),
    )

    wallet.release_hold.return_value = WalletOperationResult(
        success=False,
        failure_reason="Wallet service unavailable.",
    )

    result = service.create_payment(payment, input_data)

    assert result.status == PaymentStatus.FAILED.value

    wallet.release_hold.assert_called_once_with(
        customer_id=payment.customer_id,
        payment_reference=payment.payment_reference,
    )

    assert result.status != PaymentStatus.REFUNDED.value

def test_biller_timeout_schedules_first_retry(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository, 
        _biller_client, 
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    assert payment.status == PaymentStatus.UNKNOWN.value
    assert payment.retry_count == 0
    assert payment.next_retry_at is not None

def test_biller_unknown_exception_schedules_first_retry(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        repository,
        biller_client,
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.PENDING,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    biller_client.submit_payment.side_effect = (
        IntegrationOutcomeUnknownError(
            "Biller response could not be confirmed."
        )
    )

    before_payment = datetime.now()

    result = service.create_payment(payment, input_data)

    after_payment = datetime.now()

    assert result.status == PaymentStatus.UNKNOWN.value
    assert result.retry_count == 0

    assert (
        before_payment + timedelta(minutes=1)
        <= result.next_retry_at
        <= after_payment + timedelta(minutes=1)
    )

    assert repository.add_state_history.call_count == 4

    assert repository.add_state_history.call_args_list[3].kwargs == {
        "payment_id": 201,
        "from_state": PaymentStatus.SENT_TO_BILLER.value,
        "to_state": PaymentStatus.UNKNOWN.value,
    }

    biller_client.submit_payment.assert_called_once()

def test_query_payment_exception_schedules_next_retry(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        biller_client,
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    assert payment.status == PaymentStatus.UNKNOWN.value

    biller_client.query_payment.side_effect = IntegrationError(
        "Biller service unavailable."
    )

    retry_time = datetime.now()
    payment.next_retry_at = retry_time

    result = service.check_payment_status(
    payment,
    current_time=retry_time,
)
    assert result.status == PaymentStatus.UNKNOWN.value
    assert result.retry_count == 1
    assert result.next_retry_at == (
        retry_time + timedelta(minutes=5)
    )

    biller_client.query_payment.assert_called_once_with(
        payment.payment_reference
    )

def test_first_retry_pending_schedules_second_retry(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        biller_client,
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    first_retry_time = payment.next_retry_at

    biller_client.query_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.PENDING,
    )

    payment.next_retry_at = datetime.now()

    service.check_payment_status(payment)

    assert payment.status == PaymentStatus.UNKNOWN.value
    assert payment.retry_count == 1
    assert payment.next_retry_at > first_retry_time
    biller_client.query_payment.assert_called_once_with(
        payment.payment_reference
    )
    biller_client.submit_payment.assert_called_once()
def test_retry_confirmed_completes_payment(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        biller_client,
        wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    biller_client.query_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.CONFIRMED,
    )

    payment.next_retry_at = datetime.now()

    service.check_payment_status(payment)

    assert payment.status == PaymentStatus.COMPLETED.value
    assert payment.next_retry_at is None

    biller_client.query_payment.assert_called_once_with(
        payment.payment_reference
    )
    biller_client.submit_payment.assert_called_once()
    wallet.release_hold.assert_not_called() 
def test_retry_rejected_releases_wallet_hold(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        biller_client,
        wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    biller_client.query_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.REJECTED,
        failure_reason="Payment rejected by biller.",
    )

    payment.next_retry_at = datetime.now()

    service.check_payment_status(payment)

    assert payment.status == PaymentStatus.REFUNDED.value
    assert payment.failure_reason == "Payment rejected by biller."
    assert payment.next_retry_at is None

    biller_client.query_payment.assert_called_once_with(
        payment.payment_reference
    )
    wallet.release_hold.assert_called_once_with(
        customer_id=payment.customer_id,
        payment_reference=payment.payment_reference,
    )
    biller_client.submit_payment.assert_called_once()  
    
def test_retry_limit_keeps_payment_unknown_for_reconciliation(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        biller_client,
        wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    biller_client.query_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.PENDING,
    )

    for _ in range(3):
        payment.next_retry_at = datetime.now()
        service.check_payment_status(payment)

    assert payment.status == PaymentStatus.UNKNOWN.value
    assert payment.retry_count == 3
    assert payment.next_retry_at is None

    assert biller_client.query_payment.call_count == 3
    biller_client.submit_payment.assert_called_once()
    wallet.release_hold.assert_not_called() 

def test_retry_rejected_when_wallet_release_fails(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        biller_client,
        wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    biller_client.query_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.REJECTED,
        failure_reason="Payment rejected by biller.",
    )

    wallet.release_hold.return_value.success = False
    wallet.release_hold.return_value.failure_reason = (
        "Wallet service unavailable."
    )

    payment.next_retry_at = datetime.now()

    service.check_payment_status(payment)

    assert payment.status == PaymentStatus.FAILED.value
    assert payment.failure_reason == "Payment rejected by biller."
    assert payment.next_retry_at is None

    wallet.release_hold.assert_called_once_with(
        customer_id=payment.customer_id,
        payment_reference=payment.payment_reference,
    )


def test_commission_is_created_when_biller_confirms_payment(
    promotion_dependencies,
    successful_wallet,
):
    commission_service = Mock()

    (
        service,
        _repository,
        _biller, 
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.CONFIRMED,
        ),
        commission_service=commission_service,
    )

    payment.agent_id = 10

    result = service.create_payment(payment, input_data)

    assert result.status == PaymentStatus.COMPLETED.value

    commission_service.create_commission.assert_called_once_with(payment)


def test_commission_is_created_when_retry_confirms_payment(
    promotion_dependencies,
    successful_wallet,
):
    commission_service = Mock()

    (
        service,
        _repository,
        biller_client,
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
        commission_service=commission_service,
    )

    payment.agent_id = 10
    payment.retry_count = 0
    payment.next_retry_at = None

    service.create_payment(payment, input_data)

    assert payment.status == PaymentStatus.UNKNOWN.value
    commission_service.create_commission.assert_not_called()

    biller_client.query_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.CONFIRMED,
    )

    payment.next_retry_at = datetime.now()

    result = service.check_payment_status(payment)

    assert result.status == PaymentStatus.COMPLETED.value
    commission_service.create_commission.assert_called_once_with(payment)


@pytest.mark.parametrize(
    "biller_result, expected_status",
    [
        (
            BillerPaymentResult(
                status=BillerPaymentStatus.REJECTED,
                failure_reason="Payment rejected.",
            ),
            PaymentStatus.REFUNDED.value,
        ),
        (
            BillerPaymentResult(
                status=BillerPaymentStatus.TIMEOUT,
            ),
            PaymentStatus.UNKNOWN.value,
        ),
        (
            BillerPaymentResult(
                status=BillerPaymentStatus.PENDING,
            ),
            PaymentStatus.SENT_TO_BILLER.value,
        ),
    ],
)
def test_commission_is_not_created_when_payment_is_not_completed(
    promotion_dependencies,
    successful_wallet,
    biller_result,
    expected_status,
):
    commission_service = Mock()

    (
        service,
        _repository, 
        _biller, 
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        biller_result,
        commission_service=commission_service,
    )

    payment.agent_id = 10

    result = service.create_payment(payment, input_data)

    assert result.status == expected_status
    commission_service.create_commission.assert_not_called()
def test_retry_delays_follow_one_five_fifteen_minutes(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        _repository,
        biller_client,
        _wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.TIMEOUT,
        ),
    )

    before_payment = datetime.now()

    service.create_payment(payment, input_data)

    after_payment = datetime.now()

    # First retry: after 1 minute.
    assert payment.status == PaymentStatus.UNKNOWN.value
    assert (
        before_payment + timedelta(minutes=1)
        <= payment.next_retry_at
        <= after_payment + timedelta(minutes=1)
    )

    biller_client.query_payment.return_value = BillerPaymentResult(
        status=BillerPaymentStatus.PENDING,
    )

    # Second retry: after 5 minutes.
    first_retry_time = datetime(2026, 12, 18, 10, 0, 0)
    payment.next_retry_at = first_retry_time

    service.check_payment_status(
        payment,
        current_time=first_retry_time,
    )

    assert payment.retry_count == 1
    assert payment.next_retry_at == (
        first_retry_time + timedelta(minutes=5)
    )

    # Third retry: after 15 minutes.
    second_retry_time = payment.next_retry_at

    service.check_payment_status(
        payment,
        current_time=second_retry_time,
    )

    assert payment.retry_count == 2
    assert payment.next_retry_at == (
        second_retry_time + timedelta(minutes=15)
    )

    # After the third retry, wait for reconciliation.
    third_retry_time = payment.next_retry_at

    service.check_payment_status(
        payment,
        current_time=third_retry_time,
    )

    assert payment.retry_count == 3
    assert payment.next_retry_at is None
    assert payment.status == PaymentStatus.UNKNOWN.value

    assert biller_client.query_payment.call_count == 3
    biller_client.submit_payment.assert_called_once()

def test_biller_rejection_when_wallet_release_raises_exception(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        repository,
        _biller_client,
        wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.REJECTED,
            failure_reason="Biller rejected payment.",
        ),
    )

    wallet.release_hold.side_effect = IntegrationError(
        "Wallet service unavailable."
    )

    result = service.create_payment(payment, input_data)

    assert result.status == PaymentStatus.FAILED.value
    assert result.failure_reason == "Biller rejected payment."

    assert repository.add_state_history.call_count == 4

    wallet.release_hold.assert_called_once_with(
        customer_id=payment.customer_id,
        payment_reference=payment.payment_reference,
    )

def test_biller_submit_integration_error_is_propagated(
    promotion_dependencies,
    successful_wallet,
):
    (
        service,
        repository,
        biller_client,
        wallet,
        payment,
        input_data,
    ) = build_biller_test_service(
        promotion_dependencies,
        successful_wallet,
        BillerPaymentResult(
            status=BillerPaymentStatus.PENDING,
        ),
    )

    biller_client.submit_payment.side_effect = IntegrationError(
        "Biller service unavailable."
    )

    with pytest.raises(
        IntegrationError,
        match="Biller service unavailable.",
    ):
        service.create_payment(payment, input_data)

    assert payment.status == PaymentStatus.SENT_TO_BILLER.value

    assert repository.add_state_history.call_count == 3

    wallet.hold_funds.assert_called_once()
    biller_client.submit_payment.assert_called_once()