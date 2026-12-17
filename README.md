# link-console-sdk

Official **Python** SDK for the **Link Developer Platform** (Console API).
Send OTP codes and read authorized Login/Mini Apps user data with **sync** and
**async** clients.

- Sync (`ConsoleClient`) **and** async (`AsyncConsoleClient`), both on `httpx`.
- OTP OAuth2 `client_credentials` via `private_key_jwt` (Ed25519) — app tokens are
  minted, cached and re-minted transparently.
- Automatic idempotency keys and retries for OTP; per-call user tokens for UserInfo.
- Fully typed (`py.typed`), typed errors you can branch on.

> Requires **Python ≥ 3.10**. Runtime deps: `httpx`, `cryptography`, `PyJWT`.

## Install

```bash
pip install link-console-sdk
```

## Quickstart

Download an OAuth-client key file from the Developer Console and load it — the
SDK reads both your credentials **and the API endpoint** (`api_base_url`) from
the key:

```python
from link_console_sdk import ConsoleClient

with ConsoleClient.from_key_file("link-oauth-client.json") as client:
    res = client.otp.send(phone="+12025550123", code="123456")
    print(res.request_id, res.status)
```

### Async

```python
import asyncio
from link_console_sdk import AsyncConsoleClient


async def main() -> None:
    async with AsyncConsoleClient.from_key_file("link-oauth-client.json") as client:
        res = await client.otp.send(phone="+12025550123", code="123456")
        print(res.request_id, res.status)


asyncio.run(main())
```

## OTP authentication

OTP authenticates with OAuth2 `client_credentials` using a `private_key_jwt`
client assertion (Ed25519). On the first OTP call (and whenever the cached token is
near expiry, or after a `401`), it signs a short-lived assertion with your
private key, exchanges it at `token_url` for an app access token, and caches that
token until it expires. This is the Firebase Admin SDK model: the private key
stays on your backend, so a fresh token can be minted any time and no
`refresh_token` is needed.

### Credentials file

When you create (or rotate) an OAuth client in Console you download a JSON
key-file:

```json
{
  "type": "link_oauth_client",
  "client_id": "lk_client_xxxxxxxx",
  "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----",
  "token_url": "https://api.example.com/oauth/v1/token",
  "api_base_url": "https://api.example.com",
  "issuer": "https://api.example.com",
  "environment": "live",
  "project_id": "my-project-a1b2c3"
}
```

- `private_key` is a PKCS#8 Ed25519 key in PEM form. It is issued once at key
  creation; Console keeps only the public key. Treat it like a password — the
  SDK never logs or prints it.
- `token_url` and `issuer` are optional — when omitted they are derived from
  `api_base_url` (`.../oauth/v1/token` and `api_base_url` respectively).

### Without a key file

Provide the client id + PEM key + base URL directly (there is **no built-in
default endpoint**, so requests always go where your key points):

```python
import os
from link_console_sdk import ConsoleClient

client = ConsoleClient(
    client_id=os.environ["LINK_CLIENT_ID"],
    private_key=os.environ["LINK_PRIVATE_KEY"],  # PEM Ed25519 ("private_key")
    base_url=os.environ["LINK_API_BASE_URL"],    # your key's api_base_url
)
```

`ConsoleClient.from_credentials_json(...)` accepts the same key-file contents as
a JSON string, `bytes`, or an already-parsed `dict`.

## Sending OTP

```python
res = client.otp.send(
    phone="+12025550123",
    code="482913",
    locale="ru",                 # optional; auto-detected from the phone otherwise
    template_id="tpl_abc123",    # optional; project default used otherwise
    variables={"name": "Alex"},  # optional template vars ({{code}} is automatic)
    idempotency_key="order-42",  # optional; auto-generated (UUID v4) otherwise
)
```

`Locale` constants are exported for convenience:

```python
from link_console_sdk import Locale

client.otp.send(phone="+12025550123", code="123456", locale=Locale.RUSSIAN)
```

`Locale.RUSSIAN`, `Locale.ENGLISH`, `Locale.KAZAKH`, `Locale.UZBEK` — or any
ISO 639-1 string the platform supports. Omit `locale` to auto-detect from the
phone.

The response reports `template_used` (a template id or `"fallback"`) and
`locale_used` (the locale actually used after resolution).

## Login and Mini Apps UserInfo

For Login with your own backend, use standalone `LoginClient` or
`AsyncLoginClient` below; they require no OTP key file.

Use the same client with a **user access token** supplied per call:

```python
with ConsoleClient.from_key_file("link-oauth-client.json") as client:
    # Login: access token from the user's completed Login authorization flow.
    user = client.login.get_user_info(login_access_token, expected_sub=verified_session_sub)
    if user.phone_number is not None:
        pass  # Use the number for the authorized operation; do not log it.

    # Mini Apps: accessToken from LinkMiniApp.init() (the ma_ token).
    mini_user = client.mini_apps.get_user_info(
        mini_app_access_token, expected_sub=verified_mini_app_session_sub,
    )

# Both methods also exist on AsyncConsoleClient:
async with AsyncConsoleClient.from_key_file("link-oauth-client.json") as client:
    user = await client.login.get_user_info(login_access_token)
    mini_user = await client.mini_apps.get_user_info(mini_app_access_token)
```

Only the access token is required. Do not pass a user ID, a scope list, an ID
token, or an app `client_credentials` token. Request `phone` during Login
authorization or enable it in Mini Apps Permissions; the project must have the
scope approved and the user must consent. The API returns currently authorized
fields. `phone_number` is `None` when unavailable. `phone_number_verified` is a
separate optional bool, currently omitted by Link; absence does not mean `False`
or proof of ownership. Login also returns `name`, `preferred_username`, `picture`;
Mini Apps returns optional `profile` (`name`, `username`, `avatar_url`).

If the frontend obtained the token, send it through your own authenticated HTTPS
API. `expected_sub` optionally compares against `sub` from your already verified
Login/Mini App session. These methods do not verify an ID token or establish a
backend session themselves.

UserInfo calls `GET /oauth/v1/userinfo` or `GET /miniapps/v1/userinfo` at the
configured `base_url`. Use a trusted HTTPS API origin with no path prefix, query,
credentials or fragment (HTTP on loopback is allowed for development). Requests
use only the supplied user bearer, omit cookies/default client auth/query
parameters, and never follow redirects, exchange app tokens, retry, or cache user
data. Responses are limited to 64 KiB. `InvalidResponseError` covers malformed
data or subject mismatch; errors omit raw response data and transport causes.

Handle `AuthenticationError` by obtaining a fresh token through the original
authorization/session flow. Mini App tokens last 60 seconds; the host reissues
an expired one as a new launch, and the frontend can obtain the current token from `init()` and pass it to
the backend. The server SDK does not refresh either kind of user token.

## Verify a Login ID token on your backend

```python
from link_console_sdk import LoginClient

# Reuse a client for your process/server lifetime; public Console configuration only.
with LoginClient(
    issuer="https://api-sdk.linkmessenger.me",
    api_base_url="https://api-sdk-fr.linkmessenger.me",  # optional regional origin
    client_ids=["YOUR_IOS_LOGIN_CLIENT_ID", "YOUR_ANDROID_LOGIN_CLIENT_ID"],
) as login:
    # saved_challenge was created on YOUR backend before sign-in, then consumed once.
    identity = login.verify_id_token(id_token, nonce=saved_challenge.nonce)
    profile = login.get_user_info(login_access_token, expected_sub=identity.sub)
    # Map (identity.issuer, identity.sub) to your account. Check profile.phone_number
    # if your application requires a phone, then issue your own session tokens.
```

The async API uses `async with AsyncLoginClient(...)`,
`await login.verify_id_token(id_token, nonce=...)` and
`await login.get_user_info(access_token, expected_sub=...)` with the same options.
Reuse the async client within one event loop. An optional `http_client` accepts
an `httpx.Client` / `httpx.AsyncClient`; an injected client remains caller-owned.

Verification checks EdDSA signature, `kid`, exact configured issuer, one allowed
audience, matching `azp`, subject, `iat`/`exp`/optional `nbf` (30-second clock
tolerance), and required expected nonce. It returns frozen `IDTokenClaims`:
`issuer`, `sub`, `client_id`, `nonce`, `issued_at`, `expires_at` (Unix seconds).
Access tokens and refreshed ID tokens without nonce are rejected. This verifier
is for Link Login, not Mini App tokens.

`IDTokenError` means rejected identity; `LoginKeySourceError` means discovery/keys
are unavailable; `ConfigError` means invalid configuration. Discovery and JWKS
use only the configured API origin, with no credentials, cookies or redirects.
Keys are cached for five minutes, concurrent loads are coalesced, unknown-key
refreshes are limited to once per 30 seconds, failures can retry after one
second. HTTP operations have five-second timeouts; async key loading has a
five-second overall deadline. No app private key is required.

Create nonce on the backend using `secrets.token_urlsafe(32)`, save it in a
short-lived one-use challenge, and pass it to native sign-in. Allowed format:
32–256 base64url characters. Never use the incoming JWT's nonce as the expected
value. The SDK compares nonce; your backend atomically consumes the challenge.
Signature verification does not query revocation or issue your app session.
Read fresh authorized profile/phone through UserInfo with the verified subject.

The complete [own-backend example](https://github.com/linkmessengerme/console-sdk-node/tree/main/examples/own-backend)
shows the same flow in Node, including Swift/Kotlin integration, one-use challenge,
own access/refresh tokens, rotation, refresh reuse revocation and logout.

## Online receipts

**Beta.** Receipts work once Link enables them for your project; until then every call is
refused with `receipts.MerchantNotEnabledError`. Test credentials issue test receipts, which have no public check page.
Sending by phone needs a separate permission (`receipts.PhoneSendNotAllowedError`); a receipt sent by phone waits in
`awaiting_consent` until the buyer allows receipts from you. Delivery is asynchronous:
the delivery status goes through `pending`, `awaiting_consent`, `queued`, `sent`, `delivered`,
`read` or `failed`.

Use `client.receipts` (sync) or `await client.receipts...` on `AsyncConsoleClient`; it lazily
requests **only `scope=receipts`** with its own token cache.

```python
from link_console_sdk import receipts

try:
    ref = client.receipts.create(
        receipts.CreateReceiptRequest(
            external_id="order-42",
            kind=receipts.ReceiptKind.SALE,
            phone="+15555550100",  # or miniapp_subject=receipts.MiniappSubject(app_id, sub)
            currency="USD",
            locale="en-US",
            lines=[receipts.ReceiptLineInput(name="Green tea", qty=2, unit_price=450, amount=900)],
        )
    )
except receipts.RecipientNotFoundError:
    ...  # the recipient is not a Link user
```

`get(receipt_id)` and `get_by_external_id(external_id)` return a `receipts.Receipt` including
`delivery_status` and `delivery_error` (for example `PRICE_NOT_SET`). `mark_invoice_paid` and
`cancel_invoice` take exactly one of `receipt_id` or `external_id`. Amounts are Python `int`
minor units (decimal strings on the wire). `currency` (ISO 4217, upper case) and `locale` (a
BCP 47 tag such as `en-US`) are required; without them `create` raises `ValidationError` before
any request. Responses never contain the recipient phone.

`create`, `mark_invoice_paid` and `cancel_invoice` always send an `Idempotency-Key` (1-128
letters, digits, `_`, `-`, `:`). A random key would silently issue a duplicate receipt on a retry,
so `create` requires either `idempotency_key` or `external_id`; with only `external_id` the key is
derived: `ext-` + the first 40 hex characters of SHA-256(`external_id`)
(`receipts.external_id_key()`). With neither it raises `ValidationError` before any request.
`mark_invoice_paid` and `cancel_invoice` default to `paid-<receipt_id>` / `cancel-<receipt_id>`.
A `kind` this SDK version does not know is returned as the raw string, never an error. The server stores the
key for `create` for 24 hours (same key and body returns the stored result; a different body, or
the same `external_id` under another key, is `IdempotencyConflictError`); mark-paid and cancel
are idempotent by state, so repeating them is safe. Persist the key with your order and reuse it
after a timeout.

Refusals extend `ReceiptResultError` (an `APIError` with `result`, `code`, `status_code` and the
`receipt` when attached): `IdempotencyConflictError`, `RecipientNotFoundError`,
`RecipientLimitError`, `MerchantNotEnabledError`, `PhoneSendNotAllowedError`,
`MiniappNotInProjectError`, `InvalidTotalsError`, `RefNotFoundError`, `RefundExceedsTotalError`,
`SenderNotReadyError` (create) and `ReceiptNotFoundError`, `NotInvoiceError`,
`InvoiceClosedError` (mark-paid, cancel). A refusal is final and is never retried, even with
HTTP 429 or 503 (`RecipientLimitError`, `SenderNotReadyError`): try again later with the same
key. Gateway errors without a result code (408, 429, 5xx) are retried with the same key. An
`APIError` with HTTP 409 and no result code means the receipt cannot be changed any more (its
refund limit is reached). Auth and transport errors use the usual SDK error classes. See
[examples/receipts-create-sale](examples/receipts-create-sale/main.py),
[examples/receipts-refund](examples/receipts-refund/main.py) and
[examples/receipts-invoice](examples/receipts-invoice/main.py).

## Idempotency & retries

Every OTP request carries an idempotency key (auto-generated unless you pass one).
Because the request is idempotent, the SDK safely **retries** transient failures
— network errors, timeouts, `408/429/5xx`, and the "request in progress"
conflict — with exponential backoff + jitter. Pass your own `idempotency_key` to
deduplicate across process restarts.

```python
from link_console_sdk import ConsoleClient, RetryConfig

ConsoleClient(..., retry=RetryConfig(max_retries=4))  # tune
ConsoleClient(..., retry=False)                        # disable
```

## Error handling

Every error extends `LinkError`. Branch with `isinstance`:

```python
from link_console_sdk import (
    AuthenticationError,
    APIError,
    RateLimitError,
    ValidationError,
)

try:
    client.otp.send(phone=phone, code=code)
except RateLimitError as err:
    print("retry after", err.retry_after)
except AuthenticationError:
    print("bad credentials / token")
except APIError as err:
    print(err.code, err.status_code, err.request_id)
except ValidationError as err:
    print("bad input:", err)
```

| Error | When |
|---|---|
| `ValidationError` | Bad phone, code or idempotency key (raised before any request) |
| `ConfigError` | Invalid credentials or client options |
| `AuthenticationError` | `INVALID_TOKEN` / `INSUFFICIENT_SCOPE`, or a rejected client assertion |
| `InvalidResponseError` | Invalid UserInfo data or subject mismatch |
| `IdempotencyError` | `IDEMPOTENCY_KEY_CONFLICT` (same key, different payload) |
| `RateLimitError` | `TOO_MANY_REQUESTS` (`retry_after` may be absent) |
| `APIError` | Any other non-2xx (`status_code`, `code`, `details`, `request_id`) |
| `ConnectionError` | Network failure, timeout, or abort |

> `ConnectionError` is the SDK's own type (it shadows the built-in inside this
> package's namespace). Import it from `link_console_sdk`.

## Configuration

| Option | Default | Description |
|---|---|---|
| `client_id`, `private_key`, `base_url` | — | Credentials + endpoint (required for the direct constructor; read from the key by `from_key_file` / `from_credentials_json`) |
| `token_url`, `issuer` | derived from `base_url` | Override the token endpoint / assertion audience |
| `timeout` | `10.0` | Per-request timeout, in seconds |
| `retry` | `RetryConfig(max_retries=2, initial_backoff=0.1, max_backoff=2.0)` | OTP retry policy, or `False` |
| `user_agent_suffix` | — | Appended to the `User-Agent` |
| `http_client` | managed | Inject your own `httpx.Client` / `httpx.AsyncClient` (proxy, instrumentation, tests) |

## Development

```bash
pip install -e ".[dev]"
pytest          # tests
mypy            # type-check
ruff check .    # lint
```

## License

MIT
