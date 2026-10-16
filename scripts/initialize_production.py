"""Initialize the connected production database and create its first administrator."""
import os
import secrets
import sys
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / '.env.production.local')
load_dotenv(ROOT / '.env.deploy.production.local', override=True)
os.environ['DATABASE_URL'] = os.environ['DATABASE_URL_UNPOOLED']
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.contrib.auth.models import User
from django.core.management import call_command

call_command('migrate', interactive=False)
call_command('seed_demo')
username = 'formatready-admin'
if not User.objects.filter(username=username).exists():
    password = secrets.token_urlsafe(32)
    User.objects.create_superuser(username=username, email='', password=password)
    (ROOT / '.env.admin.local').write_text(f'ADMIN_USERNAME={username}\nADMIN_PASSWORD={password}\n')
    print('Administrator created. Credentials saved in the ignored .env.admin.local file.')
else:
    print('Existing administrator preserved.')
