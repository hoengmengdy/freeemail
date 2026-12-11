# MailBox Hub API

Base path: `/api`. All request and response bodies are JSON unless noted.

## Authentication model

- The session is a JWT stored in the `access_token_cookie` cookie, which is **httpOnly** and `SameSite`.
- **CSRF:** every `POST`/`PATCH`/`DELETE` to an authenticated endpoint must send the
  `X-CSRF-TOKEN` header with the value of the readable `csrf_access_token` cookie
  (double-submit pattern).
- Logout revokes the token on the server (blocklist).
- Errors use one shape: `{"error": {"code": "...", "message": "...", "details": [...]}}`.
- List endpoints are paginated: `?page=1&per_page=25` (max 100). Responses look like
  `{"items": [...], "pagination": {"page", "per_page", "total", "pages"}}`.

## Auth

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/auth/setup-status` | – | `{setup_required, setup_enabled}` |
| POST | `/auth/setup` | – | `{email, password, setup_token}`. Creates the single owner. Works only once and requires `SETUP_TOKEN`. Limit: 5/hour. |
| POST | `/auth/login` | – | `{email, password}`. Sets the cookies. Limit: `RATELIMIT_LOGIN`. |
| POST | `/auth/logout` | ✓ | Revokes the token and clears the cookies. |
| GET | `/auth/me` | ✓ | `{user}` |
| POST | `/auth/change-password` | ✓ | `{current_password, new_password}` |

Password policy: at least 12 characters, using at least three of: lowercase, uppercase, digits, symbols. Passwords are hashed with Argon2id.

## Domains

| Method | Path | Description |
|---|---|---|
| GET | `/domains` | `{items, allow_unverified, expected_mx: {mailgun: [...], cloudflare: [...]}}` |
| POST | `/domains` | `{domain_name, provider?: "mailgun"\|"cloudflare"}`. Public mailbox providers are rejected. The response includes `verification_txt_record`. |
| GET | `/domains/:id` | One domain. |
| POST | `/domains/:id/verify` | Checks DNS. The domain becomes `verified` only when the TXT record exists **and** every MX points to the provider. |
| DELETE | `/domains/:id?force=true` | Without `force`, a domain that still has mailboxes returns `409`. |

## Mailboxes

| Method | Path | Description |
|---|---|---|
| GET | `/mailboxes` | Filters: `q`, `status` (`active`/`disabled`/`expired`), `domain_id`, `sort` (`newest`/`oldest`/`address`/`activity`/`received`). Each item includes `message_count` (live) and `received_count` (lifetime). |
| POST | `/mailboxes` | `{domain_id, username?, style?: "readable"\|"random", ttl_hours?, label?}` |
| POST | `/mailboxes/bulk` | `{domain_id, count (1–1000), style?, ttl_hours?, label?}`. Addresses are checked for uniqueness. Capped at `MAX_MAILBOXES` in total. |
| POST | `/mailboxes/bulk-delete` | `{ids: [...]}` |
| GET | `/mailboxes/export` | CSV download. Accepts the same filters as the list. |
| GET | `/mailboxes/:id` | One mailbox. |
| PATCH | `/mailboxes/:id` | `{status?: "active"\|"disabled", label?}` |
| DELETE | `/mailboxes/:id` | Deletes the mailbox and its messages. |
| DELETE | `/mailboxes/:id/messages` | Clears the mailbox's messages. |

Error codes: `domain_unverified` (409), `duplicate_address` (409), `mailbox_limit` (409), `invalid_username` / `reserved_username` (422).

## Messages

Expired messages are never returned, even if the purge job has not run yet.

| Method | Path | Description |
|---|---|---|
| GET | `/messages` | Filters: `q`, `mailbox_id`, `status` (`unread`/`read`), `has_otp=true`, `sort=oldest`. |
| GET | `/messages/:id` | Full message: `body_text`, `sanitized_body_html`, `attachments` (metadata only), `otp_codes`, `blocked_remote_images`. |
| PATCH | `/messages/:id/read` | `{is_read: bool}` |
| POST | `/messages/mark-all-read` | Marks every message as read. |
| DELETE | `/messages/:id` | Deletes one message. |

## OTP

| Method | Path | Description |
|---|---|---|
| GET | `/otp` | Detected codes for live messages, newest first. Filter: `q`. |
| GET | `/otp/:id` | Code with sender, subject, recipient and `message_id`. |

## Webhooks (no JWT; HMAC-signed)

`POST /webhooks/inbound` uses `INBOUND_PROVIDER`. You can also name the provider in the path: `POST /webhooks/inbound/mailgun` or `POST /webhooks/inbound/cloudflare`.

| Status | Meaning |
|---|---|
| 200 | Stored, or an already-processed duplicate or replay. |
| 400 | Malformed message. |
| 401 | Missing or invalid signature, or the timestamp is outside the ±`WEBHOOK_TIMESTAMP_TOLERANCE` window. |
| 406 | No active mailbox matches the recipient. Mailgun does not retry a 406. |
| 413 | Payload too large. |
| 500 | Temporary failure. The provider retries, and storage is idempotent. |

**Mailgun signature:** `hex(HMAC_SHA256(signing_key, timestamp + token)) == signature`. These are form fields.

**Cloudflare worker signature:** `hex(HMAC_SHA256(secret, timestamp + "." + sha256hex(body)))`. These are sent as headers:
`X-MailboxHub-Timestamp`, `X-MailboxHub-Signature`, `X-MailboxHub-Recipient`, `X-MailboxHub-Sender`.
The body is the raw MIME message.

**Idempotency:** a message is unique per `(mailbox, Message-ID)`, and signature tokens cannot be replayed.

## System

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | – | Liveness: `{status}`. Exposes no configuration. |
| GET | `/system/health` | ✓ | Status of the database, Redis, workers and backups. Reports whether provider secrets are set (true/false), never their values. |
| GET | `/stats` | ✓ | Dashboard counters and a 24-hour usage chart. |
| GET | `/activity` | ✓ | Audit log. |
| GET | `/settings` | ✓ | Retention and OTP rules (non-secret). |
| PATCH | `/settings` | ✓ | `message_retention_minutes` (1–1440), `otp_enabled`, `otp_min_length` / `otp_max_length` (4–8), `otp_keywords`, `otp_trusted_senders`, `otp_ignored_senders`, `block_remote_images` |

## Socket.IO

Connect to `/socket.io` with the session cookie. Connections without a valid cookie are refused. Events arrive only in the owner's private room:

- `message:new` → `{message: MessageSummary, otp: OTPCode | null}`
- `messages:expired` → `{ids: [...]}`
