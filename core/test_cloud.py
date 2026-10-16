import json
import uuid
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth.models import User
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from core.models import AcademicTemplate, Order, UploadIntent
from core.rules import sample_rules

@override_settings(USE_BLOB=True, USE_VERCEL_QUEUE=True, BLOB_BRIDGE_SECRET='test-only')
class DirectUploadTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner')
        self.other = User.objects.create_user(username='other')
        self.template = AcademicTemplate.objects.create(name='Sample', is_sample=True,
            review_status='reviewed', rules=sample_rules())
        self.client.force_login(self.owner)
        self.data = {'submission_key': str(uuid.uuid4()), 'size': 5000000,
                     'name': 'large.docx', 'template': self.template.pk}

    def prepare(self):
        response = self.client.post('/uploads/prepare/', self.data, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_upload_grant_does_not_create_order_or_allow_other_user(self):
        grant = self.prepare()
        self.assertFalse(Order.objects.exists())
        self.client.force_login(self.other)
        self.assertEqual(self.client.post('/uploads/finish/', {'intent': grant['intent']}, content_type='application/json').status_code, 404)
        self.assertEqual(self.client.post('/uploads/prepare/', self.data, content_type='application/json').status_code, 404)

    @patch('core.uploads.dispatch_order')
    @patch('core.uploads.write_private')
    @patch('core.uploads.read_private')
    def test_finalize_is_idempotent_and_copies_source_outside_browser_grant(self, read, write, dispatch):
        grant = self.prepare()
        read.return_value = b'PK\x03\x04' + b'x' * (self.data['size'] - 4)
        body = {'intent': grant['intent']}
        first = self.client.post('/uploads/finish/', body, content_type='application/json')
        second = self.client.post('/uploads/finish/', body, content_type='application/json')
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), second.json())
        self.assertEqual(Order.objects.count(), 1)
        order = Order.objects.get()
        self.assertFalse(order.original_path.startswith('pending/'))
        self.assertEqual(write.call_count, 1)
        self.assertEqual(dispatch.call_count, 1)
        self.assertEqual(self.client.get(f'/documents/{order.pk}/download/docx/').status_code, 403)

    @patch('core.uploads.read_private')
    def test_expired_intent_never_reads_or_creates_document(self, read):
        grant = self.prepare()
        UploadIntent.objects.filter(pk=grant['intent']).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.client.post('/uploads/finish/', {'intent':grant['intent']}, content_type='application/json').status_code, 410)
        read.assert_not_called()
        self.assertFalse(Order.objects.exists())

    @patch('core.uploads.write_private')
    @patch('core.uploads.read_private', return_value=b'PK\x03\x04bad-size')
    def test_incomplete_upload_never_becomes_an_order(self, read, write):
        grant=self.prepare()
        self.assertEqual(self.client.post('/uploads/finish/', {'intent':grant['intent']}, content_type='application/json').status_code, 400)
        write.assert_not_called()
        self.assertFalse(Order.objects.exists())

    def test_retention_requires_configured_secret(self):
        self.assertEqual(self.client.get('/internal/retention/').status_code, 403)

class QueueSubscriberTests(TransactionTestCase):
    def test_async_delivery_claims_once_and_ignores_completed_duplicate(self):
        import asyncio
        from core.subscribers import process_document
        owner = User.objects.create_user(username='queue-owner')
        template = AcademicTemplate.objects.create(name='Queue sample', is_sample=True,
            review_status='reviewed', rules=sample_rules())
        order = Order.objects.create(user=owner, template=template, template_snapshot=template.snapshot(),
            submission_key=uuid.uuid4(), original_name='sample.docx', original_path='sample/original.docx',
            original_sha256='a' * 64, price_etb=100, expires_at=timezone.now()+timedelta(days=1))
        def complete(job):
            self.assertEqual(job.status, 'processing')
            self.assertIsNotNone(job.lease_token)
            Order.objects.filter(pk=job.pk, lease_token=job.lease_token).update(status='headings', lease_token=None)
        with patch('core.services.process_order', side_effect=complete) as process:
            payload = {'order_id': str(order.pk), 'phase': 'inspect'}
            asyncio.run(process_document(payload))
            asyncio.run(process_document(payload))
            self.assertEqual(process.call_count, 1)
        order.refresh_from_db()
        self.assertEqual(order.status, 'headings')
