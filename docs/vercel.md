# Vercel operation

FormatReady runs native Django on Vercel, with Neon PostgreSQL, private Vercel Blob, Vercel Queues and isolated Vercel Sandbox processing. The small TypeScript function in `api/files.ts` issues scoped Blob URLs through Vercel's signing SDK. Vercel compiles this function during deployment. Browser TypeScript in `frontend/app.ts` compiles to the committed `static/app.js`; run `npm run build` before committing. CI verifies the output is current. Django static assets are collected automatically during builds.

Public application: https://formatready.vercel.app. The connected GitHub repository is `EyuAd/formatready`; pushes to `codex/formatready-mvp` deploy production. Team and deployment-specific aliases remain protected.

## Environments

The `formatready` project belongs to `eyu-builds`. Preview/development and production have separate databases, private Blob stores and signing secrets. Both Neon databases use the Free plan; Vercel remains on Hobby. No plan upgrade or real-payment integration was enabled. Usage remains subject to provider allowances.

Required variables:

- Provider-managed: `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `BLOB_READ_WRITE_TOKEN`.
- Secret: `SECRET_KEY`, `BLOB_BRIDGE_SECRET`, `CRON_SECRET`.
- Config: `DEBUG=0`, `PRIVATE_STORAGE=blob`, `DOCUMENT_SANDBOX=vercel`, `JOB_QUEUE=vercel`, `SANDBOX_SNAPSHOT_ID`.

Local `.env*`, `.vercel/`, private documents and provider skill files are excluded from Git and deployment uploads. Never print or commit credential files. System deployment hostnames are allowed automatically; add any custom domain through `ALLOWED_HOSTS`.

## File and job lifecycle

1. An authenticated, CSRF-protected request creates an expiring upload intent for one owner, template, filename and size.
2. A five-minute grant permits one exact private pending-object path, DOCX content type and declared size, up to 20 MB. Bytes go directly to Blob, avoiding the Function payload limit.
3. Finalization verifies the stored bytes, snapshots the template/price, copies the original into a server-only path and records its SHA-256. Repeated finalization returns the same order.
4. A private queue subscriber claims the order with a database lease. It creates a disposable Sandbox with outbound networking denied, one vCPU and a bounded lifetime. Only processor code, this document and its formatting instructions enter the VM; database and Blob credentials never do.
5. DOCX, PDF and page images are stored privately. Lease checks before and after upload prevent a deleted order from becoming ready again. Failed or abandoned attempt outputs are removed.
6. Downloads require ownership, an unexpired order and, for formatted exports, verified payment. Download grants last at most 60 seconds. Holders can use a grant during that short window; no permanent public file URLs are issued.

The dependency-only Sandbox snapshot contains LibreOffice, Poppler, Liberation/DejaVu fonts, lxml and python-docx. Rebuild with `scripts/build_sandbox.py` after dependency updates and before its one-year expiry, then change the snapshot ID in both environments. Processor code is uploaded per job, so application changes do not require a new dependency snapshot.

## Releases and administration

Vercel uses Python 3.12 and Node 24. Keep `pyproject.toml` dependencies aligned with `requirements.txt`. The private queue subscriber is declared in `[[tool.vercel.subscribers]]`.

Run migrations using `DATABASE_URL_UNPOOLED` before deploying. Builds intentionally do not migrate databases. `python manage.py seed_demo` preserves existing pilot settings and creates the clearly labeled sample template when missing.

Use `vercel deploy --target preview --scope eyu-builds` explicitly for previews. After acceptance checks, use `vercel deploy --prod --scope eyu-builds`. Access protected previews through the CLI or project-scoped OIDC test access; keep deployment protection enabled.

`scripts/configure_vercel.py` sends generated secrets through stdin and keeps ignored local copies. `scripts/initialize_production.py` creates the first administrator only when its username is absent; run that bootstrap only with the owner's explicit authorization. The login is saved in `.env.admin.local`, never in Git.

## Retention and limits

Access expires immediately at the recorded expiry time. Hobby Cron calls `/internal/retention/` daily at 03:00 UTC with `CRON_SECRET`. Physical cleanup of expired documents and abandoned intents may lag expiry by up to a day. User-requested deletion removes live objects immediately. Provider backups have separate retention policies.

Queue messages contain only order ID and phase. Logs record references, message IDs and error classes, not document content or signed URLs. Review failures in `/staff/` and Vercel logs. Interrupted jobs can be retried; duplicate deliveries cannot acquire an existing lease.

Keep demonstration-payment mode enabled until legitimate payment instructions and operator procedures are configured. Word TOC fields need a final update in Word. Word and LibreOffice pagination can differ. Administrator source-guideline uploads use the regular form and must stay below the Function request limit; student documents use direct uploads.
