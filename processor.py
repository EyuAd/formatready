"""Credential-free child process. Production runs this in a networkless container."""
import json
import base64
import os
import shutil
import subprocess
import sys
from pathlib import Path
from core.engine import DocumentError, inspect, format_document

def run(job_dir):
    config = json.loads((job_dir / 'request.json').read_text(encoding='utf-8'))
    try:
        if config['phase'] == 'inspect':
            result = {'ok': True, 'inspection': inspect(job_dir / 'input.docx')}
        else:
            result = {'ok': True, 'result': format_document(job_dir / 'input.docx', job_dir / 'formatted.docx',
                config['rules'], config['headings'], config['cover'],
                logo=base64.b64decode(config.get('logo_png', ''), validate=True))}
            # Local mode never starts an Office converter. Docker enforces no network,
            # read-only root, bounded CPU/RAM/PIDs, and a disposable unprivileged user.
            converter = shutil.which('libreoffice') if os.getenv('FORMATREADY_ISOLATED') == '1' else None
            if converter:
                try:
                    subprocess.run([converter, '-env:UserInstallation=file:///tmp/lo-profile', '--headless', '--convert-to',
                        'pdf:writer_pdf_Export', '--outdir', str(job_dir), str(job_dir / 'formatted.docx')],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=65, check=True)
                    pdf = job_dir / 'formatted.pdf'
                    if not pdf.exists() or not pdf.read_bytes().startswith(b'%PDF-'):
                        raise RuntimeError('No PDF')
                    result['result']['pdf_status'] = 'available'
                    # Rasterize the same PDF that is offered as the optional export.
                    subprocess.run(['pdftoppm', '-png', '-scale-to', '1200', '-f', '1', '-l', '8', str(pdf), str(job_dir / 'page')],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25, check=True)
                    pages = sorted(p.name for p in job_dir.glob('page-*.png'))
                    result['result'].update(preview_kind='pages', pages=pages)
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    result['result']['pdf_status'] = 'failed'
                    result['result']['warnings'].append('PDF conversion or page preview failed. Word export is available; no PDF export is offered.')
            else:
                result['result']['warnings'].append('Page-layout preview and PDF export are unavailable in this environment. The preview below is the text structure from your processed Word file.')
    except DocumentError as exc:
        result = {'ok': False, 'error': str(exc), 'code': 'document_not_supported'}
    except Exception:
        result = {'ok': False, 'error': 'The document could not be processed. Your original file is unchanged. Retry or request manual review.', 'code': 'processing_error'}
    (job_dir / 'response.json').write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')

if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
