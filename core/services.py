import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import uuid
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import Order, PaymentAudit, AccessAttempt
from .storage import private_path

def rate_allowed(request, purpose, limit=12, seconds=600):
    # Store only a keyed hash of the peer address, not the address or submitted data.
    peer = request.META.get('REMOTE_ADDR', 'unknown')
    key = hashlib.sha256((settings.SECRET_KEY + purpose + peer).encode()).hexdigest()
    now = timezone.now()
    with transaction.atomic():
        attempt, _ = AccessAttempt.objects.select_for_update().get_or_create(key=key, defaults={'window_start':now})
        if attempt.window_start < now - timedelta(seconds=seconds):
            attempt.count, attempt.window_start = 0, now
        attempt.count += 1
        attempt.save()
        return attempt.count <= limit

def set_payment(order_id, actor, status, note):
    if not actor.is_staff or not actor.has_perm('core.change_order'):
        raise PermissionError('Staff permission required')
    if status not in ('paid','rejected') or not note.strip():
        raise ValueError('Choose a decision and record independent verification details.')
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.status != 'ready' or order.expires_at <= timezone.now():
            raise ValueError('Only completed, unexpired orders can be verified.')
        if order.payment_status == status:
            return order
        previous = order.payment_status
        order.payment_status = status
        order.payment_note = note[:240]
        order.save(update_fields=['payment_status','payment_note','updated_at'])
        PaymentAudit.objects.create(order=order, actor=actor, previous_status=previous, new_status=status, note=note[:240])
        return order

def claim_job(order_id=None, phase=None):
    now = timezone.now()
    Order.objects.filter(status='processing', started_at__lt=now-timedelta(seconds=settings.JOB_TIMEOUT + 90)).update(
        status='failed', lease_token=None, error_code='worker_interrupted', error_message='Processing was interrupted. Please retry.')
    # Compare-and-swap works on SQLite and PostgreSQL and prevents double claims.
    queued = Order.objects.filter(status='queued', expires_at__gt=now)
    if order_id is not None:
        queued = queued.filter(pk=order_id, phase=phase)
    for order_id in queued.order_by('created_at').values_list('pk', flat=True)[:10]:
        token = uuid.uuid4()
        if Order.objects.filter(pk=order_id, status='queued').update(status='processing', lease_token=token, started_at=now):
            return Order.objects.get(pk=order_id)
    return None

def process_order(order):
    if settings.DOCUMENT_SANDBOX == 'vercel':
        from .cloud_jobs import process_cloud_order
        return process_cloud_order(order)
    token = order.lease_token
    work = private_path(f'{order.id}/work-{token}')
    response = None
    container_name = 'formatready-' + token.hex
    try:
        work.mkdir(parents=True, exist_ok=True)
        source = private_path(order.original_path)
        if hashlib.sha256(source.read_bytes()).hexdigest() != order.original_sha256:
            raise RuntimeError('Source integrity mismatch')
        shutil.copyfile(source, work/'input.docx')
        payload = {'phase':order.phase, 'rules':order.template_snapshot['rules'], 'headings':order.heading_map, 'cover':order.cover_data,
                   'logo_png': order.template_snapshot.get('logo_png', '')}
        (work/'request.json').write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        if settings.DOCUMENT_SANDBOX == 'docker':
            # Work directory contains only this order, never the DB, credentials or other uploads.
            cmd = ['docker','run','--rm','--name',container_name,'--network','none','--read-only','--cap-drop','ALL',
                   '--security-opt','no-new-privileges','--memory','768m','--cpus','1','--pids-limit','96',
                   '--tmpfs','/tmp:rw,noexec,nosuid,size=192m','--mount',f'type=bind,source={work},target=/work',
                   settings.DOCUMENT_IMAGE, '/work']
            if os.name != 'nt':
                # Run as the worker's uid so per-job mounted files remain readable.
                cmd[2:2] = ['--user', f'{os.getuid()}:{os.getgid()}']
            env = {'PATH':os.environ.get('PATH',''), 'SYSTEMROOT':os.environ.get('SYSTEMROOT',''), 'HOME':os.environ.get('HOME','')}
        else:
            if not settings.DEBUG:
                raise RuntimeError('Isolation required')
            cmd = [sys.executable, str(settings.BASE_DIR/'processor.py'), str(work)]
            env = {'PATH':os.environ.get('PATH',''), 'SYSTEMROOT':os.environ.get('SYSTEMROOT',''), 'PYTHONUTF8':'1'}
        subprocess.run(cmd, cwd=settings.BASE_DIR, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=settings.JOB_TIMEOUT, check=True)
        response = json.loads((work/'response.json').read_text(encoding='utf-8'))
        updates = {'lease_token':None, 'attempt':order.attempt+1, 'updated_at':timezone.now()}
        if not response['ok']:
            updates.update(status='failed', error_code=response['code'], error_message=response['error'])
        elif order.phase == 'inspect':
            updates.update(inspection=response['inspection'], status='manual_review' if response['inspection']['blocked'] else 'headings', error_code='', error_message='')
        else:
            result = response['result']
            result['directory'] = str(work.relative_to(settings.MEDIA_ROOT)).replace('\\','/')
            updates.update(result=result, status='ready', error_code='', error_message='')
        applied = Order.objects.filter(pk=order.pk, status='processing', lease_token=token).update(**updates)
        if not applied or order.phase == 'inspect' or not response['ok']:
            shutil.rmtree(work, ignore_errors=True)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        Order.objects.filter(pk=order.pk, status='processing', lease_token=token).update(status='failed', lease_token=None,
            error_code='processing_unavailable', error_message='Processing could not finish. Your original is safe. Retry, or request manual review.', attempt=order.attempt+1)
        shutil.rmtree(work, ignore_errors=True)
    finally:
        if settings.DOCUMENT_SANDBOX == 'docker':
            # Also kills a container left running after the client command timed out.
            try:
                subprocess.run(['docker','rm','-f',container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            except (OSError, subprocess.SubprocessError):
                pass

def dispatch_order(order_id):
    if not settings.USE_VERCEL_QUEUE:
        return
    def publish():
        from vercel.queue.sync import QueueClient
        order = Order.objects.get(pk=order_id)
        try:
            message_id = QueueClient(region='fra1').send('formatready-documents', {'order_id': str(order.pk), 'phase': order.phase},
                 idempotency_key=f'{order.pk}-{order.phase}-{order.attempt}', retention=86400)
            logging.getLogger(__name__).warning('Queued %s %s: %s', order.reference, order.phase, message_id)
        except Exception as exc:
            logging.getLogger(__name__).error('Queue publish failed: %s', type(exc).__name__)
            Order.objects.filter(pk=order.pk, status='queued').update(status='failed',
                error_code='queue_unavailable', error_message='The processing queue is temporarily unavailable. Please retry.',
                attempt=order.attempt + 1)
    transaction.on_commit(publish)
