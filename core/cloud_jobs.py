"""Each document runs in a credential-free, network-denied disposable VM."""
import hashlib
import json
import logging
import re
from django.conf import settings
from django.utils import timezone
from .models import Order
from .storage import read_private, write_private, delete_prefix

logger = logging.getLogger(__name__)

def process_cloud_order(order):
    from vercel.sandbox import NetworkPolicy, SandboxResources, SnapshotSource
    from vercel.sandbox.sync import create_sandbox
    token = order.lease_token
    directory = f'{order.id}/work-{token}'
    keep = False
    try:
        original = read_private(order.original_path)
        if hashlib.sha256(original).hexdigest() != order.original_sha256:
            raise ValueError('Original integrity mismatch')
        payload = {'phase': order.phase, 'rules': order.template_snapshot['rules'],
                   'headings': order.heading_map, 'cover': order.cover_data,
                   'logo_png': order.template_snapshot.get('logo_png', '')}
        with create_sandbox(source=SnapshotSource(snapshot_id=settings.SANDBOX_SNAPSHOT_ID),
                            resources=SandboxResources(vcpus=1), region='fra1',
                            network_policy=NetworkPolicy.deny_all(), persistent=False,
                            execution_time_limit=settings.JOB_TIMEOUT + 60) as box:
            root = '/vercel/sandbox/app'
            work = root + '/work'
            box.fs.mkdir(root + '/core')
            box.fs.mkdir(work)
            for filename in ('processor.py', 'core/engine.py', 'core/__init__.py'):
                box.fs.write_bytes(root + '/' + filename, (settings.BASE_DIR / filename).read_bytes())
            box.fs.write_bytes(work + '/input.docx', original)
            box.fs.write_text(work + '/request.json', json.dumps(payload, ensure_ascii=False))
            box.run_process('/vercel/sandbox/processor-venv/bin/python', [root + '/processor.py', work],
                            cwd=root, env={'FORMATREADY_ISOLATED': '1'}, kill_after=settings.JOB_TIMEOUT,
                            check=True, capture_output=True)
            response = json.loads(box.fs.read_text(work + '/response.json'))
            updates = {'lease_token': None, 'attempt': order.attempt + 1, 'updated_at': timezone.now()}
            if not response['ok']:
                updates.update(status='failed', error_code=response['code'], error_message=response['error'])
            elif order.phase == 'inspect':
                updates.update(inspection=response['inspection'],
                               status='manual_review' if response['inspection']['blocked'] else 'headings',
                               error_code='', error_message='')
            else:
                result = response['result']
                files = [('formatted.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')]
                if result.get('pdf_status') == 'available':
                    files.append(('formatted.pdf', 'application/pdf'))
                for page in result.get('pages', []):
                    if not re.fullmatch(r'page-[0-9]+\.png', page):
                        raise ValueError('Invalid preview filename')
                    files.append((page, 'image/png'))
                # Check before publishing and compare-and-swap again after upload.
                if not Order.objects.filter(pk=order.pk, status='processing', lease_token=token,
                                            expires_at__gt=timezone.now()).exists():
                    return
                for filename, content_type in files:
                    data = box.fs.read_bytes(work + '/' + filename)
                    if len(data) > 64 * 1024 * 1024:
                        raise ValueError('Output exceeds limit')
                    write_private(directory + '/' + filename, data, content_type)
                result['directory'] = directory
                updates.update(result=result, status='ready', error_code='', error_message='')
            applied = Order.objects.filter(pk=order.pk, status='processing', lease_token=token,
                                           expires_at__gt=timezone.now()).update(**updates)
            keep = bool(applied and updates['status'] == 'ready')
    except Exception as exc:
        # SDK exceptions can contain signed URLs. Log only the type and public order reference.
        logger.error('Cloud processing failed for %s: %s', order.reference, type(exc).__name__)
        Order.objects.filter(pk=order.pk, status='processing', lease_token=token).update(
            status='failed', lease_token=None, error_code='processing_unavailable',
            error_message='Processing could not finish. Your original is safe. Retry, or request manual review.',
            attempt=order.attempt + 1)
        # The queue runtime logs raised exceptions. Do not expose SDK messages,
        # which may include signed URLs, outside this boundary.
        raise RuntimeError('Cloud processor failed') from None
    finally:
        if not keep:
            delete_prefix(directory + '/')
