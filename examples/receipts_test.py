"""Test credentials only: sends a receipt, reads it back and handles a typed refusal.

Set LINK_TEST_KEY_FILE, LINK_ORDER_ID and LINK_RECIPIENT_PHONE, then run this file.
"""

import json
import os

from link_console_sdk import ConsoleClient, receipts


def required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"set {name} before running")
    return value


with open(required("LINK_TEST_KEY_FILE"), encoding="utf-8") as f:
    key = json.load(f)
if key.get("environment") != "test":
    raise SystemExit("this example requires Test credentials")

order_id = required("LINK_ORDER_ID")
with ConsoleClient.from_credentials_json(key) as client:
    try:
        # Without idempotency_key the key is derived from external_id, so repeating the same
        # call after a timeout never creates a second receipt.
        ref = client.receipts.create(
            receipts.CreateReceiptRequest(
                external_id=order_id,
                kind=receipts.ReceiptKind.SALE,
                # Or miniapp_subject=receipts.MiniappSubject(app_id=..., sub=...).
                phone=required("LINK_RECIPIENT_PHONE"),
                lines=[receipts.ReceiptLineInput(name="Tea", qty=2, unit_price=500, amount=1000)],
            ),
            idempotency_key=f"receipt-{order_id}",
        )
    except receipts.RecipientNotFoundError:
        raise SystemExit("the recipient is not a Link user") from None
    except receipts.SenderNotReadyError:
        raise SystemExit("retry later with the same idempotency_key") from None
    print(f"receipt {ref.id} state={ref.state} delivery={ref.delivery_status}")
    current = client.receipts.get_by_external_id(order_id)
    print(f"total={current.total} {current.currency} delivery_error={current.delivery_error!r}")
