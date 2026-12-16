from unittest.mock import Mock

from app.modules.payments.services.payment_service import PaymentService


def test_create_payment_with_new_request():

    repository = Mock()

    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 1
    payment.idempotency_key = "request-001"

    repository.create.return_value = payment

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=Mock(),
        fee_calculator=Mock(),
        wallet_client=Mock(),
        biller_client=Mock()
    )

    result = service.create_payment(payment)

    assert result == payment

    repository.get_by_idempotency_key.assert_called_once_with(
        1,
        "request-001"
    )

    repository.create.assert_called_once_with(payment)


def test_create_payment_with_duplicate_request():

    repository = Mock()

    # Payment that was already saved
    existing_payment = Mock()
    existing_payment.customer_id = 1
    existing_payment.idempotency_key = "request-001"

    repository.get_by_idempotency_key.return_value = existing_payment

    # New request with the same idempotency key
    new_payment = Mock()
    new_payment.customer_id = 1
    new_payment.idempotency_key = "request-001"

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=Mock(),
        fee_calculator=Mock(),
        wallet_client=Mock(),
        biller_client=Mock()
    )

    result = service.create_payment(new_payment)

    assert result is existing_payment

    repository.get_by_idempotency_key.assert_called_once_with(
        1,
        "request-001"
    )

    repository.create.assert_not_called()

def test_same_idempotency_key_for_different_customers():

    repository = Mock()
    repository.get_by_idempotency_key.return_value = None

    payment = Mock()
    payment.customer_id = 2
    payment.idempotency_key = "request-001"

    repository.create.return_value = payment

    service = PaymentService(
        payment_repository=repository,
        fraud_checker=Mock(),
        fee_calculator=Mock(),
        wallet_client=Mock(),
        biller_client=Mock()
    )

    result = service.create_payment(payment)

    assert result == payment

    repository.get_by_idempotency_key.assert_called_once_with(
        2,
        "request-001"
    )

    repository.create.assert_called_once_with(payment)