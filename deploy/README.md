# Hetzner production

Celestial Insight runs on one k3s node in the default namespace. The public web app and API share a
Django process. The former Streamlit hostname redirects to the web app. The app uses a dedicated service
account without a mounted API token. Traefik is the only ingress allowed by the network policy. Keep
its selectors and the Uvicorn trusted proxy range in sync with the cluster.

## Release

Run `uv run --frozen pytest` and `uv run --frozen ruff check` first. Compile changed translations with
`uv run python manage.py compilemessages`. Run `deploy/publish.sh` on the workstation with Podman and
the existing SSH alias. It builds the current working tree, pushes through an SSH tunnel, updates
the image digest in `web.yaml`, and runs `rollout.sh` on the server. Record the new digest in Git.
The script only applies the web deployment and its network policy. Apply changes to the other
manifests separately using `kubectl -n default apply -f <file>` on the node.

The rollout prefetches the image, takes a verified snapshot, and replaces the sole replica. Expect
a brief interruption while the migrations and readiness checks complete. SQLite lives at
`/data/db.sqlite3` on the `celestial-data` claim. Keep one writer and the Recreate strategy.
The current volume has reclaim policy Retain. The init container rejects an empty database.
Startup never loads fixtures or creates a superuser.

For a compatible rollback use `kubectl -n default rollout history deployment/celestial-web`, then
`kubectl -n default rollout undo deployment/celestial-web --to-revision=<revision>`. Check schema
compatibility first. Keep the target digest in the local registry and update the manifest to match.
Verify `/health/` and `/ready/` return 204, the journey renders, and a request to the old domain
redirects to the new one. A healthy startup includes a successful Django deployment check.

## Node configuration

The server uses `~/.local/share/celestial-ops/`. The registry binary is extracted from
`docker.io/library/registry:2.8.3@sha256:46faa9a1ae6813194b53921a370f2f4f8c5e1aae228a89bceafef5847a6a3278`.
Its private registry.yml configures filesystem storage in the images subdirectory, a random HTTP secret
and a loopback listener on 127.0.0.1 port 15230. The registry holds the deployable images locally.
Rebuild from this repo after node loss. User systemd runs the registry and backup units with lingering
enabled. The operations directory and decryption key must remain private.

For a replacement node, restore the registry service, install `backup.sh` and the public recipient certificate,
and provision the service account and claim from `storage.yaml`. Bind the claim with a temporary restore pod
running as UID and GID 10001 with fsGroup 10001. Patch the bound PV reclaim policy to Retain.
Provision `celestial-runtime` with DJANGO_SECRET_KEY and TAROT_OPENROUTER_API_KEY from a secure source.
Both agents use OpenRouter with openai/gpt-4o when this key is present. To switch back to direct OpenAI,
configure OPENAI_API_KEY, remove TAROT_OPENROUTER_API_KEY and restart the deployment.
Keep the signing key stable. Update the encrypted recovery copy of the secret after changing it.
Restore a verified database before starting the web deployment. For an intentionally new installation,
run migrate, seed_demo and createsuperuser once in a maintenance pod. Apply the service and HTTPS
manifests plus `reader.yaml` with Traefik, cert-manager, the letsencrypt issuer and the existing
redirect-https and secure-headers middlewares available.

## Backup and recovery

- At 02:15 UTC the server timer uses the SQLite backup API, verifies integrity and references, then
  encrypts with OpenSSL CMS using AES-256-GCM and the workstation public certificate. It keeps
  daily snapshots for about 30 days. The same job runs before upgrades.
- At 03:15 UTC the workstation user timer pulls encrypted files over SSH and verifies the latest
  snapshot in memory. It catches up when the workstation user manager starts and retries failures
  hourly. Local retention is about 90 days. The workstation must periodically be online.
- Inspect `systemctl --user list-timers` and `journalctl --user -u celestial-backup.service` on Hetzner,
  and `journalctl --user -u celestial-pull.service` locally. Trigger a fresh pair with
  `ssh hetzner systemctl --user start celestial-backup.service` and
  `systemctl --user start celestial-pull.service`.
- Files are in `~/.local/share/celestial-backups/`. Protect `~/.config/celestial-backups/recovery.key`
  and `recipient.crt`. Keep a separate secure copy of both. Losing the key prevents decryption.
  The server receives only the certificate.
- Run `deploy/restore-check.sh /path/to/live-TIMESTAMP.cms` locally. For disaster recovery,
  work on a separate claim. Decrypt with `openssl cms -decrypt -binary -inform DER -inkey recovery.key
  -recip recipient.crt -in /path/to/live-TIMESTAMP.cms` from the private key directory, piping
  directly over SSH into the restore pod. Write to a new file with mode 0600. Verify integrity,
  ownership, timestamps and row counts in isolation before switching the deployment. Keep both
  the old claim and an encrypted pre-restore snapshot through validation. Never overlay a live SQLite file.

## Product controls

Daily AI attempt limits use UTC and are configurable through the three values in `.env.example`.
One attempt can include multiple provider requests. The site cap covers API validation and interpretation.
A single draw can have one initial attempt and two retries after failures. Guest limits use a keyed
hash of the client address. A separate quota limits draws to 50 per address per day.
The admin Daily activity view counts page loads including bots, web draws, completed interpretations,
failures and account registrations. Counts are events, not unique people.
The internal credit ledger accepts idempotent signed adjustments from trusted code only.
There is no public checkout or credit spending. Web accounts use username and password.
Email recovery remains disabled.

## Telegram

The Django deployment handles private commands for @evil_celestial_bot. Keep standalone polling off.
Set TELEGRAM_CHANNEL_ENABLED=true, TELEGRAM_BOT_TOKEN and an independent TELEGRAM_WEBHOOK_SECRET
in celestial-runtime. Register /telegram/webhook/ over HTTPS with that secret and message updates only.
The menu Web App URL is /telegram/. Signed launches create separate Telegram accounts. The /history
button opens /telegram/?view=history. The /daily card is stable per private chat and server date.
After rotation, replace the secret values, refresh encrypted recovery, restart the deployment,
and confirm the menu and webhook via the Bot API.

## Optional spread matching

Set TAROT_JEV_API_KEY in celestial-runtime and restart the deployment to enable TypeSafe Jev.
With this key absent, the consent checkbox stays hidden. Jev receives only the question on a
valid, opted-in recommended spread with interpretation enabled. Manual spreads and card-only
draws bypass Jev. Consent from the former spread-only checkbox does not enable classification.

The classifier sends one request with eight choices, a four-second deadline and no SDK retries.
Scope takes precedence over topic. Only known answers with confidence of at least 0.75 are
accepted independently. Ambiguous recommendations, timeouts, errors and exhausted quotas
keep the local theme and intent suggestion. Separate daily buckets use ACCOUNT_AI_LIMIT
per network and SITE_AI_LIMIT across the site. Remove the key and restart to disable matching.

Only positive safety and sensitivity flags are retained in Reading.guidance_flags alongside
the saved draw. The full response and confidence scores are discarded. Local safety rules
always run for interpretations. Retries reuse stored flags without another Jev call.

### Browser sign-in

The bot's private /login command or /start login deep link issues a 5-minute single-use code.
Requesting another replaces it. Browser and Mini App sign-ins resolve the same Telegram identity.
Keep TELEGRAM_WEBHOOK_SECRET private. Never log the webhook response body or the website code.

For optional Google login, configure a Web application OAuth client with the exact authorized redirect URI
`https://celestial-insight.evillab.tech/account/google/login/callback/`. Set GOOGLE_CLIENT_ID and
GOOGLE_CLIENT_SECRET in celestial-runtime, update the encrypted recovery copy, and restart the web deployment.
Both values are required to expose the button and callback. Verify with a test account after enabling it.
