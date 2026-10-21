# Template library

The first catalog contains 30 original general-purpose layouts in eight categories. Each includes an editable DOCX outline, an abbreviated filled DOCX example, a PDF rendered from that example, and a first-page thumbnail. All example scenarios and data are fictional. No institution or publisher has endorsed these templates; citation-style conversion is not included.

`core/template_catalog.json` is the versioned source for names, sections, example text and formatting rules. The catalog uses the same rule validator and formatting engine as student orders. The title block retains semantic Word Title/Subtitle styles. These compact layouts do not add a separate cover or table of contents. Students can include those in their own document or select a separately reviewed institutional template.

## Install and maintain

Run `python manage.py migrate`, then `python manage.py seed_catalog`. The seed command is transactional and idempotent: it adds missing catalog keys and preserves existing administrator edits, including disabled status. It does not replace historical order snapshots. `seed_demo` remains independent.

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

Review every generated page before committing `static/catalog/v1/`. The QA directory is temporary and must stay outside tracked static assets. Synthetic catalog files are intentionally public; student uploads and order results remain private.

Run `python manage.py test` and `npm run build`. Hosted acceptance can exercise a specific template with `python scripts/verify_hosted.py --url PREVIEW_URL --template-name "Laboratory report"`.
