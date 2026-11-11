"""Render catalog files with render_docx.py in a LibreOffice/Poppler runtime."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--renderer', type=Path, required=True)
    parser.add_argument('--qa-directory', type=Path, required=True)
    args = parser.parse_args()
    manifest = {}
    for path in sorted((ROOT / 'static/catalog/v1').glob('*/*.docx')):
        output = args.qa_directory.resolve() / path.parent.name / path.stem
        subprocess.run([sys.executable, str(args.renderer.resolve()), str(path),
                        '--output_dir', str(output), '--dpi', '72', '--emit_pdf'], check=True)
        pages = list(output.glob('page-*.png'))
        if not pages:
            raise RuntimeError(f'No rendered pages for {path.name}')
        if len(pages) != (4 if path.stem == 'example' else 3):
            raise RuntimeError(f'{path.parent.name}/{path.stem}: unexpected pagination for cover, contents and body. '
                               'Review pagination and rebuild the TOC cache before publishing.')
        manifest[f'{path.parent.name}/{path.stem}'] = len(pages)
        if path.stem == 'example':
            (path.parent / 'example.pdf').write_bytes((output / 'example.pdf').read_bytes())
            with Image.open(output / 'page-1.png') as image:
                image.convert('RGB').save(path.parent / 'preview.jpg', quality=90)
    (args.qa_directory / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
