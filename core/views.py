import hashlib
import io
import hmac
import uuid
from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.views import LoginView
from django.contrib.auth.models import User
from django.db import transaction, IntegrityError
from django.db.models import Q, Sum
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from .forms import SignupForm, UploadForm, CoverForm, PaymentForm, ReviewForm, AccountForm, SettingsForm
from .models import AcademicTemplate, Order, PilotSettings, PaymentAudit
from .services import rate_allowed, set_payment, dispatch_order
from .storage import private_path, erase_order, read_private, write_private, delete_prefix, file_capability

def landing(request):
    if request.user.is_authenticated:
        return redirect('overview')
    return render(request, 'landing.html')

class SignIn(LoginView):
    template_name = 'registration/login.html'
    def post(self, request, *args, **kwargs):
        if not rate_allowed(request, 'login', 20):
            return render(request, 'message.html', {'heading':'Please wait a moment', 'detail':'Too many sign-in attempts. Try again in 10 minutes.'}, status=429)
        return super().post(request, *args, **kwargs)

def signup(request):
    form = SignupForm(request.POST or None)
    if request.method == 'POST':
        if not rate_allowed(request, 'signup', 8):
            return HttpResponse('Too many attempts. Try again in 10 minutes.', status=429)
        if form.is_valid():
            user = form.save(); login(request, user)
            return redirect('new_order')
    return render(request, 'registration/signup.html', {'form':form})

def templates_list(request):
    return template_gallery(request, AcademicTemplate.objects.filter(review_status='reviewed', owner__isnull=True))

def template_gallery(request, available, manage=False):
    filters = {key: request.GET.get(key, '').strip()[:160] for key in ('q', 'category', 'institution', 'department', 'paper')}
    templates = available
    if filters['q']:
        templates = templates.filter(Q(name__icontains=filters['q']) | Q(description__icontains=filters['q']) |
                                     Q(institution__icontains=filters['q']) | Q(department__icontains=filters['q']) |
                                     Q(document_types__icontains=filters['q']))
    if filters['category']:
        templates = templates.filter(category=filters['category'])
    if filters['institution'] == 'general':
        templates = templates.filter(is_general=True)
    elif filters['institution']:
        templates = templates.filter(institution=filters['institution'])
    if filters['department']:
        templates = templates.filter(department=filters['department'])
    if filters['paper']:
        templates = templates.filter(rules__page__size=filters['paper'])
    page = Paginator(templates.order_by('is_sample', 'name', 'pk'), 9).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)
    def choices(field):
        return available.exclude(**{field: ''}).order_by(field).values_list(field, flat=True).distinct()
    return render(request, 'templates.html', {
        'templates': page, 'page_obj': page, 'filters': filters, 'filter_query': query.urlencode(),
        'categories': choices('category'), 'institutions': choices('institution'),
        'departments': choices('department'), 'total_templates': available.count(),
        'has_general': available.filter(is_general=True).exists(), 'manage_templates': manage,
    })

def template_detail(request, pk):
    template = get_object_or_404(AcademicTemplate.available_to(request.user), pk=pk)
    return render(request, 'template_detail.html', {'template':template, 'rules':template.rules})

@login_required
def new_order(request):
    form = UploadForm(request.POST or None, request.FILES or None, user=request.user, initial={'submission_key':uuid.uuid4()})
    if request.method == 'POST' and form.is_valid():
        # A browser double submission returns the existing order without another charge.
        existing = Order.objects.filter(submission_key=form.cleaned_data['submission_key']).first()
        if existing:
            if existing.user_id != request.user.pk:
                raise Http404
            return redirect('order', pk=existing.pk)
        if not rate_allowed(request, 'upload', 20):
            form.add_error(None, 'Upload limit reached. Please try again in 10 minutes.')
        elif Order.objects.filter(user=request.user, status__in=['queued','processing']).count() >= 3:
            form.add_error(None, 'Please wait for one of your current documents to finish.')
        else:
            is_sample = request.POST.get('sample') == '1'
            upload = form.cleaned_data.get('document')
            sample = settings.BASE_DIR/'samples'/'formatready-demo.docx'
            error = None
            if not is_sample and not upload:
                error = 'Choose a Word document to continue.'
            elif not is_sample and (not upload.name.lower().endswith('.docx') or upload.size > settings.MAX_UPLOAD_BYTES or upload.size < 100):
                error = 'Choose a valid .docx file up to 20 MB.'
            elif is_sample and not sample.exists():
                error = 'The sample document is not available yet.'
            if error:
                form.add_error('document', error)
            else:
                pilot = PilotSettings.current(); template = form.cleaned_data['template']
                order_id = uuid.uuid4(); relative = f'{order_id}/original.docx'
                digest = hashlib.sha256(); total = 0
                try:
                    content = bytearray()
                    chunks = [sample.read_bytes()] if is_sample else upload.chunks()
                    for chunk in chunks:
                        total += len(chunk)
                        if total > settings.MAX_UPLOAD_BYTES:
                            raise ValueError('File too large')
                        digest.update(chunk); content.extend(chunk)
                    if content[:4] != b'PK\x03\x04':
                        raise ValueError('Not a DOCX archive')
                    write_private(relative, bytes(content), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
                    order = Order.objects.create(id=order_id, user=request.user, template=template,
                        template_snapshot=template.snapshot(), submission_key=form.cleaned_data['submission_key'],
                        original_name='formatready-demo.docx' if is_sample else Path(upload.name).name[:180],
                        original_path=relative, original_sha256=digest.hexdigest(), price_etb=pilot.price_etb,
                        is_demo=pilot.demo_mode or is_sample, expires_at=timezone.now()+timedelta(days=pilot.retention_days))
                    dispatch_order(order.pk)
                    return redirect('order', pk=order.pk)
                except IntegrityError:
                    delete_prefix(str(order_id) + '/')
                    existing = Order.objects.filter(submission_key=form.cleaned_data['submission_key'], user=request.user).first()
                    if existing:
                        return redirect('order', pk=existing.pk)
                    raise
                except ValueError:
                    delete_prefix(str(order_id) + '/')
                    form.add_error('document', 'This is not a valid DOCX upload. Choose a Word document up to 20 MB.')
    template = form.fields['template'].queryset.first()
    selected = request.POST.get('template') or request.GET.get('template')
    if selected and selected.isdigit():
        template = form.fields['template'].queryset.filter(pk=selected).first() or template
        if not form.is_bound:
            form.initial['template'] = template
    template_data = {str(t.pk): {'label':t.label, 'name':t.name, 'url':f'/templates/{t.pk}/'} for t in form.fields['template'].queryset}
    return render(request, 'upload.html', {'form':form,'template':template,'template_data':template_data,'step':1,'direct_upload':settings.USE_BLOB})

def owned(request, pk):
    return get_object_or_404(Order, pk=pk, user=request.user)

@login_required
def documents(request):
    return document_library(request)

def document_library(request, overview=False):
    orders = Order.objects.filter(user=request.user).exclude(status='deleted')
    continuation = orders.filter(status='headings', expires_at__gt=timezone.now()).first()
    total = orders.count()
    active = orders.filter(expires_at__gt=timezone.now())
    workspace = {
        'attention': active.filter(status__in=['headings', 'failed', 'manual_review']).count(),
        'downloads': active.filter(status='ready', payment_status='paid').count(),
        'processing': active.filter(status__in=['queued', 'processing']).count(),
        'expiring': active.filter(expires_at__lte=timezone.now()+timedelta(days=3)).order_by('expires_at')[:3],
        'templates': AcademicTemplate.objects.filter(owner=request.user, review_status='reviewed').order_by('-updated_at')[:3],
    } if overview else {}
    query = request.GET.get('q', '').strip()[:180]
    status = request.GET.get('status', '')
    if query:
        orders = orders.filter(original_name__icontains=query)
    if status == 'paid':
        orders = orders.filter(status='ready', payment_status='paid')
    elif status in ('headings', 'ready', 'failed', 'manual_review'):
        orders = orders.filter(status=status)
    elif status == 'processing':
        orders = orders.filter(status__in=['queued', 'processing'])
    sort = request.GET.get('sort', 'updated')
    orders = orders.order_by({'name':'original_name', 'oldest':'created_at'}.get(sort, '-updated_at'))
    return render(request, 'documents.html', {'orders':orders[:100], 'overview':overview,
        'workspace':workspace, 'continuation':continuation, 'total':total, 'query':query, 'filter_status':status, 'sort':sort})

@login_required
def overview(request):
    return document_library(request, overview=True)

@login_required
def account(request):
    form = AccountForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your account details have been saved.')
        return redirect('account')
    return render(request, 'account.html', {'form':form})

def help_page(request):
    return render(request, 'help.html')

@login_required
def order_detail(request, pk):
    order = owned(request, pk)
    if order.status == 'deleted' or order.expires_at <= timezone.now():
        return render(request, 'message.html', {'heading':'This document is no longer available', 'detail':'It was deleted or reached the end of its retention period. You can upload a new copy.'}, status=410)
    if order.status == 'headings':
        return redirect('headings', pk=pk)
    return render(request, 'order.html', {'order':order, 'step':3 if order.status == 'ready' else 2,
        'payment_form':PaymentForm(), 'review_form':ReviewForm(), 'busy':order.status in ('queued','processing')})

@login_required
def headings(request, pk):
    order = owned(request, pk)
    if order.status != 'headings' or order.expires_at <= timezone.now():
        return redirect('order', pk=pk)
    form = CoverForm(request.POST or None, rules=order.template_snapshot['rules'],
                     initial={**order.template_snapshot.get('cover_defaults', {}), **order.cover_data})
    rows = order.inspection.get('headings', [])
    heading_map = {row['index']: str(row['level']) for row in rows}
    if request.method == 'POST' and form.is_valid():
        heading_map = {row['index']:request.POST.get('heading_' + row['index'], '') for row in rows}
        if any(value not in ('0','1','2','3') for value in heading_map.values()):
            form.add_error(None, 'Choose a valid level for each heading.')
        elif not request.POST.get('confirm_headings'):
            form.add_error(None, 'Confirm that you have reviewed the heading levels.')
        else:
            Order.objects.filter(pk=pk, user=request.user, status='headings').update(heading_map=heading_map,
                cover_data=form.cleaned_data, phase='format', status='queued', error_code='', error_message='')
            dispatch_order(pk)
            return redirect('order', pk=pk)
    for row in rows:
        row['selected'] = request.POST.get('heading_' + row['index'], str(row['level']))
    return render(request, 'headings.html', {'order':order,'form':form,'headings':rows,'step':2})

@login_required
def order_status(request, pk):
    order = owned(request, pk)
    return JsonResponse({'status':order.status, 'payment':order.payment_status})

@login_required
@require_POST
def retry(request, pk):
    order = owned(request, pk)
    if order.status == 'failed' and order.expires_at > timezone.now() and rate_allowed(request,'retry',10):
        Order.objects.filter(pk=pk, status='failed').update(status='queued', lease_token=None, error_message='', error_code='')
        dispatch_order(pk)
        messages.success(request, 'Your document has been queued again.')
    return redirect('order', pk=pk)

@login_required
@require_POST
def request_review(request, pk):
    order = owned(request, pk); form = ReviewForm(request.POST)
    if order.status != 'deleted' and order.expires_at > timezone.now() and form.is_valid():
        Order.objects.filter(pk=pk).update(review_requested=True, review_note=form.cleaned_data['note'])
        messages.success(request, 'Your review request is saved. An administrator will check it.')
    else:
        messages.error(request, 'Enter a review note of up to 500 characters.')
    return redirect('order', pk=pk)

@login_required
def payment(request, pk):
    order = owned(request, pk); pilot = PilotSettings.current(); form = PaymentForm(request.POST or None)
    if order.status != 'ready' or order.expires_at <= timezone.now():
        return redirect('order', pk=pk)
    if request.method == 'POST' and form.is_valid():
        if not (order.is_demo or pilot.payments_enabled):
            form.add_error(None, 'Payment submissions are not available yet. Please check again later.')
        else:
            with transaction.atomic():
                current = Order.objects.select_for_update().get(pk=pk, user=request.user)
                if current.payment_status in ('unpaid','rejected'):
                    previous = current.payment_status
                    current.transfer_reference = form.cleaned_data['transfer_reference']; current.payment_status='pending'
                    current.save(update_fields=['transfer_reference','payment_status','updated_at'])
                    PaymentAudit.objects.create(order=current, actor=request.user, previous_status=previous, new_status='pending', note='Student submitted a transfer reference; not verified.')
            messages.success(request, 'Reference received. Downloads remain locked until an administrator verifies it.')
            return redirect('payment', pk=pk)
    return render(request, 'payment.html', {'order':order,'form':form,'step':4})

@login_required
def download(request, pk, kind):
    order = owned(request, pk)
    if order.status == 'deleted' or order.expires_at <= timezone.now():
        raise Http404
    allowed = {'original':(order.original_path, order.original_name, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')}
    if order.status == 'ready' and order.payment_status == 'paid':
        directory = order.result.get('directory','')
        allowed['docx'] = (directory+'/formatted.docx', 'FormatReady-'+order.reference+'.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        if order.result.get('pdf_status') == 'available':
            allowed['pdf'] = (directory+'/formatted.pdf','FormatReady-'+order.reference+'.pdf','application/pdf')
        if kind == 'report':
            return JsonResponse({k:v for k,v in order.result.items() if k not in ('directory','preview','pages')}, json_dumps_params={'ensure_ascii':False})
    if kind not in allowed:
        return HttpResponse('This download is not available. Payment must be independently verified.', status=403)
    relative, filename, content_type = allowed[kind]
    if settings.USE_BLOB:
        return redirect('/api/files?cap=' + file_capability(relative, 'get', seconds=min(60, max(1, int((order.expires_at-timezone.now()).total_seconds())))))
    return private_response(relative, filename, content_type, attachment=True)

@login_required
def preview_page(request, pk, index):
    order = owned(request, pk)
    pages = order.result.get('pages', [])
    if order.status != 'ready' or order.expires_at <= timezone.now() or not 0 <= index < len(pages):
        raise Http404
    filename = pages[index]
    if not filename.startswith('page-') or '/' in filename or '\\' in filename:
        raise Http404
    return private_response(order.result['directory'] + '/' + filename, filename, 'image/png')

@login_required
def delete_document(request, pk):
    order = owned(request, pk)
    if request.method == 'POST' and request.POST.get('confirm') == 'yes':
        erase_order(order)
        messages.success(request, 'Your original, formatted files, cover details and previews have been deleted.')
        return redirect('documents')
    return render(request, 'delete.html', {'order':order})

@permission_required('core.view_order', raise_exception=True)
def staff_dashboard(request):
    return render(request, 'staff.html', {'orders':Order.objects.select_related('user').exclude(status='deleted').filter(Q(payment_status='pending')|Q(status='failed')|Q(review_requested=True))[:50],
        'pending':Order.objects.filter(payment_status='pending').count(),
        'failures':Order.objects.filter(status='failed').count(),
        'reviews':Order.objects.filter(review_requested=True).count(),
        'completed':Order.objects.filter(status='ready').count()})

@permission_required('core.view_order', raise_exception=True)
def staff_documents(request):
    orders = Order.objects.select_related('user').exclude(status='deleted')
    query = request.GET.get('q','').strip()[:180]
    if query:
        orders = orders.filter(Q(original_name__icontains=query)|Q(user__username__icontains=query))
    return render(request, 'staff_documents.html', {'orders':orders[:100], 'query':query})

@permission_required('core.view_order', raise_exception=True)
def staff_payments(request, selected_order=None):
    orders = Order.objects.select_related('user').exclude(status='deleted')
    pending = orders.filter(payment_status='pending').count()
    verified = orders.filter(payment_status='paid').count()
    total = orders.filter(payment_status='paid', is_demo=False).aggregate(total=Sum('price_etb'))['total'] or 0
    query = request.GET.get('q','').strip()[:180]
    status = request.GET.get('status','')
    if query:
        orders = orders.filter(Q(original_name__icontains=query)|Q(user__username__icontains=query)|Q(transfer_reference__icontains=query))
    if status in ('pending','paid','rejected','unpaid'):
        orders = orders.filter(payment_status=status)
    selected = selected_order
    selected_id = request.GET.get('selected','')
    if not selected and selected_id:
        try:
            selected = orders.filter(pk=uuid.UUID(selected_id)).first()
        except ValueError:
            pass
    selected = selected or orders.filter(payment_status='pending').first() or orders.first()
    return render(request, 'staff_payments.html', {'orders':orders.order_by('-updated_at')[:100],
        'selected_order':selected, 'query':query, 'filter_status':status,
        'pending':pending, 'verified':verified, 'verified_total':total,
        'rejected':Order.objects.filter(payment_status='rejected').count()})

@permission_required('core.view_academictemplate', raise_exception=True)
def staff_templates(request):
    return template_gallery(request, AcademicTemplate.objects.all(), manage=True)

@permission_required('core.view_academictemplate', raise_exception=True)
def staff_template(request, pk):
    template = get_object_or_404(AcademicTemplate, pk=pk)
    return render(request, 'template_detail.html', {'template':template, 'rules':template.rules, 'manage_templates':True})

@permission_required('auth.view_user', raise_exception=True)
def staff_users(request):
    query = request.GET.get('q','').strip()[:180]
    users = User.objects.order_by('-date_joined')
    if query:
        users = users.filter(Q(username__icontains=query)|Q(email__icontains=query))
    return render(request, 'staff_users.html', {'accounts':users[:100], 'query':query})

@permission_required('core.view_paymentaudit', raise_exception=True)
def staff_audit(request):
    audits = PaymentAudit.objects.select_related('actor','order').order_by('-created_at')
    query = request.GET.get('q','').strip()[:180]
    status = request.GET.get('status','')
    if query:
        audits = audits.filter(Q(actor__username__icontains=query)|Q(note__icontains=query)|Q(order__original_name__icontains=query))
    if status in ('paid','pending','rejected'):
        audits = audits.filter(new_status=status)
    return render(request, 'staff_audit.html', {'audits':audits[:100], 'query':query, 'filter_status':status})

@permission_required('core.change_pilotsettings', raise_exception=True)
def staff_settings(request):
    form = SettingsForm(request.POST or None, instance=PilotSettings.current())
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Pricing, payments and retention settings saved.')
        return redirect('staff_settings')
    return render(request, 'staff_settings.html', {'form':form})

@permission_required(('core.change_order', 'core.view_order'), raise_exception=True)
def verify_payment(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        try:
            if request.POST.get('independent_check') != 'yes':
                raise ValueError('Confirm you independently checked the transfer, or that this is a demonstration approval.')
            set_payment(pk, request.user, request.POST.get('decision'), request.POST.get('note',''))
            messages.success(request, 'Payment decision recorded in the audit log.')
            return redirect('staff_payments')
        except ValueError as exc:
            messages.error(request, str(exc))
    return staff_payments(request, selected_order=order)

def privacy(request):
    return render(request, 'privacy.html')

@permission_required('core.view_academictemplate', raise_exception=True)
def guideline_download(request, pk):
    template = get_object_or_404(AcademicTemplate,pk=pk)
    if not template.source_guideline:
        raise Http404
    if settings.USE_BLOB:
        return redirect('/api/files?cap=' + file_capability(template.source_guideline.name, 'get'))
    return private_response(template.source_guideline.name, f'template-{pk}-source-guideline', 'application/octet-stream', attachment=True)

def private_response(relative, filename, content_type, attachment=False):
    try:
        data = read_private(relative)
    except FileNotFoundError:
        raise Http404
    return FileResponse(io.BytesIO(data), as_attachment=attachment, filename=filename, content_type=content_type)

def retention(request):
    from django.core.management import call_command
    expected = 'Bearer ' + settings.CRON_SECRET
    if not settings.CRON_SECRET or not hmac.compare_digest(request.headers.get('Authorization', ''), expected):
        return HttpResponse(status=403)
    call_command('purge_documents', stdout=io.StringIO())
    return JsonResponse({'ok': True})


def start_guide(request):
    choices = [
        ('research', 'Research and papers', 'Build a clear argument around evidence.', ['research-paper', 'literature-review', 'case-study']),
        ('thesis', 'Thesis and dissertation', 'Plan chapters for a substantial research project.', ['undergraduate-thesis', 'masters-dissertation', 'doctoral-dissertation']),
        ('project', 'Projects and reports', 'Explain what you built, tested or learned.', ['capstone-project', 'engineering-design', 'internship-report']),
        ('proposal', 'Proposals', 'Set out your question, approach and intended work.', ['research-proposal', 'project-proposal']),
    ]
    selected = next((choice for choice in choices if choice[0] == request.GET.get('purpose')), None)
    suggestions = AcademicTemplate.objects.none()
    if selected:
        suggestions = AcademicTemplate.objects.filter(owner__isnull=True, review_status='reviewed', catalog_key__in=selected[3])
    return render(request, 'start_guide.html', {'choices':choices, 'selected':selected, 'suggestions':suggestions})
