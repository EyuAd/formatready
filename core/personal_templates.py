import base64
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .models import AcademicTemplate
from .services import rate_allowed
from .template_builder import TemplateBuilderForm


@login_required
def personal_templates(request):
    return render(request, 'personal_templates.html', {
        'templates': AcademicTemplate.objects.filter(owner=request.user).order_by('-updated_at'),
    })


@login_required
def template_builder(request, pk=None):
    template = get_object_or_404(AcademicTemplate, pk=pk, owner=request.user) if pk else None
    source = template
    if not template and request.GET.get('from', '').isdigit():
        source = get_object_or_404(AcademicTemplate.available_to(request.user), pk=request.GET['from'])
    form = TemplateBuilderForm(request.POST if request.method == 'POST' else None, request.FILES or None,
                               template=source, initial={'student_name': request.user.get_full_name()})
    if source and not template and not form.is_bound:
        form.initial['name'] = ('My ' + source.name)[:140]
    if request.method == 'POST' and form.is_valid():
        if not rate_allowed(request, 'template-save', 30):
            form.add_error(None, 'Please wait a few minutes before saving another template.')
        else:
            try:
                # Lock the owner so simultaneous requests cannot exceed the limit.
                with transaction.atomic():
                    get_user_model().objects.select_for_update().get(pk=request.user.pk)
                    if not template and AcademicTemplate.objects.filter(owner=request.user).count() >= 20:
                        form.add_error(None, 'You can save up to 20 personal templates. Edit an existing template to continue.')
                    else:
                        current = AcademicTemplate.objects.select_for_update().get(pk=template.pk, owner=request.user) if template else AcademicTemplate(owner=request.user)
                        form.apply(current)
                        if template:
                            current.version = str(int(current.version) + 1)
                        else:
                            current.version = '1'
                        current.full_clean()
                        current.save()
                        messages.success(request, 'Your template is saved. You can now use it for a document.')
                        return redirect('personal_templates')
            except (ValidationError, IntegrityError) as exc:
                for message in exc.messages if isinstance(exc, ValidationError) else ['You already have a template with this name.']:
                    form.add_error(None, message)
    sections = [
        ('Institution and identity', 'Save the details you use most often. You can change them for each document.', ['name', 'institution', 'faculty', 'department', 'programme', 'student_name', 'student_id', 'supervisor', 'document_title']),
        ('Page and typography', 'Choose the formatting your department requires.', ['page_size', 'font', 'font_size', 'line_spacing', 'alignment', 'margin_top', 'margin_bottom', 'margin_left', 'margin_right', 'first_line', 'paragraph_spacing', 'chapter_breaks']),
        ('Cover and contents', 'Institution, document title and student name are included on every enabled cover.', ['cover_layout', 'cover_enabled', 'toc_enabled', 'optional_cover_fields']),
    ]
    return render(request, 'template_builder.html', {'form': form, 'template': template,
        'sections': [{'title': title, 'description': description, 'fields': [form[name] for name in names]} for title, description, names in sections],
        'logo_source': source if source and source.owner_id == request.user.pk else None})


@login_required
def template_logo(request, pk):
    template = get_object_or_404(AcademicTemplate, pk=pk, owner=request.user)
    if not template.logo_png:
        raise Http404
    response = HttpResponse(base64.b64decode(template.logo_png, validate=True), content_type='image/png')
    response['Cache-Control'] = 'private, no-store'
    response['Content-Security-Policy'] = "default-src 'none'"
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@login_required
@require_POST
def archive_template(request, pk):
    template = get_object_or_404(AcademicTemplate, pk=pk, owner=request.user)
    template.review_status = 'disabled'
    template.save(update_fields=['review_status', 'updated_at'])
    messages.success(request, 'Template archived. Edit and save it to use it again. Existing documents are unchanged.')
    return redirect('personal_templates')


@login_required
def template_starter(request, pk):
    import tempfile
    from pathlib import Path
    from docx import Document
    from .engine import format_document, inspect
    template = get_object_or_404(AcademicTemplate, pk=pk, owner=request.user)
    document = Document()
    from docx.oxml.ns import qn
    from docx.shared import RGBColor
    for style_name in ('Title', 'Subtitle', 'Heading 1', 'Heading 2', 'Heading 3'):
        document.styles[style_name].font.color.rgb = RGBColor(0, 0, 0)
        properties = document.styles[style_name].element.find(qn('w:pPr'))
        if properties is not None:
            for border in list(properties.findall(qn('w:pBdr'))):
                properties.remove(border)
    if not template.rules['cover']['enabled']:
        document.add_paragraph(template.cover_defaults.get('title', '[Your document title]'), 'Title')
    for heading in ('Introduction', 'Main content', 'Conclusion', 'References'):
        document.add_heading(heading, level=1)
        document.add_paragraph('[Replace this prompt with your own content and follow your department’s requirements.]')
    with tempfile.TemporaryDirectory(prefix='formatready-starter-') as temp:
        source, output = Path(temp)/'input.docx', Path(temp)/'starter.docx'
        document.save(source)
        headings = {str(row['index']): row['level'] for row in inspect(source)['headings']}
        cover = {'title': '[Your document title]', 'student_name': '[Student name]', **template.cover_defaults}
        format_document(source, output, template.rules, headings, cover, logo=base64.b64decode(template.logo_png, validate=True))
        content = output.read_bytes()
    response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    response['Content-Disposition'] = 'attachment; filename="formatready-personal-starter.docx"'
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
