# FormatReady

Live demonstration: [formatready.vercel.app](https://formatready.vercel.app). Payments remain in demonstration mode.

A small Django MVP for formatting academic Word documents while preserving the student's writing. The interface follows the selected white, navy and blue design, with a guided upload → headings → review → payment → download workflow.

**This is a pilot application, not a claim of university compliance.** The seeded template is explicitly marked **“Sample template — not university approved.”** No university-specific rules or payment account details are invented.

## What is implemented

- Responsive server-rendered pages, self-hosted Inter and Bootstrap Icons, and a TypeScript browser client.
- Account creation and sign-in, per-user order history, private uploads, authorized downloads and deletion.
- Configurable template rules, required cover fields, version snapshots, and Django administration for source guidelines, review and disabling.
- DOCX package validation, heading suggestions/confirmation, durable Vercel Queues (or a local database-backed worker), retryable jobs, and stale-job recovery.
- Original-package formatting with lxml: page size/margins, body fonts and spacing, indentation/alignment, heading levels 1–3, cover details, Word TOC fields, section breaks, preliminary/main numbering, and reference-list layout.
- Existing tables, images, hyperlinks, citations, footnotes, equations, captions and other untouched parts remain in the package. The original upload is never edited.
- A structural preview derived from the actual saved DOCX. When isolated LibreOffice conversion is available, page images come from the same PDF offered for download and that PDF comes from the offered DOCX.
- Configurable ETB pricing and legitimate manual-payment instructions; submitted references remain pending until a permitted administrator independently approves them. Payment state is separate from processing state and decisions are audited.
- A staff dashboard for payment verification, failures and manual-review requests; Django admin for users/templates/settings.
- Retention expiry, a purge command, idempotent uploads and queue claims, guarded downloads, CSRF protection and basic login/upload throttling.

No AI API key, paid AI dependency, Redis or extra application microservice is needed. PostgreSQL is configured through `DATABASE_URL`; SQLite is a convenient local-only default.

## Local setup

Browser code lives in `frontend/app.ts`; the private file-access function lives in `api/files.ts`.
Use Node 24 and run `npm ci`, then `npm run build` after editing TypeScript. Run `npm run watch` while developing.
`npm run typecheck` checks both browser and server code; `npm test` runs the TypeScript tests.
The compiled `static/app.js` is committed so Django can serve it without a Node process.
CI rebuilds it and rejects out-of-date generated JavaScript. Edit the `.ts` source, not the generated `.js` file.

Python 3.11 or 3.12 is supported. Run from this directory.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python scripts/make_samples.py
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

In a **second terminal**, activate the same environment and start the worker:

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py runworker
```

On Linux/macOS use `source .venv/bin/activate`, `cp .env.example .env`, and the same Python commands. The worker must remain running; uploads intentionally do not process inside web requests.

Open <http://127.0.0.1:8000/>. Create a student account, choose **Try a sample document**, confirm headings and enter the required title/name. The sample files in `samples/` are synthetic demonstrations, not research or real student data.

To test the manual-payment gate, submit a demonstration reference. Sign in with the superuser you created, open `/staff/`, review the order, and record a **demonstration approval**. Sign back in as the student to download. **Do not send money in demonstration mode.** No built-in account or administrator password is seeded or shipped.

`DOCUMENT_SANDBOX=local` is a development-only XML-processing mode. It runs in a separate child process with a timeout, but is **not an OS security boundary**. It never launches LibreOffice. Use Docker or the network-denied Vercel Sandbox mode before accepting untrusted public uploads.

## PostgreSQL

For the hosted version, see [Vercel operation](docs/vercel.md). It uses separate preview/production Neon databases and private Blob stores, direct uploads up to 20 MB, a private queue consumer, and isolated LibreOffice processing.

Set a unique `POSTGRES_PASSWORD` in `.env`, then:

```sh
docker compose up -d db
```

Set `DATABASE_URL=postgresql://formatready:YOUR_URL_ENCODED_PASSWORD@127.0.0.1:5433/formatready`, run `python manage.py migrate`, and restart web/worker processes. The compose file deliberately starts only the database. Port 5433 is bound to loopback; no existing PostgreSQL installation is changed.

## Isolated conversion and PDF

With Docker installed:

```sh
docker build -f Dockerfile.processor -t formatready-processor:local .
```

Set `DOCUMENT_SANDBOX=docker`, then restart the worker. Each job starts an ephemeral container with:

- no network;
- an unprivileged user, dropped capabilities and no-new-privileges;
- a read-only root filesystem and bounded temporary filesystem;
- one CPU, 768 MB memory and 96 PIDs;
- only that job's directory mounted, with no DB credentials or other documents;
- a total timeout, individual conversion/rasterization timeouts, and forced container cleanup.

The trusted worker runs on the host so bind-mount paths resolve correctly. Do not mount a Docker socket into the public web container. Docker management access is privileged: keep the worker service separate from the web service and limit host access.

If conversion or rasterization fails, Word remains available and PDF is disabled. The local development mode deliberately shows a **text-only structure preview**, clearly explaining that it is not a page-layout preview. No screenshots of invented document pages are substituted.

**Field updates:** this version inserts real Word TOC/PAGE fields and sets `updateFields`. It does not claim that all fields were refreshed by LibreOffice. In Word, select all with **Ctrl+A**, press **F9**, and choose **Update entire table**. On Mac use **Cmd+A**, then **Fn+F9**. Check header/footer fields separately. If an updated PDF is needed, save/export it from Word after updating the fields. A future automated update-and-save round trip must be regression-tested before enabling it.

Fonts installed in the conversion image may differ from those on a student's computer. The bundled Liberation/DejaVu fonts are available; proprietary fonts must be legally installed by the operator. Always inspect pagination on the deployment environment.

## Templates and pilot operation

1. Open `/admin/core/academictemplate/` to create a template. Set its institution, department, supported document types and version.
2. Attach the real source guideline, record source notes and enter requirements in `rules`. The current schema and a complete example are in `core/rules.py`.
3. Keep the template in **Draft** until reviewed. A non-sample template cannot be marked reviewed without an institution and attached guideline. Disable templates to remove them from selection.
4. Each order receives a JSON snapshot of the selected template version and a price snapshot. Later edits do not change existing results. Use a new version for a changed guideline.
5. Configure ETB pricing and the retention period in **Pilot settings**. To take real payments, turn demonstration mode off, enter your legitimate recipient/provider details, and explicitly enable payment submissions.
6. Independently check incoming transfers in your bank/provider before approval. A reference alone never unlocks downloads. Approval/rejection requires staff permission, a confirmation and a note.
7. Review `/staff/` for failures and manual-review requests. Unsupported structures are not silently flattened. Ask the student for an appropriate clean copy; the MVP does not provide an in-browser manual document editor.

A real order keeps its real/demo classification even if pilot settings change. The “Try a sample document” action always creates a demonstration order. Existing orders also keep their original expiry date.

## Retention and privacy

Files live under `private/` (or `PRIVATE_MEDIA_ROOT`), never in `static/`. There is no public media URL. Every original, final export and preview page is authorized by order ownership; final exports additionally require verified payment. Admin guideline downloads also require permission.

Run this **at least hourly**, using cron, a systemd timer or Windows Task Scheduler:

```sh
python manage.py purge_documents
```

Access to expired files stops immediately, even before cleanup runs. Deletion clears original/results/previews, cover details and inspection text. Minimal order and payment audit records remain. Configure backup deletion/retention separately: removing a live file does not automatically remove it from existing backups. See [production setup](docs/production.md).

## Verification

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 2
python manage.py collectstatic --noinput
```

The suite checks rich-content survival, DOCX reopening, rules, real TOC fields, original-file immutability, archive/path/entity limits, unsafe linked resources, tracked changes, conversion failure, heading demotion, private downloads, the payment gate/audit, retries/duplicate submissions, expiry, deletion races, CSRF and account flows. GitHub Actions runs the suite with PostgreSQL.

See [verification status and limitations](docs/verification.md) and [design QA](design-qa.md) for what was actually tested in this delivery. Generated PNG previews and DOCX output are not asserted to have pixel-identical pagination across Word/LibreOffice.

## Repository layout

```text
config/                 Django settings, URLs and WSGI
core/                   models, forms, views, admin and package formatter
core/migrations/        database migrations
core/management/        worker, demo seed and retention cleanup
templates/              server-rendered student and staff pages
frontend/               TypeScript browser source
api/                    TypeScript private file-access function
static/                 CSS, compiled browser JS, local fonts/icons and licenses
processor.py            credential-free document subprocess/container entry point
samples/                synthetic DOCX fixtures
scripts/make_samples.py reproducible fixture generator
Dockerfile.processor    isolated LibreOffice and PDF preview runtime
docs/                   operations and verification notes
qa/                     source design and synthetic browser evidence
```

The implementation uses the [Django deployment guidance](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/), [python-docx document API](https://python-docx.readthedocs.io/en/stable/), and the [Bootstrap Icons library](https://icons.getbootstrap.com/). Core formatting modifies OOXML package parts directly to retain relationships. Inter's license and Bootstrap Icons' license are included beside their assets.

## Template library

The library includes 30 general-purpose templates with Word starters, abbreviated filled examples and matching PDF previews. Version 1.1 adds editable institution cover pages and linked Word contents pages to every catalog download. Run `python manage.py seed_catalog` after migrations. See [template-library.md](docs/template-library.md) for maintenance and asset regeneration.

## Personal templates

Signed-in users can create up to 20 private templates at `/my-templates/`, including archived entries. Start from scratch or customize a public library entry. Save institution/cover defaults, a normalized PNG/JPEG logo, page size, body typography, spacing, margins, chapter breaks, cover fields and contents settings. Each template offers a Word starter and integrates with uploads. Edits preserve existing order snapshots.

Logos are limited to 2 MB and 16 megapixels on input, decoded with Pillow, stripped of metadata and normalized to a PNG up to 384 pixels and 96 KB. Authenticated owner-only endpoints serve logos and starters with private/no-store caching. Personal entries are excluded from the public library. Saved templates persist separately from document expiry; document deletion removes the logo/defaults from that order snapshot. Migration 0005 must run before deploying this code against an existing database.
