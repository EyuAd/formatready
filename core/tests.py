import hashlib
import json
import shutil
import tempfile
import uuid
import zipfile
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, SimpleTestCase, override_settings, Client
from django.urls import reverse
from django.utils import timezone
from docx import Document
from lxml import etree as E
from core.engine import inspect, format_document, package, xml, q, NS, DocumentError
from core.models import AcademicTemplate, Order, PilotSettings, PaymentAudit
from core.rules import sample_rules, validate_rules
from core.services import claim_job, process_order, set_payment
from core.storage import private_path
from scripts.make_samples import make_sample

class EngineTests(SimpleTestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
        self.source=make_sample(self.root/'fixture.docx'); self.output=self.root/'output.docx'
    def tearDown(self): self.temp.cleanup()
    def altered(self, updates):
        with zipfile.ZipFile(self.source) as z: parts={name:z.read(name) for name in z.namelist()}
        parts.update(updates)
        target=self.root/'altered.docx'
        with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
            for name,data in parts.items(): z.writestr(name,data)
        return target
    def test_preserves_rich_content_and_applies_rules(self):
        source_hash=hashlib.sha256(self.source.read_bytes()).hexdigest()
        original=package(self.source); report=inspect(self.source)
        self.assertFalse(report['blocked']); self.assertEqual(report['tables'],1); self.assertEqual(report['images'],1); self.assertEqual(report['sections'],2)
        headings={r['index']:str(r['level']) for r in report['headings']}
        result=format_document(self.source,self.output,sample_rules(),headings,{'title':'Test report','student_name':'Sample Student'})
        out=package(self.output); before=xml(original['word/document.xml']); after=xml(out['word/document.xml'])
        all_text=after.xpath('//w:t/text()',namespaces=NS)
        for text in before.xpath('//w:t/text()',namespaces=NS): self.assertIn(text,all_text)
        for name in original:
            if name.startswith('word/media/') or name in ('word/footnotes.xml','word/numbering.xml'):
                self.assertEqual(original[name],out[name],name)
        self.assertEqual(before.xpath('//*[local-name()="oMath"]/*/*/text()'),after.xpath('//*[local-name()="oMath"]/*/*/text()'))
        self.assertEqual(before.xpath('//w:tbl//w:t/text()',namespaces=NS),after.xpath('//w:tbl//w:t/text()',namespaces=NS))
        self.assertEqual(len(after.findall('.//'+q('sectPr'))),3)
        self.assertIn('TOC', ' '.join(after.xpath('//w:instrText/text()',namespaces=NS)))
        self.assertEqual(after.find('.//'+q('pgSz')).get(q('w')),'11906')
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(),source_hash)
        opened=Document(self.output)
        self.assertEqual(len(opened.tables),1); self.assertEqual(len(opened.inline_shapes),1)
        self.assertEqual(result['preview_kind'],'structure'); self.assertFalse(result['fields_updated'])
        self.assertEqual(result['output_sha256'],hashlib.sha256(self.output.read_bytes()).hexdigest())
        preview_text=' '.join(x.get('text','') for x in result['preview'])
        self.assertIn('Test report',preview_text)
        self.assertIn('This is a demonstration document',preview_text)
        styled=xml(out['word/styles.xml'])
        self.assertFalse(styled.xpath('//w:style[@w:styleId="Heading1"]/w:rPr/w:rFonts/@w:asciiTheme',namespaces=NS))
    def test_ambiguous_heading_can_be_demoted(self):
        heads=inspect(self.source)['headings']; mapping={r['index']:'0' for r in heads}
        format_document(self.source,self.output,sample_rules(),mapping,{})
        result=xml(package(self.output)['word/document.xml'])
        for p in result.find(q('body')).findall(q('p')):
            if ''.join(p.xpath('.//w:t/text()',namespaces=NS))=='1 Introduction':
                self.assertEqual(p.find('./'+q('pPr')+'/'+q('pStyle')).get(q('val')),'Normal')
    def test_untrusted_archives_and_entities_rejected(self):
        for name,value in [('../escape.xml',b'bad'),('word/evil.xml',b'<!DOCTYPE x [<!ENTITY y SYSTEM "file:///secret">]><x>&y;</x>')]:
            with self.subTest(name=name),self.assertRaises(DocumentError): package(self.altered({name:value}))
        bomb=self.altered({'word/bomb.bin':b'A'*(1024*1024)})
        with self.assertRaises(DocumentError): package(bomb)
    def test_external_linked_images_rejected_hyperlinks_preserved(self):
        parts=package(self.source); rels=xml(parts['word/_rels/document.xml.rels'])
        E.SubElement(rels,'{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',Id='evil',Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/image',Target='http://127.0.0.1/secret',TargetMode='External')
        with self.assertRaises(DocumentError): package(self.altered({'word/_rels/document.xml.rels':E.tostring(rels)}))
    def test_tracked_changes_manual_review(self):
        root=xml(package(self.source)['word/document.xml']); root.find(q('body')).insert(0,E.Element(q('ins')))
        path=self.altered({'word/document.xml':E.tostring(root)})
        self.assertTrue(inspect(path)['blocked'])
        with self.assertRaises(DocumentError): format_document(path,self.output,sample_rules(),{},{})
    def test_template_rules_validation(self):
        rules=sample_rules(); rules['page']['margins_cm']['left']=-1
        with self.assertRaises(ValidationError): validate_rules(rules)

    def test_existing_footer_text_and_page_fields(self):
        doc=Document(self.source);doc.sections[0].footer.paragraphs[0].text='Existing footer content';doc.save(self.source)
        format_document(self.source,self.output,sample_rules(),{},{})
        parts=package(self.output)
        footers=[xml(data) for name,data in parts.items() if name.startswith('word/footer') and name.endswith('.xml')]
        existing=next(f for f in footers if 'Existing footer content' in ''.join(f.xpath('//w:t/text()',namespaces=NS)))
        self.assertIn('PAGE',' '.join(existing.xpath('//w:instrText/text()',namespaces=NS)))

    def test_external_field_in_footer_is_rejected(self):
        dangerous=b'<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:instrText> INCLUDETEXT https://example.com </w:instrText></w:r></w:p></w:ftr>'
        with self.assertRaises(DocumentError):package(self.altered({'word/footerUnsafe.xml':dangerous}))

class WorkflowTests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
        self.override=override_settings(MEDIA_ROOT=self.root/'private',DOCUMENT_SANDBOX='local',DEBUG=True)
        self.override.enable()
        self.user=User.objects.create_user('student',password='Test-only-LongPassword48')
        self.other=User.objects.create_user('other',password='Test-only-LongPassword48')
        self.admin=User.objects.create_superuser('administrator','admin@example.test','Test-only-LongPassword48')
        self.template=AcademicTemplate.objects.create(name='Sample',version='1.0',is_sample=True,review_status='reviewed',rules=sample_rules())
        self.source=make_sample(self.root/'sample.docx'); self.client.force_login(self.user)
    def tearDown(self):
        self.override.disable(); self.temp.cleanup()
    def upload(self, key=None):
        key=key or uuid.uuid4()
        response=self.client.post(reverse('new_order'),{'template':self.template.pk,'submission_key':str(key),
            'document':SimpleUploadedFile('sample.docx',self.source.read_bytes())})
        self.assertEqual(response.status_code,302)
        return Order.objects.get(submission_key=key)
    def ready(self):
        order=self.upload(); process_order(claim_job()); order.refresh_from_db(); self.assertEqual(order.status,'headings')
        payload={'title':'Sample title','student_name':'Sample Student','confirm_headings':'on'}
        payload.update({'heading_'+x['index']:str(x['level']) for x in order.inspection['headings']})
        response=self.client.post(reverse('headings',args=[order.pk]),payload); self.assertEqual(response.status_code,302)
        process_order(claim_job()); order.refresh_from_db(); self.assertEqual(order.status,'ready',order.error_message)
        return order
    def test_complete_workflow_and_payment_gate(self):
        order=self.ready()
        self.assertEqual(self.client.get(reverse('order',args=[order.pk])).status_code,200)
        self.assertEqual(self.client.get(reverse('payment',args=[order.pk])).status_code,200)
        link=reverse('download',args=[order.pk,'docx'])
        self.assertEqual(self.client.get(link).status_code,403)
        self.client.post(reverse('payment',args=[order.pk]),{'transfer_reference':'DEMO-TRANSFER','confirm':'on'})
        order.refresh_from_db();self.assertEqual(order.payment_status,'pending');self.assertEqual(self.client.get(link).status_code,403)
        with self.assertRaises(PermissionError):set_payment(order.pk,self.user,'paid','not authorized')
        set_payment(order.pk,self.admin,'paid','Demo verification, no real money.')
        download=self.client.get(link);self.assertEqual(download.status_code,200)
        content=b''.join(download.streaming_content);self.assertEqual(hashlib.sha256(content).hexdigest(),order.result['output_sha256'])
        self.assertEqual(self.client.get(reverse('download',args=[order.pk,'pdf'])).status_code,403)
        self.assertEqual(PaymentAudit.objects.filter(order=order,new_status='paid').count(),1)
        set_payment(order.pk,self.admin,'paid','repeat');self.assertEqual(PaymentAudit.objects.filter(order=order,new_status='paid').count(),1)
    def test_other_users_cannot_access_files_or_preview(self):
        order=self.ready(); self.client.force_login(self.other)
        for name,args in [('order',[order.pk]),('status',[order.pk]),('download',[order.pk,'original']),('download',[order.pk,'docx']),('preview_page',[order.pk,0]),('delete',[order.pk])]:
            self.assertEqual(self.client.get(reverse(name,args=args)).status_code,404)
    def test_duplicate_upload_and_processing_are_safe(self):
        key=uuid.uuid4();order=self.upload(key);self.upload(key);self.assertEqual(Order.objects.count(),1)
        job=claim_job();self.assertIsNone(claim_job());process_order(job)
        self.client.post(reverse('retry',args=[order.pk]));order.refresh_from_db();self.assertEqual(order.status,'headings')
        self.assertIsNone(claim_job())
    def test_template_snapshot_and_retention(self):
        order=self.ready();self.template.rules['body']['size_pt']=14;self.template.save();order.refresh_from_db()
        self.assertEqual(order.template_snapshot['rules']['body']['size_pt'],12)
        Order.objects.filter(pk=order.pk).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.client.get(reverse('download',args=[order.pk,'original'])).status_code,404)
        self.assertEqual(self.client.get(reverse('order',args=[order.pk])).status_code,410)
        from django.core.management import call_command
        call_command('purge_documents');order.refresh_from_db();self.assertEqual(order.status,'deleted')
        self.assertFalse(private_path(str(order.pk)).exists())
    def test_delete_and_worker_race_cannot_restore_state(self):
        order=self.upload();job=claim_job()
        self.client.post(reverse('delete',args=[order.pk]),{'confirm':'yes'})
        process_order(job);order.refresh_from_db();self.assertEqual(order.status,'deleted');self.assertEqual(order.result,{})
    def test_worker_failure_and_retry(self):
        order=self.upload()
        with patch('core.services.subprocess.run',side_effect=OSError('unavailable')):process_order(claim_job())
        order.refresh_from_db();self.assertEqual(order.status,'failed')
        self.client.post(reverse('retry',args=[order.pk]));self.client.post(reverse('retry',args=[order.pk]))
        process_order(claim_job());order.refresh_from_db();self.assertEqual(order.status,'headings')
        self.assertEqual(Order.objects.count(),1)
    def test_real_payment_disabled_and_staff_audit(self):
        order=self.ready();Order.objects.filter(pk=order.pk).update(is_demo=False)
        self.client.post(reverse('payment',args=[order.pk]),{'transfer_reference':'REAL-REF','confirm':'on'})
        order.refresh_from_db();self.assertEqual(order.payment_status,'unpaid')
        self.assertEqual(self.client.get(reverse('staff_dashboard')).status_code,403)
        self.client.force_login(self.admin)
        response=self.client.post(reverse('verify',args=[order.pk]),{'decision':'paid','note':'Verified independently'})
        self.assertEqual(response.status_code,200);order.refresh_from_db();self.assertNotEqual(order.payment_status,'paid')
    def test_public_pages_and_account_flow(self):
        self.client.logout()
        for name in ('home','templates','privacy','login','signup'):
            self.assertEqual(self.client.get(reverse(name)).status_code,200)
        self.assertEqual(self.client.get(reverse('template',args=[self.template.pk])).status_code,200)
        self.assertEqual(self.client.get(reverse('new_order')).status_code,302)
        response=self.client.post(reverse('signup'),{'username':'newstudent','email':'sample@example.test','password1':'Another-LongPassword37','password2':'Another-LongPassword37'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.client.get(reverse('new_order')).status_code,200)
    def test_csrf_and_unsafe_file_input(self):
        secure=Client(enforce_csrf_checks=True);secure.force_login(self.user)
        self.assertEqual(secure.post(reverse('new_order'),{}).status_code,403)
        response=self.client.post(reverse('new_order'),{'template':self.template.pk,'submission_key':str(uuid.uuid4()),'document':SimpleUploadedFile('fake.docx',b'not a zip'*30)})
        self.assertEqual(response.status_code,200);self.assertFalse(Order.objects.exists())

    def test_private_guidelines_and_reviewed_template_validation(self):
        self.template.source_guideline=SimpleUploadedFile('guideline.pdf',b'%PDF-synthetic-guideline')
        self.template.save()
        url=reverse('guideline_download',args=[self.template.pk])
        self.assertEqual(self.client.get(url).status_code,403)
        self.client.force_login(self.admin);response=self.client.get(url)
        self.assertEqual(response.status_code,200);self.assertEqual(b''.join(response.streaming_content),b'%PDF-synthetic-guideline')
        real=AcademicTemplate(name='Institutional rules',institution='Supplied institution',is_sample=False,review_status='reviewed',rules=sample_rules())
        with self.assertRaises(ValidationError):real.full_clean()

class ConversionTests(SimpleTestCase):
    def test_conversion_failure_disables_pdf_and_keeps_docx(self):
        import processor
        with tempfile.TemporaryDirectory() as temp:
            work=Path(temp);make_sample(work/'input.docx')
            (work/'request.json').write_text(json.dumps({'phase':'format','rules':sample_rules(),'headings':{},'cover':{}}))
            with patch.dict('os.environ',{'FORMATREADY_ISOLATED':'1'}),patch('processor.shutil.which',return_value='/usr/bin/libreoffice'),patch('processor.subprocess.run',side_effect=OSError('conversion failed')):
                processor.run(work)
            result=json.loads((work/'response.json').read_text())
            self.assertTrue(result['ok']);self.assertEqual(result['result']['pdf_status'],'failed');self.assertEqual(result['result']['preview_kind'],'structure')
            self.assertTrue((work/'formatted.docx').exists())
