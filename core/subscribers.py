import os
import logging
import uuid
import django
from asgiref.sync import sync_to_async
from vercel.queue import subscribe, RetryAfter

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

@subscribe(topic='formatready-documents', retry_after=30, max_concurrency=2, max_attempts=4)
async def process_document(payload: dict[str, str]):
    # The queue runtime calls subscribers from an event loop. Keep Django's
    # synchronous ORM and the blocking processor SDK on the same worker thread.
    await sync_to_async(_process_document, thread_sensitive=False)(payload)

def _process_document(payload):
    logging.getLogger(__name__).warning('Received document job %s', payload.get('order_id'))
    from django.db import close_old_connections
    from django.utils import timezone
    from datetime import timedelta
    from django.conf import settings
    from .models import Order
    from .services import claim_job, process_order
    close_old_connections()
    try:
        order_id = uuid.UUID(payload['order_id'])
        phase = payload['phase']
        if phase not in ('inspect', 'format'):
            return
        existing = Order.objects.filter(pk=order_id, phase=phase, expires_at__gt=timezone.now()).first()
        if not existing or existing.status in ('deleted', 'headings', 'ready', 'manual_review'):
            return
        if existing.status == 'processing':
            if existing.started_at > timezone.now() - timedelta(seconds=settings.JOB_TIMEOUT + 90):
                raise RetryAfter(30)
            Order.objects.filter(pk=order_id, lease_token=existing.lease_token).update(status='queued', lease_token=None)
        elif existing.status == 'failed' and existing.error_code == 'processing_unavailable' and existing.attempt < 3:
            Order.objects.filter(pk=order_id, status='failed').update(status='queued')
        job = claim_job(order_id, phase)
        if job:
            process_order(job)
    finally:
        close_old_connections()
