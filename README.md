# MailBox Hub

A private, single-owner platform for managing up to **1,000 temporary email addresses** on a **custom domain you own**.

It receives real inbound mail through a signed provider webhook (Mailgun Inbound Routes, or Cloudflare Email Routing with an Email Worker). It shows every message in one live inbox, detects OTP codes, and deletes messages automatically after **10 minutes** (configurable).

> **Status of real email receiving.** The webhook integration is implemented and tested with correctly signed requests. Real mail will only arrive after you connect your own domain and provider credentials (see the setup sections below). It has **not** yet received live mail through a real provider.

---

## Features

| Area | What you get |
|---|---|
| Auth | Single owner account: one-time setup token or CLI. Argon2id hashing. JWT in httpOnly cookies with double-submit CSRF protection. Server-side logout revocation. Rate-limited login. |
| Dashboard | Totals, active mailboxes, received, OTPs, expired; a 24-hour usage chart; recent emails; activity feed; quick actions |
| Generator | 1 / 10 / 50 / 100 / 1,000 addresses or a custom count; readable or random usernames; custom username; optional mailbox expiry; copy, copy all, CSV, bulk delete |
| Mailboxes | Search, status, domain filter, sort, pagination, select-and-delete, enable/disable, server-side CSV export, mobile card layout |
| Inbox | Live updates over Socket.IO. Read/unread, search, filters. Sanitized HTML in a sandboxed iframe with plain-text fallback. Remote images and tracking pixels blocked. Attachment metadata with unsafe-type warnings. Expiry countdown. |
| OTP Center | Context-aware 4–8 digit detection: keywords, sender rules, and negative signals for prices, phone numbers, orders, dates and years. One-click copy; link to the email. |
| Settings | Domains with DNS verification (TXT ownership + MX), provider status, retention and OTP rules, password change, security status, system health and backup status |
| Ops | Docker Compose (Postgres, Redis, API, Celery worker and beat, Nginx with HTTPS, Certbot, nightly backups) |

## Project structure

```
mailbox-hub/
├── backend/
│   ├── app/
│   │   ├── __init__.py          # app factory, JWT, CORS, Socket.IO, security headers, CLI
│   │   ├── extensions.py
│   │   ├── sockets.py           # authenticated Socket.IO connections
│   │   ├── models/              # User, Domain, Mailbox, Message, Attachment, OTPCode, AuditLog, ...
│   │   ├── routes/              # auth, domains, mailboxes, messages+otp, system
│   │   ├── services/            # otp_detector, sanitizer, inbound, mailbox, domain, stats, settings
│   │   ├── webhooks/            # provider adapters (Mailgun, Cloudflare) + webhook route
│   │   ├── tasks/               # Celery app + expiry/cleanup tasks
│   │   └── utils/               # security, errors, pagination, audit, time
│   ├── migrations/              # Alembic (Flask-Migrate) - initial schema
│   ├── tests/                   # pytest suite
│   ├── config.py  wsgi.py  celery_worker.py
│   └── requirements.txt  requirements-dev.txt
├── frontend/
│   └── src/
│       ├── components/ (+ ui/)  # shadcn/ui-style components
│       ├── layouts/  pages/  hooks/  services/  types/  lib/  test/
│       └── App.tsx
├── docker/                      # Dockerfiles, entrypoints, backup script
├── nginx/                       # reverse proxy + HTTPS + security headers
├── docs/                        # API.md, cloudflare-email-worker.js
├── scripts/                     # dev-setup.ps1, obtain-certificate.sh, restore-backup.sh
├── docker-compose.yml           # production stack
├── docker-compose.dev.yml       # Postgres + Redis for local development
└── .env.example
```

---

## 1. Install dependencies (Windows PowerShell)

Requirements: Python 3.12+, Node.js 20+, and Docker Desktop (for PostgreSQL and Redis; or install them natively).

```powershell
cd "D:\Email Management Platform\mailbox-hub"
powershell -ExecutionPolicy Bypass -File scripts\dev-setup.ps1
```

The script creates `.env` with fresh random secrets, a `backend\.venv` virtual environment, and runs `npm install`. To do the same steps by hand:

```powershell
Copy-Item .env.example .env          # then edit secrets; set JWT_COOKIE_SECURE=false for local http
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements-dev.txt
cd ..\frontend
npm install
```

## 2. Run locally

Open **four** PowerShell windows in `D:\Email Management Platform\mailbox-hub`.

**Window 1 – infrastructure**
```powershell
docker compose -f docker-compose.dev.yml up -d
cd backend
.\.venv\Scripts\flask.exe --app wsgi db upgrade
```

**Window 2 – API + Socket.IO** (http://127.0.0.1:5100)
```powershell
cd backend
.\.venv\Scripts\python.exe wsgi.py
```

**Window 3 – Celery worker + beat** (runs the 10-minute message purge). On Windows, use the `solo` pool:
```powershell
cd backend
.\.venv\Scripts\celery.exe -A celery_worker:celery worker --pool=solo -l info -B
```

**Window 4 – frontend** (http://localhost:5173; it proxies `/api` and `/socket.io` to port 5100; override with `$env:VITE_BACKEND_URL`)
```powershell
cd frontend
npm run dev
```

Open http://localhost:5173. The first visit shows **Set up MailBox Hub**: enter your email, a strong password, and the `SETUP_TOKEN` from `.env`. You can also create the owner from the CLI:

```powershell
cd backend
.\.venv\Scripts\flask.exe --app wsgi create-owner
```

After setup, remove `SETUP_TOKEN` from `.env`. Setup is refused anyway once an owner exists.

> **Try the UI before DNS is ready:** set `ALLOW_UNVERIFIED_DOMAINS=true` in `.env` (development only; the app refuses to start with it in production). You can then generate addresses, but no mail will arrive until DNS and the provider are configured.

## 3. Configure the custom domain

1. Buy a domain and point its nameservers to **Cloudflare** (free plan is fine).
2. In MailBox Hub, go to **Settings → Domains → Add domain**. Choose the provider (Mailgun or Cloudflare).
3. MailBox Hub shows the records to create in **Cloudflare → DNS**:

   | Type | Name | Value |
   |---|---|---|
   | TXT | `@` (or the subdomain) | `mailbox-hub-verify=<token shown in the UI>` (proves you own the domain) |
   | MX | `@` | Mailgun: `mxa.mailgun.org` and `mxb.mailgun.org` (priority 10). EU region: `mxa.eu.mailgun.org`, `mxb.eu.mailgun.org`. Cloudflare Email Routing adds `route1/2/3.mx.cloudflare.net` automatically. |

4. Click **Verify DNS**. The domain becomes **Verified** only when the TXT record matches **and every MX record** points to the provider. Addresses cannot be generated on unverified domains, and public providers like Gmail or Outlook cannot be added.

Tip: use a dedicated subdomain (e.g. `inbox.yourdomain.com`) so your main domain's mail is unaffected.

## 4. Configure inbound email

MX records alone do not store mail. The provider receives the message and POSTs it to your webhook.

### Option A – Mailgun Inbound Routes
1. Mailgun → **Domains → Add domain** (the same domain or subdomain). Add the DNS records Mailgun asks for, including SPF/DKIM if you also want to send mail.
2. Mailgun → **Receiving → Create route**:
   - Expression: **Match recipient** → `.*@inbox.yourdomain.com` (catch-all)
   - Action: **Forward** → `https://YOUR_APP_DOMAIN/api/webhooks/inbound`
   - Optionally also tick **Stop**.
3. Mailgun → **Sending → Webhooks → HTTP webhook signing key**. Put it in `.env`:
   ```
   INBOUND_PROVIDER=mailgun
   MAILGUN_WEBHOOK_SIGNING_KEY=key-xxxxxxxx
   ```
4. Restart the backend. **Settings → Email Provider** should show *Webhook signing secret: Configured*.

### Option B – Cloudflare Email Routing + Email Worker (free)
1. Cloudflare → your domain → **Email → Email Routing → Enable** (adds the MX records).
2. Create a Worker from [docs/cloudflare-email-worker.js](docs/cloudflare-email-worker.js) and set its variables:
   `WEBHOOK_URL=https://YOUR_APP_DOMAIN/api/webhooks/inbound/cloudflare` and `WEBHOOK_SECRET=<random>`.
3. Email Routing → **Catch-all address → Send to a Worker** → your worker.
4. In `.env`: `INBOUND_PROVIDER=cloudflare` and `CLOUDFLARE_WEBHOOK_SECRET=<same random value>`.

### How a message is processed
Provider → `POST /api/webhooks/inbound`. Then:

1. Verify the HMAC signature and the ±5-minute timestamp; reject replayed tokens.
2. Match the recipient to an **active** mailbox on a **verified** domain. Anything else gets `406`, so Mailgun will not retry it.
3. Sanitize the HTML and block remote images.
4. Store the message idempotently: unique per mailbox and `Message-ID`, so provider retries are safe.
5. Detect any OTP.
6. Push a Socket.IO event to the dashboard.
7. Celery beat deletes the message (and its OTP and attachment metadata) when it expires.

Attachment **files are never stored**; only filename, type, size and an unsafe-type flag are kept.

**Test it:** generate an address, send it an email from any account, and watch it arrive in the Inbox.

## 5. Deploy to an Ubuntu VPS

1. Point an `A` record such as `mail.yourdomain.com` (your `APP_DOMAIN`) at the VPS IP. Open ports 80 and 443.
2. Install Docker:
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER && newgrp docker
   ```
3. Copy the project to the server, e.g. `scp -r mailbox-hub user@vps:~/`, or push it to a private git repo and clone it.
4. Create and edit `.env`:
   ```bash
   cd ~/mailbox-hub
   cp .env.example .env
   nano .env     # APP_ENV=production, APP_DOMAIN, strong SECRET_KEY / JWT_SECRET_KEY / SETUP_TOKEN,
                 # POSTGRES_PASSWORD, CORS_ORIGINS=https://APP_DOMAIN, provider key,
                 # JWT_COOKIE_SECURE=true, ALLOW_UNVERIFIED_DOMAINS=false
   ```
5. Start the stack. Migrations run automatically. Nginx starts with a temporary self-signed certificate.
   ```bash
   docker compose up -d --build
   ```
6. Get the real Let's Encrypt certificate (renewal is automatic every 12 hours):
   ```bash
   chmod +x scripts/*.sh
   ./scripts/obtain-certificate.sh you@yourdomain.com
   ```
7. Open `https://APP_DOMAIN`, create the owner with the setup token, then remove `SETUP_TOKEN` from `.env` and run `docker compose up -d`.

**Backups:** the `backup` service runs `pg_dump` nightly into the `backups` volume and keeps 14 days (`BACKUP_RETENTION_DAYS`). The status appears in **Settings → System**. To restore: `./scripts/restore-backup.sh <file.dump>`. Copy backups off the server too, e.g. with `docker run --rm -v mailbox-hub_backups:/b alpine tar c /b > backups.tar`.

**Logs:** `docker compose logs -f backend worker nginx`

## 6. Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest --cov=app
cd ..\frontend
npm test
npm run build
```

Backend tests cover authentication and the single-owner setup; CSRF, logout revocation and rate limiting; domain validation and DNS verification; bulk generation of 1,000 unique addresses; duplicate and reserved usernames; isolation between users; Mailgun and Cloudflare signature verification, replay protection and idempotent retries; unknown, disabled and expired recipients; malformed payloads; HTML sanitization; attachment flags; OTP extraction, including false-positive cases; realtime Socket.IO events; message purge (with OTP and attachments) that keeps the mailbox; mailbox expiry; settings validation; and confirmation that no secrets appear in responses.

## Security notes

- Secrets live only in environment variables. API responses report whether a secret is set (true/false), never its value.
- Inbound HTML is sanitized on the server (nh3 allowlist), sanitized again on the client (DOMPurify), and rendered in an iframe without `allow-scripts` or `allow-same-origin`, under a CSP that blocks all network access.
- All queries go through the SQLAlchemy ORM with bound parameters. CSV exports are protected against formula injection.
- Rate limits apply in Flask-Limiter (Redis) and again in Nginx.
- The audit log records sign-ins, failed sign-ins, setup, domain, mailbox and settings changes, and rejected webhooks.

## Performance notes

Indexes cover the hot paths: mailbox lookup by address, message listing by mailbox and time, expiry scans, and OTP by time. Every list is paginated. Bulk generation checks uniqueness with batched `IN` queries. The purge job deletes in batches of 500. Socket.IO events go through the Redis message queue, so Celery workers and multiple web processes can publish them. The design target is 1,000 mailboxes with moderate traffic. It has **not** been load-tested, so measure before relying on it for heavy volume.
