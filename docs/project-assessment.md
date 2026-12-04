# Project assessment and next steps

This is a code inspection, not a production certification or integration test.

## Priority 1: security and operational readiness

- Operator HTTP endpoints and the audio WebSocket use separate shared-token
  checks. Per-user authentication, authorization, auditing, rate limits, secure
  deployment and a trusted audio adapter are still required before exposure.
- Configure the optional explicit CORS allowlist for cross-origin deployments.
  CORS is not authentication and does not protect WebSockets or non-browser clients.
  Remove default ARI and database passwords for production and provision secrets
  outside the repository.
- Active-call responses are limited to dashboard fields, but still contain caller
  IDs and require the shared operator token. Routine logs omit caller numbers, DTMF digits,
  transcripts and AI function arguments; exception messages and channel IDs can
  still contain sensitive information. Review all logs and retention policies,
  and set up access controls, monitoring and alerts for the deployment.
- Test backups and restoration in an isolated environment. No automated backup,
  migration rollback or recovery procedure has been verified in this repository.

## Priority 2: make core functionality real

- Dashboard totals other than active calls are unavailable; call logs, tickets,
  leads and appointments pages display placeholders rather than API data.
- Configure a production same-origin `/api` proxy or an explicit reachable API
  URL for the chosen host. The Vite proxy is for local development only.
- TTS playback uses a placeholder media URI, and the audio bridge needs validation
  against the actual Asterisk external media protocol. End-to-end calling has not
  been verified. Test FreePBX, database and OpenAI interactions with real services.
- Expand frontend coverage, add integration tests and database migrations, and
  implement broader readiness checks for deployment dependencies.

## Priority 3: delivery

- Select hosting, staging and production environments before implementing CD.
  Define who approves deployments and where secrets are held.
- Configure GitHub branch protection to require review and the `Frontend build`
  `Backend checks` and `MySQL integration` jobs. Repository settings must be changed on GitHub;
  the workflow itself cannot enforce this.
- Store tested release artifacts beyond CI's 14-day retention and exercise a
  rollback of frontend, backend and database in staging before production use.

## Health endpoints

- `GET /health/live` returns 200 when the process can respond; it does not check
  external services and should not be used as a readiness check.
- `GET /health/ready` returns 200 only if both database pools answer `SELECT 1`
  within a shared two-second timeout and the current worker's ARI WebSocket is
  connected; otherwise it returns 503. It does not verify OpenAI, audio, or that
  a real call can complete. State and active calls are per process, so multiple
  workers do not have a shared view; avoid assuming these endpoints represent
  the whole deployment in a multi-worker setup.
- These endpoints are currently unauthenticated. Restrict network access and
  configure monitoring and alerting in the chosen deployment environment.

## OpenAI integration status

The chat, transcription and speech calls use the pinned OpenAI 1.x async SDK;
unit tests mock the client and do not contact OpenAI. Transcription buffers WAV
audio in memory. Real credentials, audio handling, function-call continuation,
Asterisk playback and the full call flow still require integration testing; TTS
playback remains a placeholder. Reinstall backend requirements after updating,
including the httpx compatibility constraint for the pinned SDK.

Function responses are recorded in the in-memory conversation before the next
turn, and histories are cleared on StasisEnd. In-flight database actions are not
rolled back when a call ends; action idempotency, customer confirmation and real
telephony behavior still need design and integration testing.

## Database schema compatibility

Fresh initializer tables store Radius usernames as `VARCHAR(64)` and ticket
numbers use random UUIDs rather than second-resolution timestamps. Existing
installations are not modified automatically. Review and test the manual
[username migration](database-migrations.md) before applying it. Other schema
mismatches, including the call-log schema, still require reconciliation.

Database customer and billing lookup helpers distinguish failures from a genuine
missing record, but call startup no longer performs an unverified account lookup. Actual spoken error delivery remains
unverified because Asterisk TTS playback is still a placeholder. The application
does not currently implement human-agent transfer; responses direct callers to
contact support rather than claiming a transfer occurred.

ARI call setup runs in tracked per-call tasks so a slow setup does not block the
ARI event reader. Duplicate start events are ignored, pending setup is cancelled
on StasisEnd, and shutdown waits for setup tasks before closing databases. This
is unit-tested with mocks only; reconnection reconciliation, multi-worker state,
actual media and concurrent FreePBX call handling still require integration tests.

AI action inputs are now checked against bounded schemas before database access:
required fields, supported values, date syntax and a nonempty caller ID are
validated. This is input validation only: caller ID is not proof of identity,
appointments are not checked against availability or business rules, and no
customer confirmation or duplicate-action prevention is implemented. In
particular, the `check_billing` action does not access or disclose billing data;
it directs the caller to the accounts team until identity verification is designed.
The model prompt is not a security boundary and may still generate inaccurate or
sensitive responses. Greeting and AI system prompt do not include customer name, plan or status.
Transcripts still go to the AI provider. New tickets, appointments, and call
logs leave `user_id` NULL rather than linking an account using unverified caller
ID; previously created records are unchanged. A verified association workflow
and broader privacy review are still required before production.

## Audio WebSocket access

The `/ws/audio/{channel_id}` endpoint is disabled unless `AUDIO_WS_TOKEN` is
set to a strong random value of at least 32 UTF-8 bytes. A client must send it as
`Authorization: Bearer <token>` and refer to an active channel. Audio frames
larger than 32,000 bytes are rejected after receipt. The token is a shared
service credential, not per-user or per-call authorization. It does not secure
the HTTP APIs, which use a separate operator token. Per-user authorization,
rate limits, transport-level frame limits and network restrictions are still required. Do not put the token
in a URL, browser bundle, repository, or logs; use TLS and a secret manager.

**Integration is not complete:** the existing Asterisk external media setup has
not been validated and does not supply this bearer header. Direct media clients
will be rejected, including when no token is configured. A compatible trusted
media adapter is required to bridge the real Asterisk media protocol and send
the header securely. If a reverse proxy injects the header, it must authenticate
and restrict the upstream adapter and strip untrusted client headers; otherwise
it can bypass this check. No adapter or proxy is configured here. TTS playback
is still a placeholder; do not treat the call path as production-ready.

## Operator HTTP access

The `/`, `/calls/active`, and `/calls/{channel_id}/hangup` endpoints require
`Authorization: Bearer <token>`. `OPERATOR_API_TOKEN` must be set in the backend
process to a strong, randomly generated ASCII token of at least 32 bytes; use a
separate token from `AUDIO_WS_TOKEN`. Missing or short configuration returns
503, and invalid or missing credentials return 401. The dashboard accepts the
token at runtime and keeps it in page memory until disconnect, navigation or
reload. Do not put tokens in frontend environment variables, URLs, logs, chat,
shell history or committed files. Set them using a secure secret manager, use
HTTPS and ensure proxies do not log Authorization headers. Only enter tokens on
a trusted dashboard and configure `VITE_API_URL` only to a trusted backend.

This shared token grants all operator actions, including hangup, to every holder.
It is not a user account, role-based access control, audit trail, rate limiter,
identity verification, or complete production security. `/health/live`,
`/health/ready`, and API documentation remain unauthenticated; restrict their
network exposure. Token compromise requires rotation on the server and clients.
