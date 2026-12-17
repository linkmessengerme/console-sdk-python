"""Online receipts types. Amounts are minor currency units; int64 uses Python ``int``
(decimal strings on the wire). Responses never contain the recipient phone."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class ReceiptKind(str, Enum):
    UNSPECIFIED = "RECEIPT_KIND_UNSPECIFIED"
    SALE = "RECEIPT_KIND_SALE"
    REFUND = "RECEIPT_KIND_REFUND"
    INVOICE = "RECEIPT_KIND_INVOICE"


class PaymentMethod(str, Enum):
    UNSPECIFIED = "PAYMENT_METHOD_UNSPECIFIED"
    CASH_COURIER = "PAYMENT_METHOD_CASH_COURIER"
    CARD_COURIER = "PAYMENT_METHOD_CARD_COURIER"
    CARD_ONLINE = "PAYMENT_METHOD_CARD_ONLINE"
    LINK_BALANCE = "PAYMENT_METHOD_LINK_BALANCE"


@dataclass(frozen=True, slots=True)
class MiniappSubject:
    app_id: str
    sub: str


@dataclass(frozen=True, slots=True)
class ReceiptLineInput:
    name: str
    qty: float
    unit_price: int
    amount: int
    pack: str = ""


@dataclass(frozen=True, slots=True)
class ReceiptLine:
    name: str
    pack: str
    qty: float
    unit_price: int
    amount: int


@dataclass(frozen=True, slots=True)
class PaymentInfo:
    method: PaymentMethod
    label: str = ""


@dataclass(frozen=True, slots=True)
class CreateReceiptRequest:
    """Set exactly one of ``phone`` (E.164, only for merchants allowed to send by phone)
    or ``miniapp_subject`` for SALE and INVOICE; a REFUND goes to the recipient of the
    original receipt. ``total`` is optional with ``lines`` (it must equal
    sum(lines) + delivery_fee - discount) and required without them."""

    kind: ReceiptKind
    external_id: str = ""
    phone: str = ""
    miniapp_subject: MiniappSubject | None = None
    number: str = ""
    #: ISO 4217 code in upper case, for example USD. Required.
    currency: str = ""
    #: BCP 47 language tag of the receipt text, for example en-US. Required.
    locale: str = ""
    lines: list[ReceiptLineInput] = field(default_factory=list)
    delivery_fee: int | None = None
    discount: int | None = None
    payment: PaymentInfo | None = None
    purpose: str = ""
    #: REFUND only: the original receipt id.
    ref_receipt_id: str = ""
    #: RFC 3339 string or timezone-aware ``datetime``.
    due_at: str | datetime | None = None
    total: int | None = None


@dataclass(frozen=True, slots=True)
class MarkInvoicePaidRequest:
    """Set exactly one of ``receipt_id`` or ``external_id``. No ``paid_at`` means now."""

    receipt_id: str = ""
    external_id: str = ""
    payment: PaymentInfo | None = None
    paid_at: str | datetime | None = None


@dataclass(frozen=True, slots=True)
class CancelInvoiceRequest:
    """Set exactly one of ``receipt_id`` or ``external_id``."""

    receipt_id: str = ""
    external_id: str = ""
    reason: str = ""


@dataclass(frozen=True, slots=True)
class ReceiptRef:
    """Short view returned by the write routes. ``kind`` is a :class:`ReceiptKind`, or the raw
    wire string when the server sends a kind this SDK version does not know."""

    id: str
    number: str
    kind: ReceiptKind | str
    #: paid | awaiting | cancelled | expired | declined | refunded
    state: str
    revision: int
    #: pending | awaiting_consent | queued | sent | delivered | read | failed
    delivery_status: str
    #: Empty for test receipts.
    verify_url: str
    issued_at: str | None = None


@dataclass(frozen=True, slots=True)
class Receipt:
    """The merchant's read view of a receipt. ``kind`` is a :class:`ReceiptKind`, or the raw
    wire string when the server sends a kind this SDK version does not know."""

    id: str
    external_id: str
    number: str
    kind: ReceiptKind | str
    state: str
    revision: int
    delivery_status: str
    #: Why delivery failed (for example PRICE_NOT_SET, VAS_REJECTED); empty otherwise.
    delivery_error: str
    verify_url: str
    issued_at: str | None
    currency: str
    total: int
    refunded_total: int
    due_at: str | None
    paid_at: str | None
    lines: list[ReceiptLine]
