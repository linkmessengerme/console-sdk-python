"""Send a one-time code with the async client.

    LINK_KEY_FILE=./<client_id>.json python examples/otp-send/main_async.py
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from link_console_sdk import AsyncConsoleClient, Locale


async def main() -> None:
    key_file = os.environ["LINK_KEY_FILE"]
    options: dict[str, Any] = {}
    if base_url := os.environ.get("LINK_API_BASE_URL"):
        options["base_url"] = base_url

    # docs:start async
    async with AsyncConsoleClient.from_key_file(key_file, **options) as client:
        res = await client.otp.send(
            phone="+15555550100",
            code="123456",
            locale=Locale.ENGLISH,
            idempotency_key="signup-42-attempt-1",
        )
    print(f"request_id={res.request_id} status={res.status}")
    # docs:end async


if __name__ == "__main__":
    asyncio.run(main())
