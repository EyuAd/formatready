"""Exercise the cloud processor with a synthetic document and remove its data."""
import hashlib
import json
import os
import sys
import uuid
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / '.env.vercel.local')
load_dotenv(ROOT / '.env.deploy.local', override=True)
os.environ['DATABASE_URL'] = os.environ['DATABASE_URL_UNPOOLED']
os.environ['JOB_QUEUE'] = 'database'
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import AcademicTemplate, Order
from core.services import claim_job, process_order
from core.storage import write_private, read_private, erase_order

def main():
    user = User.objects.create_user(username='processor-qa-' + uuid.uuid4().hex[:12])
    order = None
    try:
        template = AcademicTemplate.objects.filter(is_sample=True).first()
        original = (ROOT / 'samples/formatready-demo.docx').read_bytes()
        order_id = uuid.uuid4()
        key = f'{order_id}/original.docx'
        write_private(key, original)
        order = Order.objects.create(id=order_id, user=user, template=template, template_snapshot=template.snapshot(),
            original_name='synthetic-qa.docx', original_path=key, original_sha256=hashlib.sha256(original).hexdigest(),
            price_etb=0, expires_at=timezone.now() + timedelta(hours=1))
        process_order(claim_job(order.pk, 'inspect'))
        order.refresh_from_db()
        assert order.status == 'headings', order.error_code
        print('Cloud inspection passed', flush=True)
        order.heading_map = {row['index']: str(row['level']) for row in order.inspection['headings']}
        order.cover_data = {'title': 'Hosted processor verification', 'student_name': 'Synthetic test'}
        order.status, order.phase = 'queued', 'format'
        order.save()
        process_order(claim_job(order.pk, 'format'))
        order.refresh_from_db()
        assert order.status == 'ready', order.error_code
        assert order.result['pdf_status'] == 'available', order.result['warnings']
        assert order.result.get('pages'), order.result
        output = read_private(order.result['directory'] + '/formatted.docx')
        pdf = read_private(order.result['directory'] + '/formatted.pdf')
        assert output[:4] == b'PK\x03\x04' and pdf.startswith(b'%PDF-')
        (ROOT / 'qa/cloud-preview.png').write_bytes(read_private(order.result['directory'] + '/' + order.result['pages'][0]))
        print(json.dumps({'format': 'passed', 'pdf': 'passed', 'preview_pages': len(order.result['pages']), 'word_bytes': len(output)}), flush=True)
    finally:
        if order:
            erase_order(order)
        user.delete()

if __name__ == '__main__':
    main()
