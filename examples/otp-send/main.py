"""Send a one-time code through Link.

    LINK_KEY_FILE=./<client_id>.json python examples/otp-send/main.py

Your backend generates the code, stores it and checks what the user enters;
Link only delivers it.
"""

from __future__ import annotations

import os
from typing import Any

from link_console_sdk import ConsoleClient, Locale


def main() -> None:
    key_file = os.environ["LINK_KEY_FILE"]
    options: dict[str, Any] = {}
    if base_url := os.environ.get("LINK_API_BASE_URL"):
        options["base_url"] = base_url

    # docs:start main
    # The key file from Link Console carries the client ID, the private key and the API URL.
    with ConsoleClient.from_key_file(key_file, **options) as client:
        res = client.otp.send(
            phone="+15555550100",
            code="123456",
            locale=Locale.ENGLISH,
            # Reuse the same key when you retry the same message, so it is sent once.
            idempotency_key="signup-42-attempt-1",
        )
    print(f"request_id={res.request_id} status={res.status}")
    # docs:end main


if __name__ == "__main__":
    main()
