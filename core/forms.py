from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import AcademicTemplate, PilotSettings
from .rules import COVER_FIELDS

class SignupForm(UserCreationForm):
    email = forms.EmailField(required=True)
    class Meta:
        model = User
        fields = ['username','email','password1','password2']

class UploadForm(forms.Form):
    template = forms.ModelChoiceField(queryset=AcademicTemplate.objects.none(), empty_label=None, label='Formatting template')
    document = forms.FileField(required=False, label='Word document')
    submission_key = forms.UUIDField(widget=forms.HiddenInput)
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['template'].queryset = AcademicTemplate.objects.filter(review_status='reviewed')
        self.fields['document'].widget.attrs.update(accept='.docx', id='document-input')

class CoverForm(forms.Form):
    def __init__(self, *args, rules, **kwargs):
        super().__init__(*args, **kwargs)
        if rules['cover']['enabled']:
            for key in rules['cover']['fields']:
                self.fields[key] = forms.CharField(label=COVER_FIELDS[key], max_length=200,
                    required=key in rules['cover']['required_fields'],
                    widget=forms.DateInput(attrs={'type':'date'}) if key == 'submission_date' else forms.TextInput())

class PaymentForm(forms.Form):
    transfer_reference = forms.CharField(max_length=120, min_length=4, label='Transfer reference')
    confirm = forms.BooleanField(label='I understand that an administrator must verify my payment before downloads unlock.')

class ReviewForm(forms.Form):
    note = forms.CharField(label='What should we check?', max_length=500, widget=forms.Textarea(attrs={'rows':3}))

class AccountForm(forms.ModelForm):
    email = forms.EmailField(required=True)
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

class SettingsForm(forms.ModelForm):
    class Meta:
        model = PilotSettings
        fields = ['price_etb', 'retention_days', 'demo_mode', 'payments_enabled', 'payment_instructions']
        widgets = {'payment_instructions': forms.Textarea(attrs={'rows':5})}
