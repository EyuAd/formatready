import os
from pathlib import Path
from urllib.parse import urlparse, unquote, parse_qs
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')
ON_VERCEL = os.getenv('VERCEL') == '1'
DEBUG = os.getenv('DEBUG', '0' if ON_VERCEL else '1') == '1'
SECRET_KEY = os.getenv('SECRET_KEY', 'local-development-only-formatready-change-before-deployment')
if not DEBUG and SECRET_KEY.startswith('local-development'):
    raise RuntimeError('Set a unique SECRET_KEY before deployment.')
ALLOWED_HOSTS = os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',')
for variable in ('VERCEL_URL', 'VERCEL_BRANCH_URL', 'VERCEL_PROJECT_PRODUCTION_URL'):
    if os.getenv(variable):
        ALLOWED_HOSTS.append(os.environ[variable])
if ON_VERCEL:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
INSTALLED_APPS = ['django.contrib.admin', 'django.contrib.auth', 'django.contrib.contenttypes',
                  'django.contrib.sessions', 'django.contrib.messages', 'django.contrib.staticfiles', 'core']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware', 'whitenoise.middleware.WhiteNoiseMiddleware',
              'django.contrib.sessions.middleware.SessionMiddleware', 'django.middleware.common.CommonMiddleware',
              'django.middleware.csrf.CsrfViewMiddleware', 'django.contrib.auth.middleware.AuthenticationMiddleware',
              'django.contrib.messages.middleware.MessageMiddleware', 'django.middleware.clickjacking.XFrameOptionsMiddleware',
              'core.middleware.SecurityHeadersMiddleware']
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates', 'DIRS': [BASE_DIR / 'templates'],
              'APP_DIRS': True, 'OPTIONS': {'context_processors': ['django.template.context_processors.request',
              'django.contrib.auth.context_processors.auth', 'django.contrib.messages.context_processors.messages',
              'core.context.site_context']}}]
WSGI_APPLICATION = 'config.wsgi.application'
database_url = os.getenv('DATABASE_URL', '')
if database_url:
    db = urlparse(database_url)
    DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': db.path.lstrip('/'),
        'USER': unquote(db.username or ''), 'PASSWORD': unquote(db.password or ''),
        'HOST': db.hostname, 'PORT': db.port or 5432, 'CONN_MAX_AGE': 0 if ON_VERCEL else 60,
        'DISABLE_SERVER_SIDE_CURSORS': True,
        'OPTIONS': {key: value[0] for key, value in parse_qs(db.query).items()
                    if key in ('sslmode', 'channel_binding', 'connect_timeout')}}}
else:
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3', 'OPTIONS': {'timeout': 20}}}
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Africa/Addis_Ababa'
USE_I18N = True
USE_TZ = True
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
MEDIA_ROOT = Path(os.getenv('PRIVATE_MEDIA_ROOT', str(BASE_DIR / 'private'))).resolve()
# Intentionally no MEDIA_URL and no public media route.
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/documents/new/'
LOGOUT_REDIRECT_URL = '/'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_HTTPONLY = True
CSRF_TRUSTED_ORIGINS = [x for x in os.getenv('CSRF_TRUSTED_ORIGINS', '').split(',') if x]
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_SSL_REDIRECT = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
X_FRAME_OPTIONS = 'DENY'
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 22 * 1024 * 1024
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
DOCUMENT_SANDBOX = os.getenv('DOCUMENT_SANDBOX', 'vercel' if ON_VERCEL else ('local' if DEBUG else 'docker'))
DOCUMENT_IMAGE = os.getenv('DOCUMENT_IMAGE', 'formatready-processor:local')
JOB_TIMEOUT = int(os.getenv('JOB_TIMEOUT', '120'))
USE_BLOB = os.getenv('PRIVATE_STORAGE', 'blob' if ON_VERCEL else 'local') == 'blob'
USE_VERCEL_QUEUE = os.getenv('JOB_QUEUE', 'vercel' if ON_VERCEL else 'database') == 'vercel'
SANDBOX_SNAPSHOT_ID = os.getenv('SANDBOX_SNAPSHOT_ID', '')
BLOB_BRIDGE_SECRET = os.getenv('BLOB_BRIDGE_SECRET', '')
CRON_SECRET = os.getenv('CRON_SECRET', '')
if USE_BLOB:
    STORAGES = {'default': {'BACKEND': 'core.storage.PrivateBlobStorage'},
                'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
if not DEBUG and DOCUMENT_SANDBOX not in ('docker', 'vercel'):
    raise RuntimeError('Production document processing requires an isolated sandbox.')
if ON_VERCEL and (not database_url or not os.getenv('BLOB_READ_WRITE_TOKEN') or not BLOB_BRIDGE_SECRET or not SANDBOX_SNAPSHOT_ID):
    raise RuntimeError('Configure the database, private Blob store, signing secret and processor snapshot.')
LOGGING = {'version': 1, 'disable_existing_loggers': False, 'handlers': {'console': {'class': 'logging.StreamHandler'}},
           'root': {'handlers': ['console'], 'level': 'WARNING'}}
