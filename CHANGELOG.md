# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.5.0] — 2026-12-18

- Added online receipts: `client.receipts` (sync and async) with `create`, `get`,
  `get_by_external_id`, `mark_invoice_paid` and `cancel_invoice`, using a separate lazily
  minted `receipts` token.
- `create` needs an `idempotency_key` or an `external_id`; with only `external_id` the key is
  `ext-` + first 40 hex of SHA-256(external id) (`receipts.external_id_key`), so a retry never
  creates a duplicate receipt. Neither given is a local `ValidationError`. Mark-paid and cancel
  default to `paid-<id>` / `cancel-<id>`.
- An unknown `kind` in a successful response is kept as the raw string instead of raising.
- Domain refusals are typed `ReceiptResultError` subclasses (for example
  `RecipientNotFoundError`, `InvoiceClosedError`) with the wire `result` and the receipt.
- `APIError.body` keeps the raw response body of non-2xx answers.
- Receipts are in beta: they work once Link enables them for your project.
- `create` requires `currency` (ISO 4217, upper case) and `locale` (BCP 47, for example `en-US`)
  and raises `ValidationError` without them, before any request.
- A business refusal (a response with a `result` code) is final and is no longer retried, even
  with HTTP 429 or 503; gateway errors without a result code are still retried with the same key.
- Examples `receipts-create-sale`, `receipts-refund` and `receipts-invoice`.
- New examples in a shared layout: `token`, `otp-send` and `login-verify-id-token`. The README
  no longer describes Mini Apps merchant payments; that API is unchanged.

## [0.4.0] — 2026-10-29

- Added Mini Apps merchant payments: create, read, lookup by merchant reference,
  cancel and record fulfillment, with typed requests, responses and contract enums.
- Added a separate lazily minted `payments` token cache, preserving OTP scope behavior.
- Added lossless ProtoJSON int64 handling, durable operation-ID retries and support
  for gateway ProtoJSON errors alongside the existing OTP error format.
- Added Test merchant examples and contract fixtures covering business refusals,
  token scope isolation, refresh and unchanged retry bodies.

## [0.3.0] — 2026-10-24

### Added

- Standalone `LoginClient` / `AsyncLoginClient` with `verify_id_token` and UserInfo
  without a private key. EdDSA/JWKS verification, issuer/client/azp/time checks,
  required backend nonce and bounded shared key cache/rotation, using PyJWT.
- Own-backend integration documentation for subject-bound profile/phone and app sessions.

- Login and Mini Apps `get_user_info(access_token, expected_sub=...)` for sync
  and async clients, returning typed profile/phone fields with optional session binding.
- Independent user-bearer transport: no app-token exchange, retries, redirects,
  or user-data caching; bounded JSON and sanitized errors.

## [0.2.0] — 2026-07-29

Initial release of the Python SDK, at feature parity with the Go and Node SDKs.

### Added

- `ConsoleClient` (sync) and `AsyncConsoleClient` (async) with an identical API.
- OAuth2 `client_credentials` authentication via `private_key_jwt` (Ed25519),
  with transparent minting, caching and re-mint on `401`.
- `client.otp.send(...)` — phone normalization, locale/template/variables,
  automatic idempotency keys, and transparent retries with backoff + jitter.
- Typed error taxonomy: `LinkError`, `ConfigError`, `ValidationError`,
  `ConnectionError`, `APIError`, `AuthenticationError`, `IdempotencyError`,
  `RateLimitError`.
- Full type hints shipped with a `py.typed` marker (PEP 561).
