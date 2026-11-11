# Template library

The first catalog contains 30 original general-purpose layouts in eight categories. Each includes an editable DOCX outline, a short worked DOCX example, a PDF rendered from that example, and a first-page thumbnail. All example scenarios and data are fictional. No institution or publisher has endorsed these templates; citation-style conversion is not included.

`core/template_catalog.json` is the versioned source for names, sections, example text and formatting rules. The catalog uses the same rule validator and formatting engine as student orders. The title block retains semantic Word Title/Subtitle styles. Version 1.1 includes a separate institution cover and a linked Word table-of-contents field. Covers provide institution, school/faculty, department, programme/course, title, author, registration number, supervisor and submission date. Starters use editable placeholders; examples use an explicitly fictional institution and people. The contents cache links to the abbreviated body headings, whose numbering starts at 1 after the preliminary section. After editing in Word, right-click the contents and choose Update Field, then Update entire table.

## Install and maintain

Run `python manage.py migrate`, then `python manage.py seed_catalog`. The seed command is transactional and idempotent: it adds missing catalog keys and preserves existing administrator edits, including disabled status. Migration 0004 upgrades only unchanged version 1.0 catalog rules to 1.1, preserving descriptions, availability and any administrator-modified rules. It does not replace historical order snapshots. `seed_demo` remains independent.

Administrators can edit descriptions, availability and formatting rules. Bundled downloads are hidden if the catalog version or rules differ from the bundled source, so a changed template cannot present a stale example. Publish a new catalog version with regenerated files for substantive layout changes. Private institution guidelines retain their existing access controls and validation requirements.

Search covers name, description, document types, institution and department. Filters combine document category, institution, department and A4/Letter size. Pagination shows nine cards per page. Institutional and department choices appear only when corresponding records exist.

## Regenerate assets

Use the document-authoring runtime with python-docx and lxml:

```text
python scripts/build_catalog_documents.py
```

Then, in a runtime with LibreOffice, Poppler, Pillow and pdf2image, use the standard document renderer:

```text
python scripts/render_catalog_documents.py --renderer /path/to/render_docx.py --qa-directory /path/to/qa-output
```

The renderer requires three pages per starter and four per example: cover, contents with usage guidance, and one or two body pages. Examples start their fourth section on the second body page; the linked contents cache reflects that split. Expanded topic-specific context is authored in `scripts/catalog_example_context.py`. Refresh the TOC cache and review numbering whenever pagination changes. Review every generated page before committing `static/catalog/v1/`. The QA directory is temporary and must stay outside tracked static assets. Synthetic catalog files are intentionally public; student uploads and order results remain private.

Run `python manage.py test` and `npm run build`. Hosted acceptance can exercise a specific template with `python scripts/verify_hosted.py --url PREVIEW_URL --template-name "Laboratory report"`.
