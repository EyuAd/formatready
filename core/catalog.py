"""Versioned, original general-purpose templates; no institutional endorsements."""
import json
from functools import lru_cache
from pathlib import Path

CATALOG_VERSION = '1.1'


@lru_cache(maxsize=1)
def entries():
    return json.loads(Path(__file__).with_name('template_catalog.json').read_text(encoding='utf-8'))


def entry_for(key):
    return next((entry for entry in entries() if entry['key'] == key), None)


def assets_for(template):
    entry = entry_for(template.catalog_key)
    # Edited formatting rules must not silently retain an outdated preview.
    if not entry or not template.is_general or template.version != CATALOG_VERSION or template.rules != entry['rules']:
        return None
    root = f"catalog/v1/{entry['key']}/"
    return {name: root + filename for name, filename in {
        'starter': 'starter.docx', 'example': 'example.docx',
        'pdf': 'example.pdf', 'preview': 'preview.jpg',
    }.items()}
