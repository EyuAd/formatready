# Single-host pilot deployment

The deployed Vercel setup is documented in [Vercel operation](vercel.md). This document describes the alternative Docker deployment on one Linux host.

Use one small Linux host initially: Django web process, PostgreSQL, a separate trusted queue worker, and isolated short-lived processing containers. This keeps operations small while maintaining a boundary around untrusted Office conversion. Hosting resources must accommodate the web app, database and 768 MB processing container; measure with real pilot documents before choosing capacity.

## Required setup before real users

1. Install Python, PostgreSQL and Docker from official sources; build the processor image. Keep OS, Django, lxml, LibreOffice and container images patched.
2. Create a dedicated database and restricted DB user; set `DATABASE_URL`. Do not expose PostgreSQL to the public internet. Back up the database and test restoring it.
3. Set `DEBUG=0`, a random `SECRET_KEY`, exact `ALLOWED_HOSTS`, the HTTPS `CSRF_TRUSTED_ORIGINS`, `DOCUMENT_SANDBOX=docker`, and a private storage directory outside the web root. Keep `.env` outside source control.
4. Run `migrate`, `seed_demo`, `collectstatic` and `createsuperuser`. Run `python manage.py check --deploy` with the production environment. No default administrative password ships.
5. Serve WSGI with Gunicorn behind an HTTPS reverse proxy. Limit request bodies to 21 MB, constrain request timeouts, and add proxy rate/concurrency limits. Pass trusted forwarded HTTPS information only from your proxy; do not trust headers from arbitrary clients. Outside Vercel, set `SECURE_PROXY_SSL_HEADER` only when your proxy strips incoming forwarded headers and supplies its own.
6. Run `manage.py runworker` under a service supervisor, using the same DB/private directory. A worker claim is atomic; begin with one worker to keep conversion costs bounded. Give the web process no Docker socket access. Docker control by the trusted worker is a host-level privilege; protect that service and account.
7. Schedule `purge_documents` hourly. Monitor worker liveness, disk space, queue age, failure counts and backup health without logging document contents. Retry job failures from the student flow; stale processing leases are recovered when the worker resumes.
8. Configure real payment instructions and pricing in the admin; keep demonstration mode on until bank details and payment operations have been verified. Define refund and support procedures before taking money. Do not approve payments from references alone.
9. Supply and review real institutional guidelines. The sample template is not official. Test each template with representative department documents, including its fonts, cover ordering, figures, equations, sections and footnotes.
10. Run the acceptance test with the actual processor image and fonts. Confirm that DOCX opens in supported Word versions, PDF generation succeeds and page previews match the exported PDF. This machine did not have Docker/LibreOffice, so those successful conversion paths need deployment verification.

## Service examples

Run from the installed project root using an activated virtual environment:

```sh
gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 2 --timeout 40
python manage.py runworker
```

Use systemd (or your hosting platform's supervisor) to restart both processes on failure. For an hourly cleanup timer, execute the absolute virtualenv Python and absolute `manage.py` path from the project directory. Keep environment secrets in a service environment file with owner-only permissions, not command-line arguments or logs.

The supplied web Dockerfile is optional. If you use it, run the web container with a persistent private-data mount and the same storage visible to the host worker. Its port must remain behind the HTTPS proxy. Do not put the PostgreSQL data directory, `.env`, uploads or Docker socket inside a source archive.

## Retention and service limitations

- Live files expire per order. Backups need their own documented expiry and deletion process.
- Payment audit records and minimal order metadata remain after document deletion. Account removal is an administrative task; define a request channel and retention policy for payment records appropriate to your operation.
- Basic database-backed peer throttling is included. Add shared reverse-proxy limits for public traffic. Trusted proxy handling needs deployment-specific configuration.
- There is no email verification, self-service password reset, automatic bank integration, antivirus service, refund automation or automatic support messaging in this pilot. Admin-assisted account recovery must verify the student's identity through a suitable support process.
- The queued worker uses polling and bounded subprocesses, not Redis/Celery. Keep the initial deployment on one host with shared private storage. A multi-host deployment needs deliberate storage/queue changes.
- Production requires Docker or Vercel Sandbox isolation. Local mode is suitable only for trusted synthetic development files.
- A scheduled purge job is necessary; the web app does not silently install a system scheduler.
- This is pilot software. Independent security review and representative Word/LibreOffice acceptance checks are required before describing it as production hardened.
