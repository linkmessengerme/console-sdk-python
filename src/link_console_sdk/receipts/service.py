"""Online receipts (``client.receipts``, scope ``receipts``) — sync and async."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from datetime import datetime
from typing import Any, TypeVar

from .._internal.idempotency import is_valid_idempotency_key
from .._internal.transport import AsyncHttpTransport, HttpTransport
from ..errors import APIError, InvalidResponseError, ValidationError
from .errors import ERROR_CLASSES, ReceiptResultError
from .types import (
    CancelInvoiceRequest,
    CreateReceiptRequest,
    MarkInvoicePaidRequest,
    PaymentInfo,
    Receipt,
    ReceiptKind,
    ReceiptLine,
    ReceiptRef,
)

_BASE = "/sdk/v1/receipts"
_MAX_KEY_LEN = 128
_INT64_MIN, _INT64_MAX = -9223372036854775808, 9223372036854775807
_CURRENCY_RE = re.compile(r"[A-Z]{3}")
_LOCALE_RE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
_RESULT_RE = re.compile(
    r"^(?:CREATE_RECEIPT|MARK_INVOICE_PAID|CANCEL_INVOICE)_RESULT_CODE_([A-Z_]+)$"
)
_T = TypeVar("_T")


def _int64_in(value: int) -> str:
    if type(value) is not int or not _INT64_MIN <= value <= _INT64_MAX:
        raise ValidationError("amount must be an int64 integer")
    return str(value)


def _time_in(value: str | datetime) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValidationError("datetime must be timezone-aware")
        return value.isoformat()
    if not isinstance(value, str) or not value:
        raise ValidationError("timestamp must be an RFC 3339 string or datetime")
    return value


def _payment_in(p: PaymentInfo) -> dict[str, Any]:
    out: dict[str, Any] = {"method": p.method.value}
    if p.label:
        out["label"] = p.label
    return out


def _create_body(req: CreateReceiptRequest) -> dict[str, Any]:
    if req.kind is ReceiptKind.UNSPECIFIED:
        raise ValidationError("kind is required")
    if req.phone and req.miniapp_subject is not None:
        raise ValidationError("set either phone or miniapp_subject, not both")
    if not _CURRENCY_RE.fullmatch(req.currency or ""):
        raise ValidationError("currency is required: an ISO 4217 code in upper case, such as USD")
    if len(req.locale or "") > 35 or not _LOCALE_RE.fullmatch(req.locale or ""):
        raise ValidationError("locale is required: a BCP 47 language tag, such as en-US")
    body: dict[str, Any] = {"kind": ReceiptKind(req.kind).value}
    if req.external_id:
        body["external_id"] = req.external_id
    if req.phone:
        body["phone"] = req.phone
    if req.miniapp_subject is not None:
        subject = req.miniapp_subject
        body["miniapp_subject"] = {"app_id": subject.app_id, "sub": subject.sub}
    for key in ("number", "currency", "locale", "purpose", "ref_receipt_id"):
        value = getattr(req, key)
        if value:
            body[key] = value
    if req.lines:
        body["lines"] = [
            {
                "name": line.name,
                **({"pack": line.pack} if line.pack else {}),
                "qty": line.qty,
                "unit_price": _int64_in(line.unit_price),
                "amount": _int64_in(line.amount),
            }
            for line in req.lines
        ]
    if req.delivery_fee is not None:
        body["delivery_fee"] = _int64_in(req.delivery_fee)
    if req.discount is not None:
        body["discount"] = _int64_in(req.discount)
    if req.payment is not None:
        body["payment"] = _payment_in(req.payment)
    if req.due_at is not None:
        body["due_at"] = _time_in(req.due_at)
    if req.total is not None:
        body["total"] = _int64_in(req.total)
    return body


def _invoice_ref(receipt_id: str, external_id: str) -> dict[str, Any]:
    if bool(receipt_id) == bool(external_id):
        raise ValidationError("set exactly one of receipt_id or external_id")
    return {"receipt_id": receipt_id} if receipt_id else {"external_id": external_id}


def _mark_paid_body(req: MarkInvoicePaidRequest) -> dict[str, Any]:
    body = _invoice_ref(req.receipt_id, req.external_id)
    if req.payment is not None:
        body["payment"] = _payment_in(req.payment)
    if req.paid_at is not None:
        body["paid_at"] = _time_in(req.paid_at)
    return body


def _cancel_body(req: CancelInvoiceRequest) -> dict[str, Any]:
    body = _invoice_ref(req.receipt_id, req.external_id)
    if req.reason:
        body["reason"] = req.reason
    return body


def external_id_key(external_id: str) -> str:
    """The Idempotency-Key ``create`` derives from an external id when no key is given:
    ``ext-`` + the first 40 lowercase hex characters of SHA-256 of the UTF-8 external id."""
    try:
        data = external_id.encode("utf-8")
    except UnicodeEncodeError as err:
        raise ValidationError("external_id must be valid UTF-8 text") from err
    return "ext-" + hashlib.sha256(data).hexdigest()[:40]


def _create_default_key(req: CreateReceiptRequest) -> str | None:
    return external_id_key(req.external_id) if req.external_id else None


def _invoice_default_key(prefix: str, receipt_id: str, external_id: str) -> str:
    return f"{prefix}-{receipt_id}" if receipt_id else f"{prefix}-{external_id_key(external_id)}"


def _resolve_key(key: str | None, default: str | None) -> str:
    key = key.strip() if key else None
    if not key:
        if default is None:
            raise ValidationError(
                "receipts.create needs an idempotency key or an external_id: pass "
                "idempotency_key=... or set external_id (the key is then derived from it)"
            )
        return default
    trimmed = key
    if len(trimmed) > _MAX_KEY_LEN or not is_valid_idempotency_key(trimmed):
        raise ValidationError(
            "idempotency_key must be 1-128 characters of letters, digits, '_', '-' or ':'"
        )
    return trimmed


def _str(value: Any, default: str | None = None) -> str:
    if value is None and default is not None:
        return default
    if not isinstance(value, str):
        raise ValueError("expected string")
    return value


def _opt_str(value: Any) -> str | None:
    return None if value is None else _str(value)


def _int(value: Any) -> int:
    if value is None:
        return 0
    if type(value) is not int:
        raise ValueError("expected integer")
    return value


def _int64(value: Any) -> int:
    if value is None:
        return 0
    if not isinstance(value, str) or not re.fullmatch(r"-?(0|[1-9][0-9]{0,18})", value):
        raise ValueError("expected int64 decimal string")
    result = int(value)
    if not _INT64_MIN <= result <= _INT64_MAX:
        raise ValueError("int64 out of range")
    return result


def _float(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("expected number")
    return float(value)


def _kind(value: Any) -> ReceiptKind | str:
    """Known kinds become :class:`ReceiptKind`; a value this SDK does not know yet is kept
    as the raw string instead of failing a request that already succeeded."""
    if value is None:
        return ReceiptKind.UNSPECIFIED
    raw = _str(value)
    try:
        return ReceiptKind(raw)
    except ValueError:
        return raw


def _ref(o: dict[str, Any]) -> ReceiptRef:
    rid = _str(o["id"])
    if not rid:
        raise ValueError("empty id")
    return ReceiptRef(
        id=rid,
        number=_str(o.get("number"), ""),
        kind=_kind(o.get("kind")),
        state=_str(o.get("state"), ""),
        revision=_int(o.get("revision")),
        delivery_status=_str(o.get("delivery_status"), ""),
        verify_url=_str(o.get("verify_url"), ""),
        issued_at=_opt_str(o.get("issued_at")),
    )


def _line(o: dict[str, Any]) -> ReceiptLine:
    return ReceiptLine(
        name=_str(o.get("name"), ""),
        pack=_str(o.get("pack"), ""),
        qty=_float(o.get("qty")),
        unit_price=_int64(o.get("unit_price")),
        amount=_int64(o.get("amount")),
    )


def _receipt(wire: dict[str, Any]) -> Receipt:
    o = wire["receipt"]
    rid = _str(o["id"])
    if not rid:
        raise ValueError("empty id")
    return Receipt(
        id=rid,
        external_id=_str(o.get("external_id"), ""),
        number=_str(o.get("number"), ""),
        kind=_kind(o.get("kind")),
        state=_str(o.get("state"), ""),
        revision=_int(o.get("revision")),
        delivery_status=_str(o.get("delivery_status"), ""),
        delivery_error=_str(o.get("delivery_error"), ""),
        verify_url=_str(o.get("verify_url"), ""),
        issued_at=_opt_str(o.get("issued_at")),
        currency=_str(o.get("currency"), ""),
        total=_int64(o.get("total")),
        refunded_total=_int64(o.get("refunded_total")),
        due_at=_opt_str(o.get("due_at")),
        paid_at=_opt_str(o.get("paid_at")),
        lines=[_line(line) for line in o.get("lines") or []],
    )


def _ok_ref(wire: dict[str, Any]) -> ReceiptRef:
    match = _RESULT_RE.match(_str(wire["result"]))
    if match is None or match.group(1) != "OK":
        raise ValueError("unexpected result")
    return _ref(wire["receipt"])


def _decode(wire: dict[str, Any], decoder: Callable[[dict[str, Any]], _T]) -> _T:
    try:
        return decoder(wire)
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise InvalidResponseError("invalid receipts response") from err


def _refusal(err: APIError) -> Exception:
    """Converts a non-2xx answer carrying a ``result`` code into a typed error."""
    if not err.body:
        return err
    try:
        wire = json.loads(err.body)
        match = _RESULT_RE.match(wire["result"])
    except (ValueError, KeyError, TypeError):
        return err
    if match is None:
        return err
    receipt: ReceiptRef | None = None
    try:
        if wire.get("receipt") is not None:
            receipt = _ref(wire["receipt"])
    except (KeyError, TypeError, ValueError, AttributeError):
        receipt = None
    short = match.group(1)
    cls = ERROR_CLASSES.get(short, ReceiptResultError)
    return cls(
        result=wire["result"],
        receipt=receipt,
        status_code=err.status_code,
        message=f"receipts refusal {wire['result']}",
        code=short,
        request_id=err.request_id,
        body=err.body,
    )


class ReceiptsService:
    """Online receipts. Domain refusals raise :class:`ReceiptResultError` subclasses."""

    def __init__(self, transport: HttpTransport) -> None:
        self._transport = transport

    def _write(
        self, path: str, body: dict[str, Any], key: str | None, default: str | None
    ) -> ReceiptRef:
        resolved = _resolve_key(key, default)
        try:
            wire = self._transport.do_json("POST", path, body, idempotency_key=resolved)
        except APIError as err:
            raise _refusal(err) from err
        return _decode(wire, _ok_ref)

    def create(
        self, request: CreateReceiptRequest, *, idempotency_key: str | None = None
    ) -> ReceiptRef:
        """Issue a receipt. The same key and body returns the stored result (24 h).

        Without ``idempotency_key`` the key is derived from ``request.external_id`` (see
        :func:`external_id_key`); with neither a :class:`ValidationError` is raised before any
        request, so a retry can never create a duplicate receipt."""
        return self._write(
            _BASE, _create_body(request), idempotency_key, _create_default_key(request)
        )

    def mark_invoice_paid(
        self, request: MarkInvoicePaidRequest, *, idempotency_key: str | None = None
    ) -> ReceiptRef:
        """Mark an invoice paid. Idempotent by state on the server.

        Without ``idempotency_key`` the key is ``paid-<receipt_id>``."""
        return self._write(
            f"{_BASE}/invoices/mark-paid",
            _mark_paid_body(request),
            idempotency_key,
            _invoice_default_key("paid", request.receipt_id, request.external_id),
        )

    def cancel_invoice(
        self, request: CancelInvoiceRequest, *, idempotency_key: str | None = None
    ) -> ReceiptRef:
        """Cancel an invoice. Idempotent by state on the server.

        Without ``idempotency_key`` the key is ``cancel-<receipt_id>``."""
        return self._write(
            f"{_BASE}/invoices/cancel",
            _cancel_body(request),
            idempotency_key,
            _invoice_default_key("cancel", request.receipt_id, request.external_id),
        )

    def get(self, receipt_id: str) -> Receipt:
        """Read a receipt by id. An unknown id is an :class:`APIError` with HTTP 404."""
        if not receipt_id or not receipt_id.strip():
            raise ValidationError("receipt_id is required")
        wire = self._transport.do_json(
            "POST", f"{_BASE}/get", {"receipt_id": receipt_id}, retry_safe=True
        )
        return _decode(wire, _receipt)

    def get_by_external_id(self, external_id: str) -> Receipt:
        """Read a receipt by the merchant's external id."""
        if not external_id or not external_id.strip():
            raise ValidationError("external_id is required")
        wire = self._transport.do_json(
            "POST", f"{_BASE}/by-external-id", {"external_id": external_id}, retry_safe=True
        )
        return _decode(wire, _receipt)


class AsyncReceiptsService:
    """Async variant of :class:`ReceiptsService`."""

    def __init__(self, transport: AsyncHttpTransport) -> None:
        self._transport = transport

    async def _write(
        self, path: str, body: dict[str, Any], key: str | None, default: str | None
    ) -> ReceiptRef:
        resolved = _resolve_key(key, default)
        try:
            wire = await self._transport.do_json("POST", path, body, idempotency_key=resolved)
        except APIError as err:
            raise _refusal(err) from err
        return _decode(wire, _ok_ref)

    async def create(
        self, request: CreateReceiptRequest, *, idempotency_key: str | None = None
    ) -> ReceiptRef:
        """Issue a receipt. The same key and body returns the stored result (24 h).

        The key rules are those of :meth:`ReceiptsService.create`."""
        return await self._write(
            _BASE, _create_body(request), idempotency_key, _create_default_key(request)
        )

    async def mark_invoice_paid(
        self, request: MarkInvoicePaidRequest, *, idempotency_key: str | None = None
    ) -> ReceiptRef:
        """Mark an invoice paid. Idempotent by state on the server."""
        return await self._write(
            f"{_BASE}/invoices/mark-paid",
            _mark_paid_body(request),
            idempotency_key,
            _invoice_default_key("paid", request.receipt_id, request.external_id),
        )

    async def cancel_invoice(
        self, request: CancelInvoiceRequest, *, idempotency_key: str | None = None
    ) -> ReceiptRef:
        """Cancel an invoice. Idempotent by state on the server."""
        return await self._write(
            f"{_BASE}/invoices/cancel",
            _cancel_body(request),
            idempotency_key,
            _invoice_default_key("cancel", request.receipt_id, request.external_id),
        )

    async def get(self, receipt_id: str) -> Receipt:
        """Read a receipt by id. An unknown id is an :class:`APIError` with HTTP 404."""
        if not receipt_id or not receipt_id.strip():
            raise ValidationError("receipt_id is required")
        wire = await self._transport.do_json(
            "POST", f"{_BASE}/get", {"receipt_id": receipt_id}, retry_safe=True
        )
        return _decode(wire, _receipt)

    async def get_by_external_id(self, external_id: str) -> Receipt:
        """Read a receipt by the merchant's external id."""
        if not external_id or not external_id.strip():
            raise ValidationError("external_id is required")
        wire = await self._transport.do_json(
            "POST", f"{_BASE}/by-external-id", {"external_id": external_id}, retry_safe=True
        )
        return _decode(wire, _receipt)
