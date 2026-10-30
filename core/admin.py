from django.contrib import admin
from django import forms
from django.utils.html import format_html
from django.urls import reverse
from .models import AcademicTemplate, PilotSettings, Order, PaymentAudit

admin.site.site_header = 'FormatReady administration'
admin.site.site_title = 'FormatReady'
admin.site.index_title = 'Templates, orders & pilot settings'

@admin.register(AcademicTemplate)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ['name','category','institution','department','version','review_status','is_general','is_sample','owner']
    list_filter = ['review_status','is_general','is_sample','category']
    search_fields = ['name','institution','department','description']
    readonly_fields = ['download_source','catalog_key','owner','cover_defaults']
    exclude = ['logo_png']
    def download_source(self, obj):
        if obj and obj.source_guideline:
            return format_html('<a href="{}">Download attached source guideline</a>',reverse('guideline_download',args=[obj.pk]))
        return 'No source attached'
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name=='source_guideline':
            kwargs['widget']=forms.FileInput
        return super().formfield_for_dbfield(db_field,request,**kwargs)

@admin.register(PilotSettings)
class SettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not PilotSettings.objects.exists() and super().has_add_permission(request)
    def has_delete_permission(self, request, obj=None):
        return False

class AuditInline(admin.TabularInline):
    model = PaymentAudit
    extra = 0
    readonly_fields = ['actor','previous_status','new_status','note','created_at']
    can_delete = False
    def has_add_permission(self, request, obj=None):
        return False

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['reference','user','original_name','status','payment_status','is_demo','review_requested','created_at']
    list_filter = ['status','payment_status','is_demo','review_requested']
    search_fields = ['id','user__username','transfer_reference']
    readonly_fields = [f.name for f in Order._meta.fields if f.name not in ('review_requested',)] + ['verify_link']
    inlines = [AuditInline]
    def verify_link(self, obj):
        return format_html('<a href="{}">Review payment in verification dashboard</a>', reverse('verify',args=[obj.pk]))
    def has_add_permission(self, request):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(PaymentAudit)
class AuditAdmin(admin.ModelAdmin):
    list_display = ['order','actor','previous_status','new_status','created_at']
    readonly_fields = [f.name for f in PaymentAudit._meta.fields]
    def has_add_permission(self, request):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
    def has_change_permission(self, request, obj=None):
        return False
