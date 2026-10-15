# Vercel deployment assessment

Status: feasible with application changes; **not deployed or Vercel-tested**. This assessment does not turn the existing repository into a working Vercel deployment.

## Proposed deployment

| Component | Proposed home | Work still required |
| --- | --- | --- |
| Django pages, accounts, admin and order API | Vercel Python/Django | Production settings, trusted proxy handling, environment configuration and deployment checks |
| Accounts, orders, job leases and audit records | Managed PostgreSQL | Provision database, preserve provider TLS options in `DATABASE_URL`, configure connection limits and run migrations separately from builds |
| Original documents, results, previews and source guidelines | Private object storage | Replace local-path storage with an object-storage adapter throughout uploads, worker, downloads and deletion |
| Formatting and LibreOffice conversion | Isolated processing runtime | Adapt the runner for Vercel Sandbox with durable job dispatch, or retain the existing Docker worker on a separate host |
| Retention cleanup | Scheduled job | Delete private objects and metadata safely; verify deletion races and expired access |

Vercel supports Django directly, including WSGI entrypoints and automatic static collection. This app already exposes `config.wsgi:application` and defines `STATIC_ROOT`. The UI does not need to be rewritten in Next.js. See [Vercel's Django guide](https://vercel.com/docs/frameworks/full-stack/django).

Vercel now documents [Daemons for background workers](https://vercel.com/backends) and [isolated Sandboxes](https://vercel.com/docs/sandbox). An all-Vercel compute arrangement is a candidate, subject to account availability, pricing and a verified processing implementation. These services are not configured in this repository. The current `docker run` launcher assumes a local Docker daemon and a shared private directory; importing the repository will not migrate it automatically.

## Uploads and downloads

The app accepts documents up to 20 MB. Vercel Functions currently impose a [4.5 MB request and response payload limit](https://vercel.com/docs/functions/limitations). Upload bytes must therefore go directly from the authenticated browser to private object storage through short-lived, restricted authorization. The web app should verify the uploaded object's ownership, key, size and completion before queueing it. Client-supplied paths or completion claims must not authorize another user's document.

[Vercel Blob private storage](https://vercel.com/docs/vercel-blob/private-storage) and [direct client uploads](https://vercel.com/docs/vercel-blob/client-upload) are possible building blocks. An S3-compatible private store with scoped signed operations is another implementation option. Select and test one provider before writing the adapter.

Downloads must keep the existing ownership, expiry and verified-payment checks. Their delivery path must also handle files larger than 4.5 MB, for example a provider-supported short-lived authorized download or a separately verified streaming route. Never make student files public to work around delivery limits.

Vercel Functions provide a [read-only application filesystem with temporary scratch space](https://vercel.com/docs/functions/runtimes). SQLite, `private/`, and local work folders cannot be the durable source of truth for a scaled deployment. `/tmp` is suitable only for disposable per-job scratch files.

## Migration sequence

1. Connect the Vercel account and inspect the available team, project, plan and runtime capabilities. Select storage, database and processing services with their costs visible before provisioning paid resources.
2. Add private object storage, authenticated direct uploads, authorized download delivery and object deletion. Preserve the existing local backend for development.
3. Adapt worker input/output staging to the same storage. For Vercel Sandbox, preserve credential isolation, network restrictions during document parsing, resource limits, timeout cleanup and job leases. Install and test LibreOffice, Poppler and the required fonts in the isolated runtime. Do not launch untrusted conversion inside the web process.
4. Configure `DEBUG=0`, a unique `SECRET_KEY`, exact allowed hosts and CSRF origins, TLS PostgreSQL connections, and trusted HTTPS proxy handling. Keep preview and production databases/storage separate. Preserve the production sandbox requirement when adding the new runner.
5. Configure durable job execution and retention cleanup; verify interruption recovery. Run database migrations once as a release operation, not during each request or parallel preview build.
6. Deploy a preview and test registration, a document larger than 4.5 MB, rich-content preservation, preview pages, DOCX/PDF downloads, payment gating, cross-user denial, retries and deletion. Check successful LibreOffice conversion in the hosted environment.
7. Promote the verified deployment. Keep payment demonstration mode enabled until actual payment instructions and operations are configured.

## Connection and verification status

At the time of this assessment, the Vercel integration is available but has not been confirmed installed and connected. No Vercel project, paid resource, database or storage bucket has been created for this app, and no public deployment URL has been verified.

The existing local and PostgreSQL CI results remain applicable to the existing app only. They do not validate the proposed storage or processing migration. `.vercel/` and local environment files are excluded from Git; set deployment secrets through the hosting provider, never in committed source.
