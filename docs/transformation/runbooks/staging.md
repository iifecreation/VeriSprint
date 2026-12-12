# Staging runbook

Staging is a separate copy of the whole product, on its own server, database, storage bucket, GitHub App
and test-mode payment keys. It exists to verify what can't be verified on a laptop. It holds no real
customer data, and nothing here deploys production.

Status (2026-12-12): the compose configuration is validated and the app accepts the generated settings.
The images have not been built and the stack has not been started yet.

## 1. What you need to choose or create (owner)

| Item | Notes |
|---|---|
| A Linux server with Docker | It runs Postgres, Redis, the API, a worker and three web apps, and builds the images. Start with 4 vCPU, 8 GB memory and 60 GB disk; adjust after the load test. |
| A staging domain | `staging.<your-domain>` plus `api.`, `app.` and `admin.` under it, all pointing at the server. Ports 80 and 443 open. |
| A storage bucket for staging only | S3 or S3-compatible (`AWS_ENDPOINT_URL`). Private. |
| A second GitHub App for staging | Webhook `https://api.<staging-domain>/github/webhook`, sign-in callback `https://api.<staging-domain>/auth/github/callback`. Install it on a throwaway repository only. |
| Stripe and Paystack **test-mode** keys | Never live keys. Stripe webhook: `https://api.<staging-domain>/billing/webhook`; Paystack: `https://api.<staging-domain>/billing/webhook/paystack`. |
| A Resend key | For invites, password resets and alerts. |
| A Sentry project | Its DSN goes in `SENTRY_DSN`. |
| A sandbox provider | Separate decision, see ADR-0003. Until then, checks that run customer code stay blocked. |

## 2. Create the settings file (on the server)

```bash
./infra/scripts/init-staging-env.sh staging.example.com
```

It writes `.env.staging` with fresh random passwords and lists the values still to fill in. The file is
readable only by you and ignored by git. Set `GITHUB_WEBHOOK_SECRET` from the file as the GitHub App's
webhook secret.

## 3. Start it

```bash
docker compose --env-file .env.staging -p verisprint-staging -f docker-compose.prod.yml -f docker-compose.staging.yml up -d --build
```

Migrations run first; the API starts only if they succeed. HTTPS certificates are requested automatically.

## 4. Check it

```bash
./infra/scripts/staging-smoke.sh staging.example.com
```

Create the first operator (asks for a password and sets up MFA):

```bash
docker compose --env-file .env.staging -p verisprint-staging -f docker-compose.prod.yml -f docker-compose.staging.yml exec api python -m app.cli create-operator
```

Send one test event to Sentry, then find it in the Sentry project under environment `staging`:

```bash
docker compose --env-file .env.staging -p verisprint-staging -f docker-compose.prod.yml -f docker-compose.staging.yml exec api python -c "import sentry_sdk; from app.main import app; sentry_sdk.capture_message('VeriSprint staging test'); sentry_sdk.flush(5)"
```

## 5. What to verify there

| Check | Closes |
|---|---|
| Install, uninstall and reinstall the GitHub App; push a commit; open and update a PR | R05, R11, A10 live |
| Invite someone and reset a password by email | A06 email path |
| Stripe and Paystack test checkout, renewal failure, cancellation | A17 live |
| Back up, then restore into an empty database, and time both (`backup-restore.md`) | A19 recovery times |
| Load test: one 300-repo install, two installs at once, a burst of webhooks | R08 at scale |
| Dynamic security scan (for example OWASP ZAP) against the staging hosts only | DAST gate |
| A test error reaches Sentry with no personal data or customer code in it | monitoring gate |
| Sandboxed builds and tests | A03, A05 runtime, A13 (needs the sandbox provider) |

Record results in `release-candidate.md`. Anything not run stays listed as not verified.

## 6. Stop or remove it

`... down` stops it and keeps the data. `... down -v` also deletes the staging database for good.
