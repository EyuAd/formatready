import hashlib
import json
import uuid
from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse, Http404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import AcademicTemplate, Order, PilotSettings, UploadIntent
from .services import rate_allowed, dispatch_order
from .storage import file_capability, read_private, write_private, delete_prefix

@login_required
@require_POST
def prepare(request):
    if not settings.USE_BLOB:
        raise Http404
    try:
        data = json.loads(request.body)
        key = uuid.UUID(data['submission_key'])
        size = int(data['size'])
        name = Path(data['name'].replace('\\', '/')).name[:180]
        template = AcademicTemplate.available_to(request.user).get(pk=data['template'])
        if not name.lower().endswith('.docx') or not 100 <= size <= settings.MAX_UPLOAD_BYTES:
            raise ValueError
    except (ValueError, TypeError, KeyError, AcademicTemplate.DoesNotExist):
        return JsonResponse({'error': 'Choose a valid Word document and template.'}, status=400)
    existing = Order.objects.filter(submission_key=key).first()
    if existing:
        if existing.user_id != request.user.pk:
            raise Http404
        return JsonResponse({'redirect': reverse('order', args=[existing.pk])})
    if not rate_allowed(request, 'upload', 20):
        return JsonResponse({'error': 'Upload limit reached. Please try again in 10 minutes.'}, status=429)
    if Order.objects.filter(user=request.user, status__in=['queued', 'processing']).count() >= 3:
        return JsonResponse({'error': 'Please wait for a current document to finish.'}, status=429)
    intent, created = UploadIntent.objects.get_or_create(submission_key=key, defaults={
        'user': request.user, 'template': template, 'size': size, 'original_name': name,
        'expires_at': timezone.now() + timedelta(minutes=15)})
    if intent.user_id != request.user.pk:
        raise Http404
    if intent.expires_at <= timezone.now() or intent.size != size or intent.template_id != template.pk or intent.original_name != name:
        return JsonResponse({'error': 'This upload has expired or changed. Refresh the page and try again.'}, status=409)
    return JsonResponse({'intent': str(intent.pk), 'capability': file_capability(intent.pathname, 'put', seconds=300, size=size)})

@login_required
@require_POST
def finish(request):
    if not settings.USE_BLOB:
        raise Http404
    try:
        intent_id = uuid.UUID(json.loads(request.body)['intent'])
    except (ValueError, TypeError, KeyError):
        return JsonResponse({'error': 'Invalid upload.'}, status=400)
    with transaction.atomic():
        intent = UploadIntent.objects.select_for_update().filter(pk=intent_id, user=request.user).first()
        if not intent:
            raise Http404
        if intent.order_id:
            return JsonResponse({'redirect': reverse('order', args=[intent.order_id])})
        if intent.expires_at <= timezone.now():
            return JsonResponse({'error': 'This upload has expired. Refresh and try again.'}, status=410)
        try:
            content = read_private(intent.pathname)
        except FileNotFoundError:
            return JsonResponse({'error': 'The upload has not finished. Please try again.'}, status=409)
        if len(content) != intent.size or content[:4] != b'PK\x03\x04':
            return JsonResponse({'error': 'This file is not a valid DOCX upload.'}, status=400)
        template = AcademicTemplate.objects.get(pk=intent.template_id)
        if template.review_status != 'reviewed' or (template.owner_id is not None and template.owner_id != request.user.pk):
            return JsonResponse({'error': 'This template is no longer available.'}, status=409)
        pilot = PilotSettings.current()
        order_id = uuid.uuid4()
        relative = f'{order_id}/original.docx'
        # Copy into a server-only path. The browser grant never permits replacing an order's source.
        try:
            write_private(relative, content, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
            order = Order.objects.create(id=order_id, user=request.user, template=template,
                template_snapshot=template.snapshot(), submission_key=intent.submission_key,
                original_name=intent.original_name, original_path=relative,
                original_sha256=hashlib.sha256(content).hexdigest(), price_etb=pilot.price_etb,
                is_demo=pilot.demo_mode, expires_at=timezone.now() + timedelta(days=pilot.retention_days))
            intent.order = order
            intent.save(update_fields=['order'])
        except Exception:
            delete_prefix(f'{order_id}/')
            raise
        dispatch_order(order.pk)
    return JsonResponse({'redirect': reverse('order', args=[order.pk])})
