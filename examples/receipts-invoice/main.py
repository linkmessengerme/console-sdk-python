"""Issue an invoice, then mark it paid.

    LINK_KEY_FILE=./<client_id>.json python examples/receipts-invoice/main.py

An invoice is a receipt the user pays later. Close it with mark_invoice_paid
once the money arrives, or with cancel_invoice.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from link_console_sdk import ConsoleClient, receipts


def main() -> None:
    key_file = os.environ["LINK_KEY_FILE"]
    options: dict[str, Any] = {}
    if base_url := os.environ.get("LINK_API_BASE_URL"):
        options["base_url"] = base_url

    # docs:start main
    with ConsoleClient.from_key_file(key_file, **options) as client:
        invoice = client.receipts.create(
            receipts.CreateReceiptRequest(
                external_id="invoice-1001",
                kind=receipts.ReceiptKind.INVOICE,
                phone="+15555550100",
                currency="USD",
                locale="en-US",
                lines=[
                    receipts.ReceiptLineInput(
                        name="Monthly plan", qty=1, unit_price=1500, amount=1500
                    )
                ],
                due_at=datetime.now(timezone.utc) + timedelta(days=3),
            )
        )
        print(f"invoice {invoice.id} state={invoice.state}")

        # Later, when the payment arrives. Marking it paid again is safe.
        try:
            paid = client.receipts.mark_invoice_paid(
                receipts.MarkInvoicePaidRequest(
                    external_id="invoice-1001",
                    payment=receipts.PaymentInfo(
                        receipts.PaymentMethod.CARD_ONLINE, label="Visa 4242"
                    ),
                )
            )
        except receipts.InvoiceClosedError:
            raise SystemExit("the invoice was cancelled") from None
        print(f"invoice {paid.id} state={paid.state}")

        # Or, to withdraw it instead:
        #   client.receipts.cancel_invoice(
        #       receipts.CancelInvoiceRequest(external_id="invoice-1001", reason="Order changed"))
    # docs:end main


if __name__ == "__main__":
    main()
