# Verification record

## Figma and TypeScript update — 21 October 2026

The Figma interface replaces the former workspace. Browser and file-access source is TypeScript; static/app.js is compiled by npm run build. Strict build and both signed-grant tests pass. The 25 existing Django tests and six new workspace permission/filter/settings tests pass. Hosted sample and 5.3 MB direct uploads pass processing, PDF/page generation, and download gates. The in-app browser exercised the TypeScript upload, heading/cover flow, actual page preview, page switching/zoom, demonstration approval, and 390 px responsive navigation. See design-qa.md for current comparison evidence. The historical release record below describes the superseded interface.

Date: 16 October 2026. Local environment: Windows, Python 3.11, Django 5.2.18, SQLite. The app was opened and exercised in the Codex in-app browser.

## Verified locally

- **25 automated tests pass.** These cover the complete upload/inspect/heading-confirmation/format/payment/download flow and negative cases. `manage.py check` reports no issues; `makemigrations --check --dry-run` reports no missing migrations; static collection succeeds.
- **PostgreSQL CI also passed:** [GitHub Actions run 38789619733](https://github.com/EyuAd/formatready/actions/runs/38789619733), using PostgreSQL 16 and Python 3.12 for commit `88735c56c3518050fffadf61beb85d9c917bb6bb`. This includes checks, migration consistency, the test suite and static collection. This records the earlier local release; the Vercel changes add cloud-specific coverage.
- The fixture contains styled and unstyled headings, a table, embedded PNG, hyperlink, caption, equation, citation field, footnote, reference list and two source sections.
- The output reopens with `python-docx`. Original text/table content, media bytes, note parts and equation content survive. Formatting rules and true Word TOC/PAGE fields are present. The original upload's SHA-256 is unchanged.
- In the browser: sign-in → template rule view → sample upload → queue/inspection → four detected headings → cover details → formatting → actual structural preview → demo reference submission → pending state → separate staff approval with audit note → student order history → unlocked Word download.
- The Word file actually downloaded through the browser has exactly the SHA-256 recorded for the processed DOCX; it reopens with one table, one image and three sections (the extra section is the new preliminary material).
- Direct downloads are rejected before payment approval and for another user. A repeated transfer submission does not approve payment. Repeated approval does not duplicate the paid audit event.
- Duplicate upload keys and queue claims, worker failure/retry, expiry, deletion during a worker attempt, CSRF, private guideline access, malicious archive paths/entities, dangerous external resources/fields, and tracked changes have automated coverage.
- A simulated converter failure keeps the DOCX but sets PDF status to failed. In local mode, PDF/page rendering is unavailable and the UI discloses that fact.
- Desktop (1440 × 1024), tablet (768 × 1024), and mobile (390 × 844) layouts were inspected. Mobile header crowding was fixed and re-captured; document width equals viewport width. Final browser console check found no application warnings/errors.

Evidence: `qa/desktop-final.jpg`, `qa/mobile-final.jpg`, `qa/tablet.jpg`, `qa/review.jpg`, `qa/payment-pending.jpg`, `qa/admin-approved.jpg`, `qa/downloads.jpg`, and the comparison captures listed in `design-qa.md`. All evidence uses synthetic demonstration data. Local test accounts/database/documents are excluded from Git.

## Verified on Vercel

Production URL: https://formatready.vercel.app. Application release: `b5fa4998adcde180f5a29cbb7b6451f2bbb641ad`; [PostgreSQL/Python 3.12 CI passed](https://github.com/EyuAd/formatready/actions/runs/38859515765), including all 25 Django tests and both Node grant tests.

- The production acceptance test passed signup, queue inspection, heading confirmation, actual formatting, PNG preview, unpaid/anonymous download guards, administrator login, synthetic payment submission and approval, signed DOCX/PDF delivery, and deletion. No money was transferred.
- Downloaded production outputs were 40,245-byte DOCX and 52,763-byte PDF with valid file signatures. Deletion made the original download return 404.
- The public homepage was inspected in the browser; evidence is `qa/live-homepage.png`.

- Preview upload, private queue delivery, isolated inspection, heading confirmation, formatting and PDF page preview passed against the hosted application.
- A 5,333,629-byte synthetic DOCX uploaded directly to private Blob in the browser, exceeding the Function request-body limit. Finalization created the owned document successfully.
- The isolated cloud processor produced an actual DOCX, PDF and five page images with outbound networking denied. Its outputs were cleaned up after the standalone processor check.
- Hosted unauthenticated and unpaid download gates returned the expected redirect and 403 responses.
- Two Node tests verify valid upload grants and rejection of tampered, expired, oversized and invalid-path grants.
- Cloud-specific Django coverage includes owner-bound upload intents, repeated finalization, expired or incomplete uploads, protected retention, and async queue delivery with duplicate suppression.
- Queue testing exposed Django ORM access from an async callback; the subscriber now moves synchronous database and SDK work to a worker thread.

## Not exercised

- The alternative local Docker processor. LibreOffice conversion and Poppler previews were verified in Vercel Sandbox instead.
- Native Microsoft Word visual/pagination verification. Reopening and OOXML/content assertions pass, but they are not a substitute for opening representative output in the Word versions used by students.

## Explicit limits

- **No claim of refreshed TOC page numbers.** Word fields are real and marked for update. The app gives field-update instructions; `fields_updated` remains false. The converter exports the same DOCX; it does not secretly replace the downloadable DOCX with a re-saved file.
- Without conversion, the structural preview omits image rendering, footnote layout and equation rendering, and does not simulate page pagination. These contents remain in the exported Word package.
- Existing footers are preserved and receive a PAGE field when needed. Complex first/even/odd footer layouts, custom numbering, existing cover pages/contents and complicated section transitions still need human review.
- The engine styles top-level body paragraphs. It retains table content and complex objects; it does not normalize every property of every text box, table cell, caption or equation. Explicit manual-review blocks protect tracked changes, content controls, embedded objects, imported HTML, signatures and unsafe external dependencies.
- No official institution-specific templates are shipped. Administrators must supply and review actual guidelines.
- Real payments require the operator's legitimate recipient instructions and independent verification. Demonstration orders never represent real money.
- Email verification, password-reset email, automated refunds, bank callbacks and full manual editing are not included.

These limits are deliberately visible in the app or operations documentation. They are not represented as verified production behavior.

## General-purpose template library — 21 October 2026

- Added 30 original catalog entries across eight categories, with 60 editable Word files, 30 matching PDF previews and 30 first-page thumbnails. All examples are abbreviated and synthetic.
- Rendered every Word file using the standard document renderer with LibreOffice and Poppler. Reviewed all pages and corrected title borders, typography and pagination. Final starter and example files each occupy one page; they illustrate structure rather than full submissions. Native Microsoft Word pagination remains unverified.
- Search, combined filters, invalid pages, pagination, draft visibility, institutional validation, idempotent seeding, edited-rule preview suppression and selected-template labels are covered by six new tests. The complete Django suite passes 37 tests; both TypeScript grant tests and the TypeScript build pass.
- A hosted Laboratory report order passed queue delivery, heading confirmation, formatting and PNG/PDF preview generation. Unpaid downloads returned 403 and anonymous access required sign-in.
- Preview database migration and seeding succeeded. Production schema migration is additive; catalog rows are published after the code and assets deploy.
- The library is maintained through the existing Django administration. Seeding preserves administrator edits and disabled records. Student upload/result privacy is unchanged.

### Production release checks — 22 October 2026

- Published all 30 general-purpose records after the production code/assets were ready. The existing demonstration template remains available separately (31 total entries).
- Verified SHA-256 equality for all 120 public production catalog files against the inspected local files.
- Completed a production Laboratory report order through queue processing, heading review, DOCX/PDF preview, unpaid/anonymous access denial, demonstration payment approval, signed Word/PDF downloads and deletion. No real payment was made.
- In-app browser checks passed at desktop width 1440 and mobile width 390 with no horizontal overflow. Search/combined filters, detail navigation, template preselection and TypeScript label changes work. All nine visible gallery thumbnails loaded. A mobile preview-icon sizing issue was corrected and rechecked at 18 by 18 pixels. No browser errors or warnings were reported.
- Native browser download-event observation timed out; inbound file delivery was instead confirmed by the production HTTP checks above.
- Evidence: `qa/catalog-desktop.jpg`, `qa/catalog-mobile.jpg`, `qa/catalog-detail-desktop.jpg` and `qa/catalog-detail-mobile.jpg`.


## Institution covers and contents — 28 October 2026

- Catalog version 1.1 adds editable institution, school/faculty, department, programme, title, student name, registration number, supervisor and submission date to all 30 starters and examples. Examples use a fictional institution and people.
- Each of the 60 DOCX files has a separate cover, a linked Word TOC field with a populated cache, and an abbreviated body. Preliminary numbering is Roman; the body restarts at 1. Users must update the entire TOC after editing in Word.
- Rendered all 60 final documents with the standard document renderer in the existing isolated LibreOffice/Poppler snapshot. Retrieved the exact emitted PDFs, rasterized them locally with PDFium and reviewed all 180 pages. A final correction to OOXML bookmark ordering produced zero changed page images across all 180 pages.
- Regenerated the 30 PDF previews and proportional cover thumbnails. Each preview contains three pages, with all body headings listed in the contents. The regeneration script rejects a different page count until the contents cache is reviewed.
- All 39 Django tests pass, including catalog asset structure, institution fields, required institution validation, internal contents links and an upgrade that preserves administrator edits and disabled status. Historical order snapshots are unchanged. Migration checks and Git whitespace checks pass.
- Native Microsoft Word pagination remains unverified; Word fields can be refreshed using Update Field, then Update entire table.

## Personal template builder — 31 October 2026

- Added private templates with institution/cover defaults, PNG/JPEG logos, configurable body/page settings, chapter breaks and cover/contents controls. Public-library cloning and owner-only Word starters use the same document formatter as orders.
- The full 48-test Django suite passed. After adding snapshot erasure, all 12 relevant personal-template, retention and deletion-race tests passed. Strict TypeScript compilation and both file-grant tests passed. Migration and system checks passed.
- Rendered an actual synthetic personal starter with the standard renderer in the isolated LibreOffice/Poppler environment. Retrieved the exact emitted PDF, rasterized it with PDFium and inspected all three pages. Confirmed transparent logo proportions, black headings, separate cover/contents and one compact body page.
- Personal Word starters contain a real TOC field with update instructions. Refresh the entire table in Word after editing; the builder preview is approximate. Native Word pagination remains unverified.
- Saved template settings/logos persist independently from order expiry. Erasing an order clears its copied cover defaults/logo while retaining the reusable template. Owner-only image/download endpoints and upload selection are covered by access tests.

### Personal template production checks

- Production migration 0005 applied before the new code deployed. Added Pillow to both dependency manifests after the first hosted logo save revealed that Vercel uses pyproject.toml. The corrected release passed all 49 Django tests on PostgreSQL in GitHub Actions, TypeScript compilation and both signed-file tests.
- Live synthetic checks passed private template creation, normalized owner-only logo delivery, anonymous logo denial, public-library exclusion and a downloadable Word starter. A document using that template completed hosted inspection, heading review, formatting and PNG/PDF preview. Unpaid and anonymous downloads were blocked; demonstration approval unlocked signed Word/PDF downloads. The exported DOCX includes the institution logo and details. Document deletion and subsequent download denial passed. No real payment was made.
- In-app browser checks passed institution/title updates and local PNG selection with a visible logo preview. Desktop and 390-pixel mobile layouts were inspected; the mobile page had no horizontal overflow. Temporary viewport overrides and form values were cleared. Evidence: qa/personal-builder-desktop.png and qa/personal-builder-mobile.png.
