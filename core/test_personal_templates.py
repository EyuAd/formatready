import base64
import io
import json
import tempfile
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image, PngImagePlugin
from core.engine import package, xml, NS, inspect, format_document, DocumentError
from core.forms import UploadForm
from core.models import AcademicTemplate, Order
from core.rules import sample_rules
from core.template_builder import TemplateBuilderForm, normalize_logo


def logo_file():
    content = io.BytesIO()
    image = Image.new('RGBA', (120, 60), '#173a65')
    metadata = PngImagePlugin.PngInfo(); metadata.add_text('Private note', 'remove-me')
    image.save(content, format='PNG', pnginfo=metadata)
    return SimpleUploadedFile('institution.png', content.getvalue(), content_type='image/png')


def template_data(**updates):
    data = {'name': 'My research template', 'institution': 'Example University', 'department': 'Computing',
            'faculty': 'School of Technology', 'programme': 'Computer Science', 'student_name': 'Alex Student',
            'student_id': 'EXAMPLE/001', 'supervisor': 'Dr Example', 'document_title': 'Library study',
            'page_size': 'A4', 'font': 'Arial', 'font_size': 11, 'line_spacing': 1.5, 'alignment': 'both',
            'margin_top': 2.5, 'margin_bottom': 2.5, 'margin_left': 3, 'margin_right': 2.5,
            'first_line': 0.5, 'paragraph_spacing': 6, 'cover_enabled': 'on', 'toc_enabled': 'on',
            'optional_cover_fields': ['faculty', 'department', 'programme', 'student_id', 'supervisor', 'submission_date']}
    data.update(updates)
    return data


class LogoTests(SimpleTestCase):
    def test_logo_is_bounded_raster_with_metadata_removed(self):
        data = base64.b64decode(normalize_logo(logo_file()))
        with Image.open(io.BytesIO(data)) as image:
            self.assertEqual(image.format, 'PNG')
            self.assertEqual(image.size, (120, 60))
            self.assertNotIn('Private note', image.info)
        self.assertLess(len(data), 96 * 1024)

    def test_invalid_logo_types_and_size_are_rejected(self):
        for content, name in [(b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'logo.svg'),
                              (b'not a real PNG', 'logo.png'), (b'x' * (2 * 1024 * 1024 + 1), 'large.png')]:
            with self.subTest(name=name):
                form = TemplateBuilderForm(template_data(), {'logo': SimpleUploadedFile(name, content)})
                self.assertFalse(form.is_valid())
                self.assertIn('logo', form.errors)


class PersonalTemplateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('template-owner')
        cls.other = User.objects.create_user('template-other')
        cls.public = AcademicTemplate.objects.create(name='Public sample', is_sample=True, review_status='reviewed')

    def setUp(self):
        self.client.force_login(self.owner)

    def create(self, **updates):
        data = template_data(logo=logo_file(), **updates)
        response = self.client.post(reverse('template_create'), data)
        self.assertEqual(response.status_code, 302, getattr(response, 'context', None) and response.context['form'].errors)
        return AcademicTemplate.objects.get(owner=self.owner, name=data['name'])

    def test_create_and_starter_embed_logo_and_saved_cover(self):
        template = self.create(owner=self.other.pk, is_general='on', catalog_key='lab-report', cover_layout='left')
        self.assertEqual(template.owner, self.owner)
        self.assertFalse(template.is_general)
        self.assertIsNone(template.catalog_key)
        self.assertEqual(template.rules['body']['font'], 'Arial')
        self.assertEqual(template.rules['body']['first_line_cm'], 0.5)
        self.assertIn('Personal template', template.label)
        response = self.client.get(reverse('template_starter', args=[template.pk]))
        self.assertEqual(response.status_code, 200)
        with tempfile.TemporaryDirectory() as directory:
            starter = Path(directory)/'starter.docx'
            starter.write_bytes(response.content)
            parts = package(starter)
            self.assertFalse(inspect(starter)['blocked'])
        self.assertEqual(parts['word/media/formatready-logo-1.png'], base64.b64decode(template.logo_png))
        document = xml(parts['word/document.xml'])
        self.assertEqual(document.xpath('string(/w:document/w:body/w:p[1]/w:pPr/w:jc/@w:val)', namespaces=NS), 'left')
        text = ' '.join(document.xpath('//w:t/text()', namespaces=NS))
        for value in ('Example University', 'School of Technology', 'Alex Student', 'Library study', 'Table of contents'):
            self.assertIn(value, text)
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertContains(self.client.get(reverse('personal_templates')), template.name)

    def test_private_templates_cannot_leak_through_lists_details_logos_or_uploads(self):
        template = self.create()
        self.assertNotContains(self.client.get(reverse('templates')), template.name)
        self.assertIn(template, UploadForm(user=self.owner).fields['template'].queryset)
        self.client.force_login(self.other)
        for route in ('template', 'template_edit', 'template_logo', 'template_starter'):
            self.assertEqual(self.client.get(reverse(route, args=[template.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('template_archive', args=[template.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse('personal_templates')), template.name)
        self.assertNotIn(template, UploadForm(user=self.other).fields['template'].queryset)
        with override_settings(USE_BLOB=True, BLOB_BRIDGE_SECRET='test-only'):
            response = self.client.post(reverse('upload_prepare'), {'submission_key': str(uuid.uuid4()), 'size': 1000,
                'name': 'example.docx', 'template': template.pk}, content_type='application/json')
            self.assertEqual(response.status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('template', args=[template.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('template_logo', args=[template.pk])).status_code, 302)

    def test_edit_keeps_existing_order_rules_logo_and_cover_defaults(self):
        template = self.create()
        snapshot = template.snapshot()
        order = Order.objects.create(user=self.owner, template=template, template_snapshot=snapshot,
            original_name='example.docx', original_path='test.docx', price_etb=100,
            status='headings', expires_at=timezone.now()+timedelta(days=1))
        response = self.client.post(reverse('template_edit', args=[template.pk]), template_data(
            font='Cambria', institution='New institution', remove_logo='on'))
        self.assertEqual(response.status_code, 302)
        template.refresh_from_db(); order.refresh_from_db()
        self.assertEqual(template.version, '2')
        self.assertEqual(template.logo_png, '')
        self.assertEqual(order.template_snapshot, snapshot)
        response = self.client.get(reverse('headings', args=[order.pk]))
        self.assertEqual(response.context['form'].initial['university'], 'Example University')
        self.assertEqual(response.context['form'].initial['student_name'], 'Alex Student')

    def test_names_are_unique_per_owner_not_globally(self):
        self.create()
        self.client.force_login(self.other)
        response = self.client.post(reverse('template_create'), template_data())
        self.assertEqual(response.status_code, 302)
        duplicate = self.client.post(reverse('template_create'), template_data())
        self.assertEqual(duplicate.status_code, 200)
        self.assertTrue(duplicate.context['form'].non_field_errors())

    def test_clone_stays_private_and_archive_is_reversible(self):
        response = self.client.post(reverse('template_create') + f'?from={self.public.pk}', template_data())
        self.assertEqual(response.status_code, 302)
        template = AcademicTemplate.objects.get(owner=self.owner)
        self.assertFalse(template.is_sample)
        self.assertEqual(self.client.post(reverse('template_archive', args=[template.pk])).status_code, 302)
        self.assertNotIn(template, UploadForm(user=self.owner).fields['template'].queryset)
        self.assertEqual(self.client.post(reverse('template_edit', args=[template.pk]), template_data()).status_code, 302)
        self.assertIn(template, UploadForm(user=self.owner).fields['template'].queryset)

    @patch('core.views.dispatch_order')
    def test_new_document_uses_personal_template_snapshot(self, dispatch):
        template = self.create()
        with tempfile.TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=Path(directory), USE_BLOB=False):
            response = self.client.post(reverse('new_order'), {'sample': '1', 'template': template.pk, 'submission_key': str(uuid.uuid4())})
            self.assertEqual(response.status_code, 302)
            order = Order.objects.get()
            self.assertEqual(order.template_snapshot['logo_png'], template.logo_png)
            self.assertEqual(order.template_snapshot['cover_defaults']['university'], template.institution)
            dispatch.assert_called_once()

    def test_processor_receives_snapshot_logo_and_respects_cover_switch(self):
        from processor import run
        template = self.create()
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work/'input.docx').write_bytes((Path(__file__).resolve().parents[1]/'samples/formatready-demo.docx').read_bytes())
            config = {'phase': 'format', 'rules': template.rules, 'headings': {},
                      'cover': template.cover_defaults, 'logo_png': template.logo_png}
            (work/'request.json').write_text(json.dumps(config), encoding='utf-8')
            with patch.dict('os.environ', {'FORMATREADY_ISOLATED': '0'}):
                run(work)
            self.assertTrue(json.loads((work/'response.json').read_text(encoding='utf-8'))['ok'])
            self.assertIn('word/media/formatready-logo-1.png', package(work/'formatted.docx'))
            template.rules['cover']['enabled'] = False
            format_document(work/'input.docx', work/'without-cover.docx', template.rules, {}, {}, logo=base64.b64decode(template.logo_png))
            self.assertNotIn('word/media/formatready-logo-1.png', package(work/'without-cover.docx'))
            template.rules['cover']['enabled'] = True
            with self.assertRaises(DocumentError):
                format_document(work/'input.docx', work/'bad.docx', template.rules, {}, {}, logo=b'not a PNG')

    def test_deletion_clears_private_snapshot_details_but_keeps_reusable_template(self):
        from core.storage import erase_order
        template = self.create()
        order = Order.objects.create(user=self.owner, template=template, template_snapshot=template.snapshot(),
            original_name='example.docx', original_path='test.docx', price_etb=100,
            expires_at=timezone.now()+timedelta(days=1))
        with tempfile.TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=Path(directory), USE_BLOB=False):
            erase_order(order)
        order.refresh_from_db(); template.refresh_from_db()
        self.assertNotIn('logo_png', order.template_snapshot)
        self.assertNotIn('cover_defaults', order.template_snapshot)
        self.assertTrue(template.logo_png)
