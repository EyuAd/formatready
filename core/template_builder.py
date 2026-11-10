"""User-owned template settings and bounded, metadata-free raster logos."""
import base64
import io
import warnings
from copy import deepcopy
from django import forms
from .rules import COVER_FIELDS, sample_rules

FIELD_ORDER = ['university', 'faculty', 'department', 'programme', 'title', 'student_name', 'student_id', 'supervisor', 'submission_date']
REQUIRED_COVER = ['university', 'title', 'student_name']
MAX_LOGO_BYTES = 96 * 1024


def normalize_logo(upload):
    from PIL import Image, ImageOps, UnidentifiedImageError
    if upload.size > 2 * 1024 * 1024:
        raise forms.ValidationError('Choose a PNG or JPEG logo up to 2 MB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(upload) as image:
                if image.format not in ('PNG', 'JPEG') or image.width * image.height > 16_000_000:
                    raise ValueError
                image.load()
                image = ImageOps.exif_transpose(image).convert('RGBA')
                for side in (384, 256, 192, 128):
                    resized = image.copy(); resized.thumbnail((side, side), Image.Resampling.LANCZOS)
                    # Rebuild pixels to drop EXIF, ICC, text chunks and source metadata.
                    clean = Image.frombytes('RGBA', resized.size, resized.tobytes())
                    result = io.BytesIO(); clean.save(result, format='PNG', optimize=True)
                    if len(result.getvalue()) <= MAX_LOGO_BYTES:
                        return base64.b64encode(result.getvalue()).decode('ascii')
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        pass
    raise forms.ValidationError('This image could not be read. Choose a PNG or JPEG logo up to 2 MB and 16 megapixels.')


class TemplateBuilderForm(forms.Form):
    name = forms.CharField(max_length=140, label='Template name')
    institution = forms.CharField(max_length=160, label='Institution name')
    faculty = forms.CharField(max_length=160, required=False, label='School / faculty')
    department = forms.CharField(max_length=160, required=False)
    programme = forms.CharField(max_length=160, required=False, label='Programme / course')
    student_name = forms.CharField(max_length=160, required=False, label='Default student name')
    student_id = forms.CharField(max_length=160, required=False, label='Default registration number')
    supervisor = forms.CharField(max_length=160, required=False)
    document_title = forms.CharField(max_length=200, required=False, label='Default document title')
    logo = forms.FileField(required=False, label='Institution logo', widget=forms.FileInput(attrs={'accept': 'image/png,image/jpeg'}))
    remove_logo = forms.BooleanField(required=False, label='Remove saved logo')
    page_size = forms.ChoiceField(choices=[('A4', 'A4'), ('Letter', 'US Letter')], initial='A4', label='Page size')
    font = forms.ChoiceField(choices=[(f, f) for f in ('Times New Roman', 'Arial', 'Calibri', 'Cambria', 'Garamond')], initial='Times New Roman', label='Body font')
    font_size = forms.FloatField(min_value=8, max_value=16, initial=12, label='Font size (pt)')
    line_spacing = forms.TypedChoiceField(coerce=float, choices=[(1, 'Single'), (1.15, '1.15'), (1.5, '1.5'), (2, 'Double')], initial=1.5, label='Line spacing')
    alignment = forms.ChoiceField(choices=[('both', 'Justified'), ('left', 'Left aligned')], initial='both')
    chapter_breaks = forms.BooleanField(required=False, initial=False, label='Start main headings on a new page')
    margin_top = forms.FloatField(min_value=0.5, max_value=6, initial=2.5, label='Top margin (cm)')
    margin_bottom = forms.FloatField(min_value=0.5, max_value=6, initial=2.5, label='Bottom margin (cm)')
    margin_left = forms.FloatField(min_value=0.5, max_value=6, initial=3, label='Left margin (cm)')
    margin_right = forms.FloatField(min_value=0.5, max_value=6, initial=2.5, label='Right margin (cm)')
    first_line = forms.FloatField(min_value=0, max_value=2, initial=1, label='First-line indent (cm)')
    paragraph_spacing = forms.FloatField(min_value=0, max_value=24, initial=6, label='Space after paragraphs (pt)')
    cover_layout = forms.ChoiceField(required=False, choices=[('center', 'Classic centered'), ('left', 'Modern left aligned')], initial='center', label='Cover layout')
    cover_enabled = forms.BooleanField(required=False, initial=True, label='Include a cover page')
    toc_enabled = forms.BooleanField(required=False, initial=True, label='Include a table of contents')
    optional_cover_fields = forms.MultipleChoiceField(required=False,
        choices=[(key, COVER_FIELDS[key]) for key in FIELD_ORDER if key not in REQUIRED_COVER],
        initial=[key for key in FIELD_ORDER if key not in REQUIRED_COVER], widget=forms.CheckboxSelectMultiple,
        label='Additional cover fields')

    def __init__(self, *args, template=None, **kwargs):
        self.template = template
        initial = kwargs.setdefault('initial', {})
        if template:
            rules = template.rules
            initial.update(name=template.name, institution=template.institution, department=template.department,
                page_size=rules['page']['size'], font=rules['body']['font'], font_size=rules['body']['size_pt'],
                line_spacing=rules['body']['line_spacing'], alignment=rules['body']['alignment'],
                first_line=rules['body']['first_line_cm'], paragraph_spacing=rules['body']['space_after_pt'],
                cover_layout=rules['cover'].get('layout', 'center'), cover_enabled=rules['cover']['enabled'], toc_enabled=rules['toc'],
                chapter_breaks=rules['headings']['1'].get('page_break_before', False),
                optional_cover_fields=[key for key in rules['cover']['fields'] if key not in REQUIRED_COVER])
            initial.update({f'margin_{edge}': value for edge, value in rules['page']['margins_cm'].items()})
            initial.update({key: value for key, value in template.cover_defaults.items() if key != 'university'})
            initial['document_title'] = template.cover_defaults.get('title', '')
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field, forms.FloatField):
                field.widget.attrs['step'] = '0.1'

    def clean_logo(self):
        upload = self.cleaned_data['logo']
        return normalize_logo(upload) if upload else ''

    def apply(self, template):
        data = self.cleaned_data
        rules = deepcopy(self.template.rules) if self.template else sample_rules()
        rules['page'] = {'size': data['page_size'], 'margins_cm': {edge: data[f'margin_{edge}'] for edge in ('top', 'bottom', 'left', 'right')}}
        rules['body'].update(font=data['font'], size_pt=data['font_size'], line_spacing=data['line_spacing'],
            alignment=data['alignment'], first_line_cm=data['first_line'], space_after_pt=data['paragraph_spacing'])
        selected = REQUIRED_COVER + data['optional_cover_fields']
        rules['cover'] = {'layout': data['cover_layout'] or 'center', 'enabled': data['cover_enabled'], 'required_fields': REQUIRED_COVER,
                         'fields': [key for key in FIELD_ORDER if key in selected]}
        rules['toc'] = data['toc_enabled']
        rules['headings']['1']['page_break_before'] = data['chapter_breaks']
        template.name = data['name']; template.institution = data['institution']; template.department = data['department']
        template.rules = rules
        template.document_types = list(self.template.document_types) if self.template and self.template.document_types else ['Personal document']
        if not template.pk and self.template:
            template.logo_png = self.template.logo_png
        template.cover_defaults = {key: data[key] for key in ('faculty', 'department', 'programme', 'student_name', 'student_id', 'supervisor') if data[key]}
        template.cover_defaults.update(university=data['institution'])
        if data['document_title']:
            template.cover_defaults['title'] = data['document_title']
        if data['remove_logo']:
            template.logo_png = ''
        if data['logo']:
            template.logo_png = data['logo']
        template.review_status = 'reviewed'
        return template
