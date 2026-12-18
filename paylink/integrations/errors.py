"""Errors raised by the Biller Integration module.

Normal business outcomes (a biller refusing a payment, a timeout) are NOT
exceptions: adapters return them inside InquiryResult / PaymentResult.
These exceptions are only for situations the caller cannot recover from
by itself: bad configuration, unknown biller, untrusted callback.
"""

from __future__ import annotations


class IntegrationError(Exception):
    """Base class for all Biller Integration errors."""


class IntegrationConfigError(IntegrationError):
    """A required setting (URL, secret, ...) is missing or invalid."""


class UnknownBillerError(IntegrationError):
    """No adapter is registered for the requested biller code."""


class CallbackAuthError(IntegrationError):
    """The callback has a missing or wrong shared secret (reply 401)."""


class CallbackPayloadError(IntegrationError):
    """The callback body is malformed or incomplete (reply 400)."""
