from __future__ import annotations

import inspect
import json
import re
from dataclasses import replace
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

from link_console_sdk import (
    APIError,
    AsyncConsoleClient,
    ConsoleClient,
    RetryConfig,
    ValidationError,
    receipts,
)

RECEIPT_ID = "0b6c1d36-9a4e-4d3c-8f55-0a5b1f7a2c10"
REF = {
    "id": RECEIPT_ID,
    "number": "A-1",
    "kind": "RECEIPT_KIND_SALE",
    "state": "paid",
    "revision": 1,
    "delivery_status": "queued",
    "verify_url": "https://verify.example/r/abc",
    "issued_at": "2026-12-01T10:00:00Z",
}

def sale() -> receipts.CreateReceiptRequest:
    return receipts.CreateReceiptRequest(
        external_id="order-1",
        kind=receipts.ReceiptKind.SALE,
        phone="+15555550100",
        currency="USD",
        locale="en-US",
        delivery_fee=100,
        lines=[receipts.ReceiptLineInput(name="Tea", qty=2, unit_price=500, amount=1000)],
    )


def setup(
    key_file: str,
    asynchronous: bool,
    status: int,
    body: Any,
    retry: bool = False,
) -> tuple[Any, list[str], list[httpx.Request], Any]:
    scopes: list[str] = []
    requests: list[httpx.Request] = []

    def route(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/oauth/v1/token":
            scopes.append(parse_qs(req.content.decode())["scope"][0])
            return httpx.Response(200, json={"access_token": "rcpt-token", "expires_in": 900})
        requests.append(req)
        return httpx.Response(status, json=body)

    http: Any = (httpx.AsyncClient if asynchronous else httpx.Client)(
        transport=httpx.MockTransport(route)
    )
    cls: Any = AsyncConsoleClient if asynchronous else ConsoleClient
    client = cls.from_credentials_json(
        key_file,
        http_client=http,
        retry=RetryConfig(max_retries=2, initial_backoff=0.001, max_backoff=0.001)
        if retry
        else False,
    )
    return client, scopes, requests, http


async def call(client: Any, method: str, *args: Any, **kwargs: Any) -> Any:
    result = getattr(client.receipts, method)(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result


async def close(http: Any, asynchronous: bool) -> None:
    if asynchronous:
        await http.aclose()
    else:
        http.close()


MODES = pytest.mark.parametrize("asynchronous", [False, True])


@MODES
async def test_create_sends_idempotency_key_and_scope(key_file: str, asynchronous: bool) -> None:
    client, scopes, requests, http = setup(
        key_file, asynchronous, 200, {"result": "CREATE_RECEIPT_RESULT_CODE_OK", "receipt": REF}
    )
    try:
        ref = await call(client, "create", sale())
        assert scopes == ["receipts"]
        req = requests[0]
        assert req.method == "POST" and req.url.path == "/sdk/v1/receipts"
        assert req.headers["authorization"] == "Bearer rcpt-token"
        assert req.headers["idempotency-key"] == receipts.external_id_key("order-1")
        assert re.fullmatch(r"ext-[0-9a-f]{40}", req.headers["idempotency-key"])
        assert json.loads(req.content) == {
            "external_id": "order-1",
            "kind": "RECEIPT_KIND_SALE",
            "phone": "+15555550100",
            "currency": "USD",
            "locale": "en-US",
            "delivery_fee": "100",
            "lines": [{"name": "Tea", "qty": 2, "unit_price": "500", "amount": "1000"}],
        }
        assert ref.id == RECEIPT_ID and ref.kind is receipts.ReceiptKind.SALE
        assert ref.delivery_status == "queued" and ref.revision == 1
        assert ref.issued_at == "2026-12-01T10:00:00Z"
    finally:
        await close(http, asynchronous)


@MODES
async def test_create_passes_caller_idempotency_key(key_file: str, asynchronous: bool) -> None:
    client, _, requests, http = setup(
        key_file, asynchronous, 200, {"result": "CREATE_RECEIPT_RESULT_CODE_OK", "receipt": REF}
    )
    try:
        await call(client, "create", sale(), idempotency_key="order-1:v1")
        assert requests[0].headers["idempotency-key"] == "order-1:v1"
        for bad in ("bad key", "x" * 129):
            with pytest.raises(ValidationError):
                await call(client, "create", sale(), idempotency_key=bad)
        assert len(requests) == 1
    finally:
        await close(http, asynchronous)


def test_external_id_key_shared_vector() -> None:
    # Shared across all Console SDKs.
    assert receipts.external_id_key("order-42") == "ext-3bf8b157c4238eefe5ae4a66eca81c6b887d4dce"


@MODES
async def test_create_without_key_or_external_id_is_refused_locally(
    key_file: str, asynchronous: bool
) -> None:
    client, _, requests, http = setup(
        key_file, asynchronous, 200, {"result": "CREATE_RECEIPT_RESULT_CODE_OK", "receipt": REF}
    )
    try:
        request = replace(sale(), external_id="")
        with pytest.raises(ValidationError) as info:
            await call(client, "create", request)
        assert "idempotency_key" in str(info.value) and "external_id" in str(info.value)
        assert requests == []
        await call(client, "create", request, idempotency_key="k-1")
        assert requests[0].headers["idempotency-key"] == "k-1"
    finally:
        await close(http, asynchronous)


@MODES
async def test_blank_idempotency_key_counts_as_not_given(
    key_file: str, asynchronous: bool
) -> None:
    client, _, requests, http = setup(
        key_file, asynchronous, 200, {"result": "CREATE_RECEIPT_RESULT_CODE_OK", "receipt": REF}
    )
    try:
        await call(
            client, "create", replace(sale(), external_id="order-42"), idempotency_key="   "
        )
        assert requests[0].headers["idempotency-key"] == (
            "ext-3bf8b157c4238eefe5ae4a66eca81c6b887d4dce"
        )
        with pytest.raises(ValidationError) as info:
            await call(client, "create", replace(sale(), external_id=""), idempotency_key="")
        assert "external_id" in str(info.value)
        await call(
            client,
            "cancel_invoice",
            receipts.CancelInvoiceRequest(receipt_id=RECEIPT_ID),
            idempotency_key=" ",
        )
        assert requests[1].headers["idempotency-key"] == f"cancel-{RECEIPT_ID}"
        assert len(requests) == 2
        with pytest.raises(ValidationError):
            await call(client, "create", replace(sale(), external_id="a\ud800"))
    finally:
        await close(http, asynchronous)


@MODES
async def test_mark_paid_and_cancel_use_deterministic_keys(
    key_file: str, asynchronous: bool
) -> None:
    client, _, requests, http = setup(
        key_file, asynchronous, 200, {"result": "MARK_INVOICE_PAID_RESULT_CODE_OK", "receipt": REF}
    )
    try:
        await call(
            client, "mark_invoice_paid", receipts.MarkInvoicePaidRequest(receipt_id=RECEIPT_ID)
        )
        assert requests[0].headers["idempotency-key"] == f"paid-{RECEIPT_ID}"
        await call(client, "cancel_invoice", receipts.CancelInvoiceRequest(receipt_id=RECEIPT_ID))
        assert requests[1].headers["idempotency-key"] == f"cancel-{RECEIPT_ID}"
        await call(
            client,
            "cancel_invoice",
            receipts.CancelInvoiceRequest(receipt_id=RECEIPT_ID),
            idempotency_key="mine",
        )
        assert requests[2].headers["idempotency-key"] == "mine"
    finally:
        await close(http, asynchronous)


@MODES
async def test_unknown_kind_in_success_response_is_kept_not_raised(
    key_file: str, asynchronous: bool
) -> None:
    body = {
        "result": "CREATE_RECEIPT_RESULT_CODE_OK",
        "receipt": {**REF, "kind": "RECEIPT_KIND_FUTURE"},
    }
    client, _, _, http = setup(key_file, asynchronous, 200, body)
    try:
        ref = await call(client, "create", sale())
        assert ref.kind == "RECEIPT_KIND_FUTURE"
        assert ref.id == RECEIPT_ID
    finally:
        await close(http, asynchronous)


@MODES
async def test_create_maps_recipient_not_found(key_file: str, asynchronous: bool) -> None:
    client, _, _, http = setup(
        key_file, asynchronous, 404, {"result": "CREATE_RECEIPT_RESULT_CODE_RECIPIENT_NOT_FOUND"}
    )
    try:
        with pytest.raises(receipts.RecipientNotFoundError) as info:
            await call(client, "create", sale())
        err = info.value
        assert isinstance(err, receipts.ReceiptResultError) and isinstance(err, APIError)
        assert err.status_code == 404 and err.code == "RECIPIENT_NOT_FOUND"
        assert err.result == "CREATE_RECEIPT_RESULT_CODE_RECIPIENT_NOT_FOUND"
    finally:
        await close(http, asynchronous)


CREATE_ERRORS = [
    ("IDEMPOTENCY_CONFLICT", 409, receipts.IdempotencyConflictError),
    ("RECIPIENT_NOT_FOUND", 404, receipts.RecipientNotFoundError),
    ("RECIPIENT_LIMIT", 429, receipts.RecipientLimitError),
    ("MERCHANT_NOT_ENABLED", 403, receipts.MerchantNotEnabledError),
    ("PHONE_SEND_NOT_ALLOWED", 403, receipts.PhoneSendNotAllowedError),
    ("MINIAPP_NOT_IN_PROJECT", 403, receipts.MiniappNotInProjectError),
    ("INVALID_TOTALS", 422, receipts.InvalidTotalsError),
    ("REF_NOT_FOUND", 422, receipts.RefNotFoundError),
    ("REFUND_EXCEEDS_TOTAL", 422, receipts.RefundExceedsTotalError),
    ("SENDER_NOT_READY", 503, receipts.SenderNotReadyError),
]


@MODES
@pytest.mark.parametrize("code,status,cls", CREATE_ERRORS)
async def test_create_maps_every_refusal(
    key_file: str, asynchronous: bool, code: str, status: int, cls: type[Exception]
) -> None:
    client, _, _, http = setup(
        key_file, asynchronous, status, {"result": f"CREATE_RECEIPT_RESULT_CODE_{code}"}
    )
    try:
        with pytest.raises(cls):
            await call(client, "create", sale())
    finally:
        await close(http, asynchronous)


@MODES
async def test_transient_503_is_retried_with_the_same_key(
    key_file: str, asynchronous: bool
) -> None:
    client, _, requests, http = setup(
        key_file,
        asynchronous,
        503,
        {
            "code": "ERROR_CODE_UNAVAILABLE",
            "detail": "receipts dependency unavailable; retry the same request",
        },
        retry=True,
    )
    try:
        with pytest.raises(APIError):
            await call(client, "create", sale())
        assert len(requests) == 3
        assert len({r.headers["idempotency-key"] for r in requests}) == 1
    finally:
        await close(http, asynchronous)


@MODES
@pytest.mark.parametrize(
    ("status", "code", "cls"),
    [
        (429, "RECIPIENT_LIMIT", receipts.RecipientLimitError),
        (503, "SENDER_NOT_READY", receipts.SenderNotReadyError),
    ],
)
async def test_business_refusal_is_never_retried(
    key_file: str, asynchronous: bool, status: int, code: str, cls: type[Exception]
) -> None:
    client, _, requests, http = setup(
        key_file,
        asynchronous,
        status,
        {"result": f"CREATE_RECEIPT_RESULT_CODE_{code}"},
        retry=True,
    )
    try:
        with pytest.raises(cls):
            await call(client, "create", sale())
        assert len(requests) == 1
    finally:
        await close(http, asynchronous)


@MODES
@pytest.mark.parametrize(
    ("currency", "locale"),
    [("", "en-US"), ("usd", "en-US"), ("USD", ""), ("USD", "en_US")],
)
async def test_currency_and_locale_are_required(
    key_file: str, asynchronous: bool, currency: str, locale: str
) -> None:
    client, _, requests, http = setup(key_file, asynchronous, 200, {})
    try:
        with pytest.raises(ValidationError):
            await call(client, "create", replace(sale(), currency=currency, locale=locale))
        assert requests == []
    finally:
        await close(http, asynchronous)


@MODES
async def test_mark_invoice_paid_invoice_closed_is_typed(key_file: str, asynchronous: bool) -> None:
    client, _, requests, http = setup(
        key_file,
        asynchronous,
        409,
        {"result": "MARK_INVOICE_PAID_RESULT_CODE_INVOICE_CLOSED", "receipt": REF},
    )
    try:
        with pytest.raises(receipts.InvoiceClosedError) as info:
            await call(
                client,
                "mark_invoice_paid",
                receipts.MarkInvoicePaidRequest(
                    external_id="inv-1",
                    payment=receipts.PaymentInfo(
                        method=receipts.PaymentMethod.CARD_ONLINE, label="Visa 6411"
                    ),
                ),
            )
        assert info.value.receipt is not None and info.value.receipt.id == RECEIPT_ID
        req = requests[0]
        assert req.url.path == "/sdk/v1/receipts/invoices/mark-paid"
        assert req.headers["idempotency-key"]
        assert json.loads(req.content) == {
            "external_id": "inv-1",
            "payment": {"method": "PAYMENT_METHOD_CARD_ONLINE", "label": "Visa 6411"},
        }
    finally:
        await close(http, asynchronous)


@MODES
async def test_cancel_invoice_maps_not_invoice_and_not_found(
    key_file: str, asynchronous: bool
) -> None:
    client, _, requests, http = setup(
        key_file, asynchronous, 422, {"result": "CANCEL_INVOICE_RESULT_CODE_NOT_INVOICE"}
    )
    try:
        with pytest.raises(receipts.NotInvoiceError):
            await call(
                client,
                "cancel_invoice",
                receipts.CancelInvoiceRequest(receipt_id=RECEIPT_ID, reason="dup"),
            )
        assert requests[0].url.path == "/sdk/v1/receipts/invoices/cancel"
        assert json.loads(requests[0].content) == {"receipt_id": RECEIPT_ID, "reason": "dup"}
    finally:
        await close(http, asynchronous)
    client, _, _, http = setup(
        key_file, asynchronous, 404, {"result": "CANCEL_INVOICE_RESULT_CODE_NOT_FOUND"}
    )
    try:
        with pytest.raises(receipts.ReceiptNotFoundError):
            await call(client, "cancel_invoice", receipts.CancelInvoiceRequest(external_id="x"))
    finally:
        await close(http, asynchronous)


@MODES
async def test_invoice_requests_need_exactly_one_reference(
    key_file: str, asynchronous: bool
) -> None:
    client, _, requests, http = setup(key_file, asynchronous, 200, {})
    try:
        with pytest.raises(ValidationError):
            await call(client, "mark_invoice_paid", receipts.MarkInvoicePaidRequest())
        with pytest.raises(ValidationError):
            await call(
                client,
                "cancel_invoice",
                receipts.CancelInvoiceRequest(receipt_id="a", external_id="b"),
            )
        assert requests == []
    finally:
        await close(http, asynchronous)


@MODES
async def test_get_parses_lines_string_money_and_delivery_error(
    key_file: str, asynchronous: bool
) -> None:
    wire = {
        "receipt": {
            "id": RECEIPT_ID,
            "external_id": "order-1",
            "number": "A-1",
            "kind": "RECEIPT_KIND_INVOICE",
            "state": "awaiting",
            "revision": 3,
            "delivery_status": "failed",
            "delivery_error": "PRICE_NOT_SET",
            "verify_url": "",
            "issued_at": "2026-12-01T10:00:00Z",
            "currency": "USD",
            "total": "9007199254740993",
            "refunded_total": "250",
            "due_at": "2026-12-31T00:00:00Z",
            "lines": [
                {"name": "Tea", "pack": "100 g", "qty": 2.5, "unit_price": "500", "amount": "1250"}
            ],
        }
    }
    client, _, requests, http = setup(key_file, asynchronous, 200, wire)
    try:
        got = await call(client, "get", RECEIPT_ID)
        assert requests[0].url.path == "/sdk/v1/receipts/get"
        assert "idempotency-key" not in requests[0].headers
        assert json.loads(requests[0].content) == {"receipt_id": RECEIPT_ID}
        assert got.total == 9007199254740993 and got.refunded_total == 250
        assert got.delivery_status == "failed" and got.delivery_error == "PRICE_NOT_SET"
        assert got.kind is receipts.ReceiptKind.INVOICE
        assert got.due_at == "2026-12-31T00:00:00Z" and got.paid_at is None
        assert got.lines == [
            receipts.ReceiptLine(name="Tea", pack="100 g", qty=2.5, unit_price=500, amount=1250)
        ]
    finally:
        await close(http, asynchronous)


@MODES
async def test_get_by_external_id_uses_its_path(key_file: str, asynchronous: bool) -> None:
    client, _, requests, http = setup(
        key_file,
        asynchronous,
        200,
        {"receipt": {"id": RECEIPT_ID, "external_id": "order-1", "kind": "RECEIPT_KIND_SALE"}},
    )
    try:
        got = await call(client, "get_by_external_id", "order-1")
        assert got.external_id == "order-1"
        assert requests[0].url.path == "/sdk/v1/receipts/by-external-id"
        assert json.loads(requests[0].content) == {"external_id": "order-1"}
    finally:
        await close(http, asynchronous)
