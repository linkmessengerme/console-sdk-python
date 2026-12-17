"""Send a sale receipt to a Link user and read it back.

    LINK_KEY_FILE=./<client_id>.json python examples/receipts-create-sale/main.py

Receipts are in beta: they work once Link enables them for your project.
Use a Test key file while you integrate.
"""

from __future__ import annotations

import os
from typing import Any

from link_console_sdk import ConsoleClient, receipts


def main() -> None:
    key_file = os.environ["LINK_KEY_FILE"]
    options: dict[str, Any] = {}
    if base_url := os.environ.get("LINK_API_BASE_URL"):
        options["base_url"] = base_url

    # docs:start main
    with ConsoleClient.from_key_file(key_file, **options) as client:
        # Amounts are integers in minor units (cents for USD). The idempotency key is derived
        # from external_id, so repeating this call after a timeout never issues a second receipt.
        try:
            ref = client.receipts.create(
                receipts.CreateReceiptRequest(
                    external_id="order-42",
                    kind=receipts.ReceiptKind.SALE,
                    phone="+15555550100",  # or miniapp_subject for a user of your mini app
                    currency="USD",
                    locale="en-US",
                    lines=[
                        receipts.ReceiptLineInput(
                            name="Green tea", pack="100 g", qty=2, unit_price=450, amount=900
                        )
                    ],
                    delivery_fee=300,
                    payment=receipts.PaymentInfo(
                        receipts.PaymentMethod.CARD_ONLINE, label="Visa 4242"
                    ),
                )
            )
        except receipts.RecipientNotFoundError:
            raise SystemExit("this phone number has no Link account") from None
        except (receipts.RecipientLimitError, receipts.SenderNotReadyError):
            raise SystemExit("not sent; try again later with the same external_id") from None
        print(f"receipt {ref.id} number={ref.number} delivery={ref.delivery_status}")

        # Delivery is asynchronous; read the receipt later (or subscribe to receipt webhooks).
        current = client.receipts.get_by_external_id("order-42")
        print(f"total={current.total} {current.currency} delivery={current.delivery_status}")
    # docs:end main


if __name__ == "__main__":
    main()
