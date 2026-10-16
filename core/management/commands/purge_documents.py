from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import Order, AccessAttempt, UploadIntent
from core.storage import erase_order, delete_order_files, delete_prefix

class Command(BaseCommand):
    help = 'Delete expired private documents. Access expires immediately; Vercel purges daily.'
    def handle(self, *args, **options):
        count = 0
        for order in Order.objects.filter(expires_at__lte=timezone.now()).exclude(status='deleted'):
            erase_order(order); count += 1
        # Reap abandoned attempt folders after a delete/worker race.
        for order in Order.objects.filter(status='deleted'):
            delete_order_files(order)
        for intent in UploadIntent.objects.filter(expires_at__lte=timezone.now()):
            delete_prefix(f'pending/{intent.pk}/')
            intent.delete()
        AccessAttempt.objects.filter(window_start__lt=timezone.now()-timedelta(days=1)).delete()
        self.stdout.write(f'Deleted files for {count} expired orders.')
