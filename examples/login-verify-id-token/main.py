"""Verify a Login with Link ID token on your backend.

    LINK_CLIENT_ID=<login client id> LINK_ID_TOKEN=<id_token> LINK_NONCE=<nonce> \
        python examples/login-verify-id-token/main.py

No private key is needed: the token is checked against Link's published keys.
"""

from __future__ import annotations

import os

from link_console_sdk import LoginClient


def main() -> None:
    id_token = os.environ["LINK_ID_TOKEN"]
    # The nonce your backend issued for this sign-in and saved; consume it once.
    nonce = os.environ["LINK_NONCE"]

    # docs:start main
    # Create one LoginClient at startup and reuse it: it caches Link's signing keys.
    login = LoginClient(
        issuer="https://api-sdk.linkmessenger.me",
        client_ids=[os.environ["LINK_CLIENT_ID"]],  # your iOS, Android and web client IDs
    )

    claims = login.verify_id_token(id_token, nonce=nonce)  # raises: reject the sign-in
    # sub is stable per project: use it as the user's Link ID in your database.
    print(f"sub={claims.sub} client_id={claims.client_id}")
    # docs:end main


if __name__ == "__main__":
    main()
