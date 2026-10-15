from django.core.management.base import BaseCommand
from core.models import AcademicTemplate, PilotSettings
from core.rules import sample_rules

class Command(BaseCommand):
    help = 'Create the clearly labeled sample template and safe pilot settings. Does not create credentials.'
    def handle(self, *args, **options):
        template, created = AcademicTemplate.objects.get_or_create(name='Generic academic report',institution='',department='',version='1.0',
            defaults={'is_sample':True,'review_status':'reviewed','document_types':['Report','Proposal','Internship report','Thesis'], 'rules':sample_rules(),
                      'source_notes':'Demonstration rules only. Not approved by any university.'})
        PilotSettings.current()
        self.stdout.write('Sample template ready — not university approved. Existing pilot settings preserved.')
