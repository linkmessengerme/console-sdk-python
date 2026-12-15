"""Print an access token for curl examples.

Reads the key file downloaded from Link Console, signs a private_key_jwt client
assertion (EdDSA) and exchanges it at the token endpoint. It uses only httpx and
cryptography (both SDK dependencies), so the flow is easy to follow and port.

    LINK_KEY_FILE=./<client_id>.json LINK_SCOPE=otp python examples/token/main.py
    TOKEN=$(python examples/token/main.py)
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import time
from pathlib import Path

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def main() -> None:
    key = json.loads(Path(os.environ["LINK_KEY_FILE"]).read_text(encoding="utf-8"))
    scope = os.environ.get("LINK_SCOPE") or "otp"

    # docs:start main
    base = (os.environ.get("LINK_API_BASE_URL") or key["api_base_url"]).rstrip("/")
    token_url = key.get("token_url") or f"{base}/oauth/v1/token"
    issuer = key.get("issuer") or base

    private_key = load_pem_private_key(key["private_key"].encode(), password=None)
    if not isinstance(private_key, Ed25519PrivateKey):
        raise SystemExit("private_key is not Ed25519")

    # The client assertion: a JWT signed with the client's private key, valid for 5 minutes.
    now = int(time.time())
    header = {"alg": "EdDSA", "typ": "JWT"}
    claims = {
        "iss": key["client_id"],
        "sub": key["client_id"],
        "aud": issuer,
        "iat": now,
        "exp": now + 300,
        "jti": secrets.token_hex(16),
    }
    signing_input = f"{b64url(json.dumps(header).encode())}.{b64url(json.dumps(claims).encode())}"
    assertion = f"{signing_input}.{b64url(private_key.sign(signing_input.encode()))}"

    resp = httpx.post(
        token_url,
        data={
            "grant_type": "client_credentials",
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": assertion,
            "scope": scope,
        },
    )
    token = resp.json()
    if resp.status_code != 200 or not token.get("access_token"):
        raise SystemExit(f"token request failed: {resp.status_code} {token.get('error', '')}")
    print(token["access_token"])
    # docs:end main


if __name__ == "__main__":
    main()
