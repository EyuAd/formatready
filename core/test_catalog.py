import io
import importlib
from copy import deepcopy
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, SimpleTestCase
from django.contrib.auth.models import User
from django.urls import reverse
from django.apps import apps
from django.db import connection
from core.catalog import entries
from core.engine import inspect, package, xml, NS
from core.models import AcademicTemplate
from core.rules import validate_rules
from core.forms import CoverForm


class CatalogAssetTests(SimpleTestCase):
    def test_institution_details_are_available_for_new_uploads(self):
        form = CoverForm(rules=entries()[0]['rules'])
        self.assertEqual(list(form.fields), ['university', 'faculty', 'department', 'programme', 'title', 'student_name', 'student_id', 'supervisor', 'submission_date'])
        self.assertTrue(form.fields['university'].required)
        self.assertEqual(form.fields['university'].label, 'Institution name')
        self.assertFalse(CoverForm({'title': 'My report', 'student_name': 'Student'}, rules=entries()[0]['rules']).is_valid())
        self.assertTrue(CoverForm({'title': 'My report', 'student_name': 'Student', 'university': 'My institution'}, rules=entries()[0]['rules']).is_valid())

    def test_all_thirty_templates_have_valid_rules_and_matching_downloads(self):
        self.assertEqual(len(entries()), 30)
        self.assertEqual(len({e['key'] for e in entries()}), 30)
        for entry in entries():
            with self.subTest(template=entry['key']):
                validate_rules(entry['rules'])
                root = settings.BASE_DIR / 'static/catalog/v1' / entry['key']
                for kind in ('starter', 'example'):
                    path = root / f'{kind}.docx'
                    self.assertFalse(inspect(path)['blocked'])
                    parts = package(path)
                    doc = xml(parts['word/document.xml'])
                    text = ' '.join(doc.xpath('//w:t/text()', namespaces=NS))
                    self.assertTrue(entry['rules']['cover']['enabled'])
                    self.assertTrue(entry['rules']['toc'])
                    self.assertIn('[Institution name]' if kind == 'starter' else 'Example Institute of Higher Learning', text)
                    for label in ('Programme:', 'Registration number:', 'Supervisor:', 'Submission date:'):
                        self.assertIn(label, text)
                    self.assertIn('EDITABLE STARTER' if kind == 'starter' else 'ILLUSTRATIVE EXAMPLE', text)
                    self.assertIn('How to use this starter' if kind == 'starter' else 'About this example', text)
                    self.assertIn('Table of contents', text)
                    self.assertTrue(any('TOC ' in instruction for instruction in doc.xpath('//w:instrText/text()', namespaces=NS)))
                    self.assertEqual(len(doc.xpath('//w:hyperlink[@w:anchor]', namespaces=NS)), len(entry['sections']) + int(kind == 'starter' or not entry.get('omit_source_note')))
                    self.assertIn('nextPage', doc.xpath('//w:sectPr/w:type/@w:val', namespaces=NS))
                    for paragraph in doc.xpath('//w:p[w:pPr]', namespaces=NS):
                        self.assertEqual(paragraph[0].tag, '{' + NS['w'] + '}pPr')
                    for section in entry['sections']:
                        self.assertIn(section['heading'], text)
                        if kind == 'example':
                            self.assertIn(section['example'], text)
                    widths = doc.xpath('//w:sectPr/w:pgSz/@w:w', namespaces=NS)
                    self.assertEqual(widths[-1], '11906' if entry['rules']['page']['size'] == 'A4' else '12240')
                self.assertTrue((root / 'example.pdf').read_bytes().startswith(b'%PDF-'))
                self.assertTrue((root / 'preview.jpg').read_bytes().startswith(b'\xff\xd8'))


class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_catalog', stdout=io.StringIO())
        cls.draft = AcademicTemplate.objects.create(name='Private draft', review_status='draft')

    def test_seed_is_idempotent_and_preserves_admin_edits(self):
        template = AcademicTemplate.objects.get(catalog_key='lab-report')
        template.description = 'Administrator description'
        template.review_status = 'disabled'
        template.save()
        call_command('seed_catalog', stdout=io.StringIO())
        template.refresh_from_db()
        self.assertEqual(AcademicTemplate.objects.filter(is_general=True).count(), 30)
        self.assertEqual(template.description, 'Administrator description')
        self.assertEqual(template.review_status, 'disabled')

    def test_front_matter_upgrade_preserves_admin_edits_and_availability(self):
        original_fields = ['student_name', 'student_id', 'university', 'department', 'title', 'supervisor', 'submission_date']
        for key in ('lab-report', 'internship-report'):
            template = AcademicTemplate.objects.get(catalog_key=key)
            template.version = '1.0'
            template.rules['cover'] = {'enabled': False, 'required_fields': ['title', 'student_name'], 'fields': original_fields}
            template.rules['toc'] = False
            if key == 'internship-report':
                template.rules['body']['size_pt'] = 13
            template.review_status = 'disabled'
            template.description = 'Administrator description'
            template.save()
        migration = importlib.import_module('core.migrations.0004_catalog_front_matter')
        from types import SimpleNamespace
        migration.upgrade(apps, SimpleNamespace(connection=connection))
        migrated = AcademicTemplate.objects.get(catalog_key='lab-report')
        self.assertEqual(migrated.version, '1.1')
        self.assertTrue(migrated.rules['toc'])
        self.assertIn('university', migrated.rules['cover']['required_fields'])
        self.assertEqual(migrated.description, 'Administrator description')
        self.assertEqual(migrated.review_status, 'disabled')
        edited = AcademicTemplate.objects.get(catalog_key='internship-report')
        self.assertEqual(edited.version, '1.0')
        self.assertFalse(edited.rules['toc'])
        self.assertEqual(edited.rules['body']['size_pt'], 13)

    def test_search_filters_and_pagination(self):
        response = self.client.get(reverse('templates'))
        self.assertEqual(response.context['page_obj'].paginator.count, 30)
        self.assertEqual(len(response.context['templates']), 9)
        self.assertNotContains(response, 'Private draft')
        response = self.client.get(reverse('templates'), {'q': 'paper', 'paper': 'Letter', 'institution': 'general'})
        self.assertEqual({t.catalog_key for t in response.context['templates']}, {'research-paper', 'conference-paper'})
        response = self.client.get(reverse('templates'), {'category': 'Professional practice', 'paper': 'A4'})
        self.assertEqual(response.context['page_obj'].paginator.count, 5)
        response = self.client.get(reverse('templates'), {'q': 'zz-unmatched'})
        self.assertContains(response, 'No templates match these filters')
        response = self.client.get(reverse('templates'), {'page': 'not-a-page'})
        self.assertEqual(response.context['page_obj'].number, 1)
        response = self.client.get(reverse('templates'), {'institution': 'general', 'page': 2})
        self.assertContains(response, 'institution=general&amp;page=3')

    def test_institution_department_filters_do_not_expose_drafts(self):
        AcademicTemplate.objects.create(name='Local rules', institution='Example University', department='Physics', review_status='reviewed')
        response = self.client.get(reverse('templates'), {'institution': 'Example University', 'department': 'Physics'})
        self.assertEqual(response.context['page_obj'].paginator.count, 1)
        self.assertContains(response, 'Local rules')
        self.assertEqual(self.client.get(reverse('template', args=[self.draft.pk])).status_code, 404)

    def test_detail_and_upload_labels_are_truthful(self):
        template = AcademicTemplate.objects.get(catalog_key='undergraduate-thesis')
        response = self.client.get(reverse('template', args=[template.pk]))
        self.assertContains(response, 'Download Word starter')
        self.assertContains(response, 'fictional scenarios')
        user = User.objects.create_user('catalog-user', password='test-only-password')
        self.client.force_login(user)
        response = self.client.get(reverse('new_order'), {'template': template.pk})
        self.assertEqual(response.context['template'], template)
        self.assertContains(response, 'General-purpose')
        self.assertNotContains(response, 'Reviewed from administrator-supplied guidelines.')
        self.assertTrue(template.snapshot()['is_general'])

    def test_rules_edits_hide_stale_assets_and_institutional_validation_remains(self):
        template = AcademicTemplate.objects.get(catalog_key='lab-report')
        self.assertIsNotNone(template.catalog_assets)
        template.rules = deepcopy(template.rules)
        template.rules['body']['size_pt'] = 13
        self.assertIsNone(template.catalog_assets)
        template.institution = 'Unverified University'
        with self.assertRaises(ValidationError):
            template.full_clean()
        template.is_general = False
        with self.assertRaises(ValidationError):
            template.full_clean()
