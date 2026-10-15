import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from core.services import claim_job, process_order

class Command(BaseCommand):
    help = 'Process the persistent document queue in a separate worker process.'
    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')
    def handle(self, *args, **options):
        self.stdout.write('FormatReady worker started. No document contents are logged.')
        while True:
            close_old_connections()
            order = claim_job()
            if order:
                process_order(order)
            elif options['once']:
                break
            else:
                time.sleep(2)
            if options['once']:
                break
