import shutil
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import Order, AccessAttempt
from core.storage import erase_order, private_path

class Command(BaseCommand):
    help = 'Delete expired private documents. Schedule this command at least hourly.'
    def handle(self, *args, **options):
        count = 0
        for order in Order.objects.filter(expires_at__lte=timezone.now()).exclude(status='deleted'):
            erase_order(order); count += 1
        # Reap abandoned attempt folders after a delete/worker race.
        for order in Order.objects.filter(status='deleted'):
            directory = private_path(str(order.id))
            if directory.exists():
                shutil.rmtree(directory)
        AccessAttempt.objects.filter(window_start__lt=timezone.now()-timedelta(days=1)).delete()
        self.stdout.write(f'Deleted files for {count} expired orders.')
