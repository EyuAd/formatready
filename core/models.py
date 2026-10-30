import uuid
from copy import deepcopy
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from .rules import sample_rules, validate_rules

def guideline_path(instance, filename):
    return f'guidelines/{uuid.uuid4().hex}.bin'

class AcademicTemplate(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name='personal_templates')
    cover_defaults = models.JSONField(default=dict, blank=True)
    logo_png = models.TextField(blank=True, editable=False)
    name = models.CharField(max_length=140)
    institution = models.CharField(max_length=160, blank=True)
    department = models.CharField(max_length=160, blank=True)
    document_types = models.JSONField(default=list)
    version = models.CharField(max_length=30, default='1.0')
    review_status = models.CharField(max_length=16, choices=[('draft','Draft'),('reviewed','Reviewed'),('disabled','Disabled')], default='draft')
    is_sample = models.BooleanField(default=False)
    is_general = models.BooleanField(default=False)
    catalog_key = models.SlugField(max_length=80, unique=True, null=True, blank=True, editable=False)
    category = models.CharField(max_length=60, blank=True)
    description = models.TextField(blank=True)
    source_guideline = models.FileField(upload_to=guideline_path, blank=True)
    source_notes = models.TextField(blank=True)
    rules = models.JSONField(default=sample_rules, validators=[validate_rules])
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['name','institution','department','version'], condition=models.Q(owner__isnull=True), name='unique_public_template_version'),
            models.UniqueConstraint(fields=['owner','name'], condition=models.Q(owner__isnull=False), name='unique_personal_template_name'),
        ]
    def clean(self):
        validate_rules(self.rules)
        if self.owner_id and (self.is_sample or self.is_general or self.catalog_key):
            raise ValidationError('Personal templates cannot be catalog or demonstration templates.')
        if self.source_guideline and self.source_guideline.size > 20 * 1024 * 1024:
            raise ValidationError('Source guidelines must be no larger than 20 MB.')
        if self.is_general and (self.institution or self.is_sample):
            raise ValidationError('General-purpose templates cannot claim an institution or be demonstration templates.')
        if self.review_status == 'reviewed' and not (self.owner_id or self.is_sample or self.is_general) and (not self.source_guideline or not self.institution):
            raise ValidationError('Reviewed institutional templates need an institution and an attached source guideline.')
    def snapshot(self):
        return deepcopy({'name': self.name, 'institution': self.institution, 'department': self.department,
                'version': self.version, 'is_sample': self.is_sample, 'is_general': self.is_general, 'rules': self.rules,
                'document_types': self.document_types, 'cover_defaults': self.cover_defaults, 'logo_png': self.logo_png})
    @property
    def label(self):
        if self.owner_id:
            return 'Personal template — check your department’s requirements.'
        if self.is_sample:
            return 'Demonstration template — not university approved.'
        if self.is_general:
            return 'General-purpose — check your department’s requirements.'
        return 'Reviewed from administrator-supplied guidelines.'
    @property
    def catalog_assets(self):
        from .catalog import assets_for
        return assets_for(self)
    @classmethod
    def available_to(cls, user):
        visible = models.Q(owner__isnull=True)
        if user is not None and user.is_authenticated:
            visible |= models.Q(owner=user)
        return cls.objects.filter(visible, review_status='reviewed')
    def __str__(self):
        return f'{self.name} · v{self.version}'

class PilotSettings(models.Model):
    price_etb = models.DecimalField(max_digits=9, decimal_places=2, default=150)
    demo_mode = models.BooleanField(default=True, help_text='All new orders are demonstration orders. No real money should be transferred.')
    payments_enabled = models.BooleanField(default=False)
    payment_instructions = models.TextField(blank=True, help_text='Verified recipient, bank or provider, account, and student instructions. Never enter examples for real payments.')
    retention_days = models.PositiveIntegerField(default=30)
    def clean(self):
        if self.price_etb < 0 or not 1 <= self.retention_days <= 365:
            raise ValidationError('Price must be nonnegative; retention must be 1–365 days.')
        if self.payments_enabled and not self.payment_instructions.strip():
            raise ValidationError('Enter legitimate payment instructions before enabling payment submissions.')
    def save(self, *args, **kwargs):
        self.pk = 1
        self.full_clean()
        return super().save(*args, **kwargs)
    @classmethod
    def current(cls):
        return cls.objects.get_or_create(pk=1)[0]
    def __str__(self):
        return 'Pilot pricing, payments & retention'

class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    template = models.ForeignKey(AcademicTemplate, on_delete=models.PROTECT)
    template_snapshot = models.JSONField()
    submission_key = models.UUIDField(unique=True, default=uuid.uuid4)
    original_name = models.CharField(max_length=180)
    original_path = models.CharField(max_length=260)
    original_sha256 = models.CharField(max_length=64)
    price_etb = models.DecimalField(max_digits=9, decimal_places=2)
    is_demo = models.BooleanField(default=True)
    status = models.CharField(max_length=20, default='queued', choices=[(v,v.replace('_',' ').title()) for v in ('queued','processing','headings','manual_review','ready','failed','deleted')])
    phase = models.CharField(max_length=10, default='inspect')
    payment_status = models.CharField(max_length=12, default='unpaid', choices=[('unpaid','Unpaid'),('pending','Pending verification'),('paid','Verified'),('rejected','Rejected')])
    transfer_reference = models.CharField(max_length=120, blank=True)
    payment_note = models.CharField(max_length=240, blank=True)
    inspection = models.JSONField(default=dict)
    heading_map = models.JSONField(default=dict)
    cover_data = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    error_code = models.CharField(max_length=60, blank=True)
    error_message = models.CharField(max_length=300, blank=True)
    attempt = models.PositiveIntegerField(default=0)
    lease_token = models.UUIDField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField()
    review_requested = models.BooleanField(default=False)
    review_note = models.CharField(max_length=500, blank=True)
    class Meta:
        ordering = ['-created_at']
    @property
    def reference(self):
        return 'FR-' + self.id.hex[:12].upper()
    def __str__(self):
        return self.reference

class PaymentAudit(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payment_audit')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    previous_status = models.CharField(max_length=12)
    new_status = models.CharField(max_length=12)
    note = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)

class AccessAttempt(models.Model):
    key = models.CharField(max_length=64, unique=True)
    count = models.PositiveIntegerField(default=0)
    window_start = models.DateTimeField()

class UploadIntent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    template = models.ForeignKey(AcademicTemplate, on_delete=models.PROTECT)
    submission_key = models.UUIDField(unique=True)
    original_name = models.CharField(max_length=180)
    size = models.PositiveIntegerField()
    expires_at = models.DateTimeField()
    order = models.OneToOneField(Order, null=True, blank=True, on_delete=models.SET_NULL)

    @property
    def pathname(self):
        return f'pending/{self.id}/original.docx'
