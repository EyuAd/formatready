from datetime import timedelta
from django.contrib.auth.models import User, Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from core.models import AcademicTemplate, Order, PaymentAudit
from core.rules import sample_rules

class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student=User.objects.create_user('workspace-student',first_name='Hana')
        cls.other=User.objects.create_user('workspace-other')
        cls.admin=User.objects.create_superuser('workspace-admin','admin@example.invalid','Test-only-password48')
        cls.template=AcademicTemplate.objects.create(name='Reviewed sample',review_status='reviewed',is_sample=True,rules=sample_rules())
        cls.draft=AcademicTemplate.objects.create(name='Draft rules',rules=sample_rules())
        cls.order=Order.objects.create(user=cls.student,template=cls.template,template_snapshot=cls.template.snapshot(),original_name='Research proposal.docx',original_path='synthetic/original.docx',price_etb=150,status='ready',payment_status='pending',expires_at=timezone.now()+timedelta(days=30))
        cls.secret=Order.objects.create(user=cls.other,template=cls.template,template_snapshot=cls.template.snapshot(),original_name='Other private document.docx',original_path='synthetic/other.docx',price_etb=150,expires_at=timezone.now()+timedelta(days=30))
    def setUp(self):
        self.client.force_login(self.student)
    def test_library_filters_keep_ownership(self):
        response=self.client.get(reverse('documents'),{'q':'Research','status':'ready','sort':'name'})
        self.assertEqual(list(response.context['orders']),[self.order])
        self.assertNotContains(response,self.secret.original_name)
        self.assertEqual(len(self.client.get(reverse('documents'),{'status':'paid'}).context['orders']),0)
    def test_admin_routes_and_navigation_permissions(self):
        routes=['staff_dashboard','staff_documents','staff_payments','staff_templates','staff_users','staff_audit','staff_settings']
        for name in routes:
            with self.subTest(route=name):
                self.assertEqual(self.client.get(reverse(name)).status_code,403)
        self.client.force_login(self.admin)
        for name in routes:
            with self.subTest(route=name):
                self.assertEqual(self.client.get(reverse(name)).status_code,200)
        self.admin.is_superuser=False
        self.admin.user_permissions.add(Permission.objects.get(codename='view_order',content_type__app_label='core'))
        self.admin.save()
        response=self.client.get(reverse('staff_dashboard'))
        self.assertEqual([n['label'] for n in response.context['navigation']],['Overview','Documents','Payments'])
    def test_draft_rules_visible_only_to_template_reviewers(self):
        self.assertEqual(self.client.get(reverse('template',args=[self.draft.pk])).status_code,404)
        self.assertEqual(self.client.get(reverse('staff_template',args=[self.draft.pk])).status_code,403)
        self.client.force_login(self.admin)
        response=self.client.get(reverse('staff_template',args=[self.draft.pk]))
        self.assertEqual(response.status_code,200)
        self.assertNotContains(response,'Use this template')
    def test_verification_requires_view_and_change_before_mutation(self):
        self.student.user_permissions.add(Permission.objects.get(codename='change_order',content_type__app_label='core'))
        payload={'decision':'paid','independent_check':'yes','note':'Demonstration approval; no real funds.'}
        self.assertEqual(self.client.post(reverse('verify',args=[self.order.pk]),payload).status_code,403)
        self.student.user_permissions.add(Permission.objects.get(codename='view_order',content_type__app_label='core'))
        self.assertEqual(self.client.post(reverse('verify',args=[self.order.pk]),payload).status_code,403)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status,'pending')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse('verify',args=[self.order.pk]),payload).status_code,302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.payment_status,'paid')
        self.assertEqual(PaymentAudit.objects.filter(order=self.order,new_status='paid').count(),1)
    def test_account_form_cannot_change_permissions(self):
        response=self.client.post(reverse('account'),{'first_name':'Updated','last_name':'Student','email':'student@example.invalid','is_superuser':'on'})
        self.assertEqual(response.status_code,302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.first_name,'Updated')
        self.assertFalse(self.student.is_superuser)
    def test_settings_validation(self):
        self.client.force_login(self.admin)
        response=self.client.post(reverse('staff_settings'),{'price_etb':'150','retention_days':'30','payments_enabled':'on','payment_instructions':''})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.context['form'].errors)


    def test_overview_counts_and_expiry_are_owner_scoped(self):
        Order.objects.filter(pk=self.order.pk).update(status='headings', expires_at=timezone.now()+timedelta(days=1))
        Order.objects.filter(pk=self.secret.pk).update(status='headings', expires_at=timezone.now()+timedelta(days=1))
        response=self.client.get(reverse('overview'))
        self.assertEqual(response.context['workspace']['attention'],1)
        self.assertEqual(list(response.context['workspace']['expiring']),[Order.objects.get(pk=self.order.pk)])
        self.assertNotContains(response,self.secret.original_name)

    def test_start_guide_only_recommends_public_reviewed_templates(self):
        public=AcademicTemplate.objects.create(name='Public research',catalog_key='research-paper',review_status='reviewed',is_general=True)
        self.client.logout()
        response=self.client.get(reverse('start_guide'),{'purpose':'research'})
        self.assertEqual(list(response.context['suggestions']),[public])
        self.assertContains(response,'Preview &amp; examples')
        public.review_status='disabled'; public.save()
        self.assertEqual(len(self.client.get(reverse('start_guide'),{'purpose':'research'}).context['suggestions']),0)
        self.assertIsNone(self.client.get(reverse('start_guide'),{'purpose':'unknown'}).context['selected'])
