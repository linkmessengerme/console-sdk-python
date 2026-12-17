"""Refund part of an issued receipt.

    LINK_KEY_FILE=./<client_id>.json LINK_RECEIPT_ID=<receipt id> \
        python examples/receipts-refund/main.py

The refund goes to the recipient of the original receipt.
"""

from __future__ import annotations

import os
from typing import Any

from link_console_sdk import ConsoleClient, receipts


def main() -> None:
    key_file = os.environ["LINK_KEY_FILE"]
    sale_id = os.environ["LINK_RECEIPT_ID"]
    options: dict[str, Any] = {}
    if base_url := os.environ.get("LINK_API_BASE_URL"):
        options["base_url"] = base_url

    # docs:start main
    with ConsoleClient.from_key_file(key_file, **options) as client:
        # No phone or mini app user here: a refund always goes to the original recipient.
        try:
            ref = client.receipts.create(
                receipts.CreateReceiptRequest(
                    external_id="order-42-refund-1",
                    kind=receipts.ReceiptKind.REFUND,
                    ref_receipt_id=sale_id,
                    currency="USD",
                    locale="en-US",
                    lines=[
                        receipts.ReceiptLineInput(
                            name="Green tea", pack="100 g", qty=1, unit_price=450, amount=450
                        )
                    ],
                    purpose="Item out of stock",
                )
            )
        except receipts.RefundExceedsTotalError:
            raise SystemExit("the refunds would exceed the original total") from None
        except receipts.RefNotFoundError:
            raise SystemExit("no such receipt to refund") from None
        # An APIError with HTTP 409 and no result code means the receipt has reached its
        # refund limit and cannot be changed any more.
        print(f"refund {ref.id} number={ref.number}")
    # docs:end main


if __name__ == "__main__":
    main()
