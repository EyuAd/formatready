from django.core.management.base import BaseCommand
from django.db import transaction
from core.catalog import entries
from core.models import AcademicTemplate


class Command(BaseCommand):
    help = 'Add the version 1 general-purpose catalog; preserve existing administrator edits.'

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        for entry in entries():
            if AcademicTemplate.objects.filter(catalog_key=entry['key']).exists():
                continue
            template = AcademicTemplate(
                catalog_key=entry['key'], name=entry['name'], category=entry['category'],
                description=entry['description'], document_types=[entry['name']],
                is_general=True, review_status='reviewed', version='1.0', rules=entry['rules'],
                source_notes='Original FormatReady general-purpose layout. Synthetic, abbreviated example; not institutional guidance.',
            )
            template.full_clean()
            template.save()
            created += 1
        self.stdout.write(self.style.SUCCESS(f'Added {created} templates; existing catalog entries preserved.'))
