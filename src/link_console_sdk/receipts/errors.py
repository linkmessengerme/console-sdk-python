"""Typed domain refusals of the receipts write calls."""

from __future__ import annotations

from typing import Any

from ..errors import APIError
from .types import ReceiptRef


class ReceiptResultError(APIError):
    """A domain refusal (HTTP 4xx/5xx with a ``result`` code). ``code`` is the short code,
    for example ``RECIPIENT_NOT_FOUND``; each code has its own subclass."""

    def __init__(self, *, result: str, receipt: ReceiptRef | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        #: Full wire code, e.g. ``CREATE_RECEIPT_RESULT_CODE_RECIPIENT_NOT_FOUND``.
        self.result = result
        #: The receipt the service attached to the refusal, if any.
        self.receipt = receipt


# Create refusals.
class IdempotencyConflictError(ReceiptResultError): ...


class RecipientNotFoundError(ReceiptResultError): ...


class RecipientLimitError(ReceiptResultError): ...


class MerchantNotEnabledError(ReceiptResultError): ...


class PhoneSendNotAllowedError(ReceiptResultError): ...


class MiniappNotInProjectError(ReceiptResultError): ...


class InvalidTotalsError(ReceiptResultError): ...


class RefNotFoundError(ReceiptResultError): ...


class RefundExceedsTotalError(ReceiptResultError): ...


class SenderNotReadyError(ReceiptResultError):
    """Retry later with the same Idempotency-Key."""


# Mark-paid and cancel refusals.
class ReceiptNotFoundError(ReceiptResultError): ...


class NotInvoiceError(ReceiptResultError): ...


class InvoiceClosedError(ReceiptResultError): ...


ERROR_CLASSES: dict[str, type[ReceiptResultError]] = {
    "IDEMPOTENCY_CONFLICT": IdempotencyConflictError,
    "RECIPIENT_NOT_FOUND": RecipientNotFoundError,
    "RECIPIENT_LIMIT": RecipientLimitError,
    "MERCHANT_NOT_ENABLED": MerchantNotEnabledError,
    "PHONE_SEND_NOT_ALLOWED": PhoneSendNotAllowedError,
    "MINIAPP_NOT_IN_PROJECT": MiniappNotInProjectError,
    "INVALID_TOTALS": InvalidTotalsError,
    "REF_NOT_FOUND": RefNotFoundError,
    "REFUND_EXCEEDS_TOTAL": RefundExceedsTotalError,
    "SENDER_NOT_READY": SenderNotReadyError,
    "NOT_FOUND": ReceiptNotFoundError,
    "NOT_INVOICE": NotInvoiceError,
    "INVOICE_CLOSED": InvoiceClosedError,
}
