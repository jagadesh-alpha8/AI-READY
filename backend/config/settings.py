import os
import sys
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

# `manage.py test` ignores backend/.env: the suite checks the code's own defaults, and a local .env holding a run's
# settings (budget caps, retrieval and time limits) failed 104 tests on Jagadesh's machine on 20 Nov. Variables set in
# the process environment still apply.
TESTING = len(sys.argv) > 1 and sys.argv[1] == 'test'
if not TESTING:
    load_dotenv()

# Local encoder dependencies can initialize ONNX Runtime during import. Its
# pre-initialization switch disables the uploader as well as telemetry events.
os.environ['ORT_DISABLE_TELEMETRY'] = '1'

# Build paths inside the project like this: BASE_DIR / 'subdir'.
# settings.py -> config -> backend (BASE_DIR)
BASE_DIR = Path(__file__).resolve().parent.parent

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-default-key-change-me')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv('DEBUG', 'True' if TESTING else 'False') == 'True'   # the suite runs as CI does, DEBUG=True

ALLOWED_HOSTS = os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

# The frontend's axios client calls every endpoint without a trailing slash
# (e.g. '/api/v1/sprints'). Django's default APPEND_SLASH redirect turns POST
# bodies into dropped GETs on redirect, so every URL below is defined without
# a trailing slash and this redirect behaviour is disabled to match.
APPEND_SLASH = False

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Third party apps
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'django_filters',
    'corsheaders',
    'drf_spectacular',

    # Local apps
    'apps.accounts',
    'apps.institutions',
    'apps.sprints',
    'apps.documents',
    'apps.extraction',
    'apps.facts',
    'apps.gaps',
    'apps.scoring',
    'apps.recommendations',
    'apps.benchmarks',
    'apps.assessments',
    'apps.reports',
    'apps.dashboard',
    'apps.vector_store',
    'apps.evidence_map',
    'apps.stored_judgments',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    # Demo display mask (DEMO_NAME_MASK, off by default): shows the institution under another name in every API
    # response. apps/demo_mask/mask.py.
    'apps.demo_mask.middleware.NameMaskMiddleware',
    # ...and refuses writes that would save the mask's stand-in names over the real ones (apps/demo_mask/write_guard.py).
    'apps.demo_mask.write_guard.MaskedWriteGuardMiddleware',
    # Logs API requests that are slow or run many queries (no contents): config/request_diagnostics.py.
    'config.request_diagnostics.RequestDiagnosticsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Rate-limits POSTs to the Django admin login page (DRF throttles cover the API).
    'config.security.AdminLoginRateLimitMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

# Database
# https://docs.djangoproject.com/en/5.0/ref/settings/#databases
import dj_database_url

DATABASES = {
    'default': dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

# Password validation
# https://docs.djangoproject.com/en/5.0/ref/settings/#auth-password-validators
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
# https://docs.djangoproject.com/en/5.0/topics/i18n/
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.0/howto/static-files/
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Uploaded files (documents, evidence, generated reports) in a private S3 bucket when AWS_STORAGE_BUCKET_NAME is set;
# on the local disk (MEDIA_ROOT) otherwise, as before. Every FileField goes through this storage, so reading a
# document for extraction (document.file.open/read), downloads and report files work the same either way.
# The bucket is private: links are signed and expire (AWS_QUERYSTRING_EXPIRE seconds), and an upload never replaces
# an existing object of the same name. AWS_LOCATION is a folder prefix inside the bucket ('media' on the server;
# a different one for a local copy so it never mixes with the live files). Benchmark Studio's source-library files
# are written to MEDIA_ROOT directly (apps/benchmarks/services) and stay on the disk.
AWS_STORAGE_BUCKET_NAME = os.getenv('AWS_STORAGE_BUCKET_NAME', '').strip()
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}
if AWS_STORAGE_BUCKET_NAME:
    STORAGES['default'] = {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': AWS_STORAGE_BUCKET_NAME,
            'region_name': os.getenv('AWS_S3_REGION_NAME', 'ap-south-1').strip() or 'ap-south-1',
            'location': os.getenv('AWS_LOCATION', 'media').strip().strip('/'),
            # The keys come from AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY in the environment (boto3's default chain).
            'default_acl': None,             # the bucket enforces owner-only objects; no ACLs are sent
            'querystring_auth': True,        # private bucket: signed, expiring URLs
            'querystring_expire': int(os.getenv('AWS_QUERYSTRING_EXPIRE', '3600')),
            'file_overwrite': False,         # never replace an existing object of the same name
            'signature_version': 's3v4',
            'addressing_style': 'virtual',
        },
    }

# Document uploads (NAAC SSR, AQAR, faculty lists, etc.) can run up to 50MB.
DATA_UPLOAD_MAX_MEMORY_SIZE = int(os.getenv('DATA_UPLOAD_MAX_MEMORY_SIZE', 50 * 1024 * 1024))
FILE_UPLOAD_MAX_MEMORY_SIZE = int(os.getenv('FILE_UPLOAD_MAX_MEMORY_SIZE', 50 * 1024 * 1024))

# Business-rule cap enforced by apps.documents (returns a clean 400 via the
# serializer, rather than relying solely on Django's lower-level request
# parsing limits above).
MAX_DOCUMENT_UPLOAD_SIZE = int(os.getenv('MAX_DOCUMENT_UPLOAD_SIZE', 50 * 1024 * 1024))

# apps.gaps automatic gap-generation thresholds. A fact below the low
# threshold gets a `low_confidence` gap; below the very-low threshold that
# gap is `high` priority instead of `medium`. Documents uploaded longer ago
# than GAP_STALE_DATA_DAYS get a `stale_data` gap.
GAP_LOW_CONFIDENCE_THRESHOLD = float(os.getenv('GAP_LOW_CONFIDENCE_THRESHOLD', 0.7))
GAP_VERY_LOW_CONFIDENCE_THRESHOLD = float(os.getenv('GAP_VERY_LOW_CONFIDENCE_THRESHOLD', 0.5))
GAP_STALE_DATA_DAYS = int(os.getenv('GAP_STALE_DATA_DAYS', 365))

# Default primary key field type
# https://docs.djangoproject.com/en/5.0/ref/settings/#default-auto-field
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'accounts.User'

# REST Framework Settings
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    # Brute-force protection on sign-in (see apps.accounts.views.LoginView):
    # per client address and, separately, per email address being tried.
    # (Effectively unlimited under `manage.py test`, where every test signs in
    # through the real endpoint; the throttle tests override these.)
    'DEFAULT_THROTTLE_RATES': (
        {'login': '10000/minute', 'login_email': '10000/minute', 'password_change': '10000/minute',
         'password_reset': '10000/minute', 'password_reset_email': '10000/minute', 'invitation': '10000/minute'}
        if ((len(sys.argv) > 1 and sys.argv[1] == 'test') or 'pytest' in sys.modules or any('pytest' in arg for arg in sys.argv)) else {
            'login': os.getenv('LOGIN_RATE_PER_IP', '10/minute'),
            'login_email': os.getenv('LOGIN_RATE_PER_EMAIL', '20/hour'),
            'password_change': '10/hour',
            # "Forgot password": per client address and per email address.
            'password_reset': '10/hour',
            'password_reset_email': '3/hour',
            # IQAC Coordinator invitation links (check / activate), per client address.
            'invitation': '20/hour',
        }
    ),
    # Number of reverse proxies in front of Django (nginx = 1 in production).
    # With 0, every request appears to come from the nginx container and all
    # users would share one throttle bucket; with 1, the real client address
    # is read from the X-Forwarded-For entry nginx appends.
    'NUM_PROXIES': int(os.getenv('TRUSTED_PROXY_COUNT', 0)),
}

# Cache: used by the login throttles, the admin-login limit and the watcher's
# one-run-at-a-time lock, so it must be shared by every process. Production
# points DJANGO_CACHE_URL at Redis (docker-compose.yml); without it each
# process keeps its own in-memory cache, which is fine for one dev server.
_CACHE_URL = os.getenv('DJANGO_CACHE_URL', '')
CACHES = {
    'default': (
        {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': _CACHE_URL,
         'KEY_PREFIX': 'aiready', 'TIMEOUT': 300}
        if _CACHE_URL and not (len(sys.argv) > 1 and sys.argv[1] == 'test')
        else {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'aiready'}
    ),
}

# Email: password-reset links and error reports to ADMINS. With EMAIL_HOST_USER
# set, mail goes out over SMTP (Gmail by default: use an app password, not the
# account password); without it, mail is printed to the console (development).
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True') == 'True'
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_TIMEOUT = 15
EMAIL_BACKEND = (
    'django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST_USER
    else 'django.core.mail.backends.console.EmailBackend'
)
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', f'InGage AI Readiness <{EMAIL_HOST_USER or "noreply@localhost"}>')
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Who gets an email for every server error (HTTP 500) in production.
ADMINS = [('Admin', a.strip()) for a in os.getenv('ADMIN_EMAILS', '').split(',') if a.strip()]
# Where links in emails point (the site users open), e.g. https://ai.ingageedutech.com
FRONTEND_BASE_URL = os.getenv('FRONTEND_BASE_URL', 'http://localhost:3000').rstrip('/')
# A password-reset link works once and expires after this many seconds.
PASSWORD_RESET_TIMEOUT = int(os.getenv('PASSWORD_RESET_TIMEOUT', 60 * 60))
# IQAC Coordinator invitation links (apps/institutions/coordinator.py): single use, valid this many hours.
COORDINATOR_INVITATION_HOURS = int(os.getenv('COORDINATOR_INVITATION_HOURS', 72))

# Interactive API docs (/api/docs, /api/redoc, /api/schema): on in development,
# off in production unless API_DOCS_ENABLED=true -- they map every endpoint.
API_DOCS_ENABLED = os.getenv('API_DOCS_ENABLED', 'True' if DEBUG else 'False') == 'True'
ADMIN_LOGIN_RATE = os.getenv('ADMIN_LOGIN_RATE', '10/minute')

# Simple JWT Settings
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.getenv('JWT_ACCESS_TOKEN_LIFETIME_MINUTES', 60))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.getenv('JWT_REFRESH_TOKEN_LIFETIME_DAYS', 1))),
    'ROTATE_REFRESH_TOKENS': False,
    'BLACKLIST_AFTER_ROTATION': False,
    'UPDATE_LAST_LOGIN': False,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': os.getenv('JWT_SECRET_KEY', SECRET_KEY),
    'VERIFYING_KEY': None,
    'AUDIENCE': None,
    'ISSUER': None,
    'JWK_SET_URL': None,
    'LEEWAY': 0,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'AUTH_HEADER_NAME': 'HTTP_AUTHORIZATION',
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'USER_AUTHENTICATION_RULE': 'rest_framework_simplejwt.authentication.default_user_authentication_rule',
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
    'TOKEN_TYPE_CLAIM': 'token_type',
    'JTI_CLAIM': 'jti',
}

# CORS Settings
CORS_ALLOWED_ORIGINS = os.getenv('CORS_ALLOWED_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',')

# Spectacular Settings
SPECTACULAR_SETTINGS = {
    'TITLE': 'AIOS Discovery Sprint API',
    'DESCRIPTION': 'Backend API for AI Readiness Discovery Sprint platform',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

# Celery Settings
CELERY_BROKER_URL = os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0')
CELERY_RESULT_BACKEND = os.getenv('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
# Nothing in this project calls .get()/.result on a task's AsyncResult --
# every task's outcome is tracked in its own DB row (ExtractionJob) instead.
# Without this, Celery still tries to record task state through the redis
# result backend on every .delay() call; when Redis is down that triggers
# the backend's own ~20-attempt reconnect cascade (~100s) before the
# broker-unreachable error this project already handles gracefully ever
# gets a chance to raise. Ignoring results skips that entirely.
CELERY_TASK_IGNORE_RESULT = True
# Each worker slot takes one job at a time, so a sprint's documents go to
# whichever slot frees up next instead of piling up behind a busy one.
CELERY_WORKER_PREFETCH_MULTIPLIER = int(os.getenv('CELERY_WORKER_PREFETCH_MULTIPLIER', 1))
# Worker pool and size, so `celery -A config worker` needs no flags: e.g.
# CELERY_WORKER_POOL=threads + CELERY_WORKER_CONCURRENCY=8 on Windows (where
# the default prefork pool doesn't work) to run 8 extraction jobs at once.
if os.getenv('CELERY_WORKER_POOL'):
    CELERY_WORKER_POOL = os.getenv('CELERY_WORKER_POOL')
# CELERY_WORKER_CONCURRENCY is set further down, from AI_PROCESSING_MODE.
# Tasks are acks_late: Redis hands an unacknowledged task to another worker
# after this long. Must outlast the slowest document, or a long one would be
# processed twice.
CELERY_BROKER_TRANSPORT_OPTIONS = {
    'visibility_timeout': int(os.getenv('CELERY_VISIBILITY_TIMEOUT_SECONDS', 6 * 60 * 60)),
}
# The only periodic job: the Stage 4 source watcher (checks the official pages
# of ENABLED source feeds once a day and records changes for review). It needs
# a beat process (`celery -A config beat`) and WATCHER_ENABLED=true; off by
# default so a dev machine never contacts government sites by surprise.
# Benchmark Studio is read-only: the manager-provided workbooks are the standard catalogue (sources, indicators,
# levels, applicability, source mappings). The portal only views it; it changes through the controlled workbook
# import commands (dry run first), never through portal add / edit / delete, AI drafting, the watcher or candidates.
# The API enforces it (apps/benchmarks/permissions.py). false = the earlier authoring workflows (maintenance only).
BENCHMARK_CATALOGUE_READ_ONLY = os.getenv('BENCHMARK_CATALOGUE_READ_ONLY', 'true').lower() in ('1', 'true', 'yes')
WATCHER_ENABLED = (os.getenv('WATCHER_ENABLED', 'false').lower() in ('1', 'true', 'yes')
                   and not BENCHMARK_CATALOGUE_READ_ONLY)
WATCHER_HOUR_UTC = int(os.getenv('WATCHER_HOUR_UTC', 20))  # 20:30 UTC = 02:00 IST
CELERY_BEAT_SCHEDULE = {}

# Extraction job recovery (apps/extraction/services/recovery.py): every EXTRACTION_RECOVERY_INTERVAL_SECONDS the
# beat process re-queues jobs whose queue message or worker was lost (PostgreSQL is the source of truth).
# EXTRACTION_STALE_SECONDS: a running job with no heartbeat for this long lost its worker -- keep it well above
#   AI_REQUEST_TIMEOUT_SECONDS x (AI_SDK_MAX_RETRIES + 1), the longest a healthy worker can go between heartbeats.
# EXTRACTION_RECOVERY_PENDING_SECONDS: a queued / retrying job this overdue whose task id the broker no longer
#   holds lost its message. EXTRACTION_RECOVERY_GRACE_SECONDS: a job created this long ago and never published.
EXTRACTION_RECOVERY_ENABLED = os.getenv('EXTRACTION_RECOVERY_ENABLED', 'true').lower() in ('1', 'true', 'yes')
EXTRACTION_RECOVERY_INTERVAL_SECONDS = int(os.getenv('EXTRACTION_RECOVERY_INTERVAL_SECONDS', 300))
EXTRACTION_STALE_SECONDS = int(os.getenv('EXTRACTION_STALE_SECONDS', 30 * 60))
EXTRACTION_RECOVERY_PENDING_SECONDS = int(os.getenv('EXTRACTION_RECOVERY_PENDING_SECONDS', 15 * 60))
EXTRACTION_RECOVERY_GRACE_SECONDS = int(os.getenv('EXTRACTION_RECOVERY_GRACE_SECONDS', 120))
EXTRACTION_RECOVERY_BATCH = int(os.getenv('EXTRACTION_RECOVERY_BATCH', 50))
EXTRACTION_RECOVERY_DEAD_WORKER_SECONDS = int(os.getenv('EXTRACTION_RECOVERY_DEAD_WORKER_SECONDS', 180))
if EXTRACTION_RECOVERY_ENABLED:
    CELERY_BEAT_SCHEDULE['extraction-job-recovery'] = {
        'task': 'apps.extraction.tasks.recover_extraction_jobs',
        'schedule': float(EXTRACTION_RECOVERY_INTERVAL_SECONDS),
    }

# Named queues (optional). Empty = Celery's default queue for everything, as before. Set both to separate
# OCR-heavy page reading from AI extraction so each gets its own worker service and concurrency
# (docker-compose: the `celery-ocr` worker, profile "ocr-queue"):
#   OCR_QUEUE=ocr  EXTRACTION_QUEUE=extraction
# Then a document is read (text + OCR) by tasks.read_document_pages on OCR_QUEUE first, and its AI extraction runs
# on EXTRACTION_QUEUE, reusing the saved pages. Worker services must listen on the matching queue (-Q).
EXTRACTION_QUEUE = os.getenv('EXTRACTION_QUEUE', '').strip()
OCR_QUEUE = os.getenv('OCR_QUEUE', '').strip()
CELERY_TASK_ROUTES = {}
if EXTRACTION_QUEUE:
    CELERY_TASK_ROUTES['apps.extraction.tasks.run_extraction_job'] = {'queue': EXTRACTION_QUEUE}
    CELERY_TASK_ROUTES['apps.extraction.tasks.recover_extraction_jobs'] = {'queue': EXTRACTION_QUEUE}
if OCR_QUEUE:
    CELERY_TASK_ROUTES['apps.extraction.tasks.read_document_pages'] = {'queue': OCR_QUEUE}
if WATCHER_ENABLED:
    from celery.schedules import crontab
    CELERY_BEAT_SCHEDULE['daily-source-watcher'] = {
        'task': 'apps.benchmarks.tasks.run_source_watcher',
        'schedule': crontab(hour=WATCHER_HOUR_UTC, minute=30),
        'kwargs': {'trigger': 'schedule'},
    }

# AI provider -- apps.extraction.services.ai_service.get_ai_service() picks
# OpenAI or Anthropic purely from which of these keys is set and what its
# format looks like (see that module for the detection logic), so switching
# providers is "paste a different key here," never a code change. AI_MODEL
# is an optional override for either provider; each provider otherwise gets
# its own sensible default (see ai_service.DEFAULT_MODELS).
#
# AI_BASE_URL points at an OpenAI-*compatible* endpoint instead of OpenAI
# itself -- a local model router, a self-hosted gateway, a proxy in front of
# several providers, etc. When set, it wins over key-format detection
# entirely: a custom base URL already tells get_ai_service() exactly where
# to send requests, so it doesn't matter whether the key looks like a real
# OpenAI/Anthropic key. AI_MODEL must be set too in this case -- there's no
# sensible default model for an endpoint this app knows nothing about.
#
# OPENAI_API_KEY/OPENAI_EXTRACTION_MODEL are kept, unchanged, for anyone
# already using them from before multi-provider support existed -- they're
# just "the configured key/model" as far as get_ai_service() is concerned.
#
# Deliberately left unset-safe here so Django boots fine without any of
# these -- the service classes themselves raise a clear error if the key/
# model they need is missing at the point something actually tries to use it.
AI_API_KEY = os.getenv('AI_API_KEY', '')
AI_MODEL = os.getenv('AI_MODEL', '')
AI_BASE_URL = os.getenv('AI_BASE_URL', '')
# Large local-model extraction requests can take longer than hosted API calls.
# Keep the timeout configurable for both OpenAI-compatible and Anthropic clients.
AI_REQUEST_TIMEOUT_SECONDS = int(os.getenv('AI_REQUEST_TIMEOUT_SECONDS', '300'))
# Only applied to Google's direct compatible endpoint and supported thinking models.
AI_GEMINI_REASONING_EFFORT = os.getenv('AI_GEMINI_REASONING_EFFORT', 'low')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
OPENAI_EXTRACTION_MODEL = os.getenv('OPENAI_EXTRACTION_MODEL', '')
# Extra / overriding AI prices (USD per 1M tokens) as JSON -- see
# apps.extraction.pricing, e.g. {"my-combo": {"input": 0, "output": 0}}.
AI_PRICING_JSON = os.getenv('AI_PRICING_JSON', '')

# Several OpenAI-compatible routers to spread extraction jobs across -- see
# apps.extraction.services.router_pool. Empty = the single AI_BASE_URL above.
# AI_ROUTER_URLS: comma-separated base URLs (a missing /v1 is added).
# AI_ROUTER_API_KEYS: one key per router in the same order, or one key for all
#   (empty = AI_API_KEY). Every router must serve AI_MODEL.
# AI_ROUTER_MAX_CONCURRENT: jobs one router runs at once.
# AI_ROUTER_WAIT_SECONDS: how long a job waits for a free router before retrying.
# AI_ROUTER_LEASE_SECONDS: a slot held by a crashed worker frees itself after this.
# AI_ROUTER_COOLDOWN_SECONDS: a router that just failed is used last for this long.
AI_ROUTER_URLS = os.getenv('AI_ROUTER_URLS', '')
AI_ROUTER_API_KEYS = os.getenv('AI_ROUTER_API_KEYS', '')
AI_ROUTER_MAX_CONCURRENT = int(os.getenv('AI_ROUTER_MAX_CONCURRENT', 2))
AI_ROUTER_WAIT_SECONDS = int(os.getenv('AI_ROUTER_WAIT_SECONDS', 300))
AI_ROUTER_LEASE_SECONDS = int(os.getenv('AI_ROUTER_LEASE_SECONDS', 30 * 60))
AI_ROUTER_COOLDOWN_SECONDS = int(os.getenv('AI_ROUTER_COOLDOWN_SECONDS', 60))
AI_ROUTER_REDIS_URL = os.getenv('AI_ROUTER_REDIS_URL', '')  # empty = CELERY_BROKER_URL
# A router whose provider is out of quota/credit gets no new jobs until `manage.py ai_router_reactivate`.
# When no router is left, a job waits (status "retrying", with the reason) and checks again every
# AI_ROUTER_EXHAUSTED_RETRY_SECONDS, at most AI_ROUTER_EXHAUSTED_MAX_WAITS times, then fails with the reason.
AI_ROUTER_EXHAUSTED_RETRY_SECONDS = int(os.getenv('AI_ROUTER_EXHAUSTED_RETRY_SECONDS', 15 * 60))
AI_ROUTER_EXHAUSTED_MAX_WAITS = int(os.getenv('AI_ROUTER_EXHAUSTED_MAX_WAITS', 8))
# Model every router serves (e.g. a 9router combo); empty = AI_MODEL. Separate so
# switching AI_PROCESSING_MODE needs no other edit when the two setups differ.
AI_ROUTER_MODEL = os.getenv('AI_ROUTER_MODEL', '')

# Which of the two AI processing methods is active -- the only switch; see
# config/ai_processing_mode.py. 'single' (default): AI_BASE_URL alone, 2 worker
# slots. 'multi_router': the routers above, AI_ROUTER_MAX_CONCURRENT slots each.
# An invalid value stops the app from starting. Restart the Celery worker after
# changing it (switch-ai-mode.ps1 does that).
from config.ai_processing_mode import default_worker_concurrency, parse_mode, router_count  # noqa: E402

AI_PROCESSING_MODE = parse_mode(os.getenv('AI_PROCESSING_MODE'))
# Worker slots: CELERY_WORKER_CONCURRENCY wins when set, else what the mode needs.
CELERY_WORKER_CONCURRENCY = int(os.getenv('CELERY_WORKER_CONCURRENCY') or default_worker_concurrency(
    AI_PROCESSING_MODE, routers=router_count(AI_ROUTER_URLS), per_router=AI_ROUTER_MAX_CONCURRENT,
))

# apps.extraction.services.openai_classifier: how many pages of a document's
# extracted text get sampled and sent to OpenAI for classification.
OPENAI_CLASSIFICATION_SAMPLE_PAGES = int(os.getenv('OPENAI_CLASSIFICATION_SAMPLE_PAGES', 3))
# The AI's category counts toward the Upload Data Pack checklist only at or
# above this confidence (0-1); below it the document shows "Needs review".
AI_CLASSIFICATION_MIN_CONFIDENCE = float(os.getenv('AI_CLASSIFICATION_MIN_CONFIDENCE', 0.7))
# An extracted fact's AI-QIF indicator tag counts as "mapped" at or above this
# confidence (0-1); below it the tag shows "Needs review". Category only --
# it doesn't affect CRI scoring.
AIQIF_MAPPING_MIN_CONFIDENCE = float(os.getenv('AIQIF_MAPPING_MIN_CONFIDENCE', 0.7))
# Extracted facts with AI confidence strictly above this are confirmed automatically at the end of extraction
# (apps/facts/auto_confirm.py) -- unless in an open conflict or their number is not in their quote. Recorded
# as the system account, so they stay distinguishable from a person's confirmation. 'off' (or empty) disables.
_auto_confirm = os.getenv('FACT_AUTO_CONFIRM_MIN_CONFIDENCE', '0.8').strip().lower()
FACT_AUTO_CONFIRM_MIN_CONFIDENCE = None if _auto_confirm in ('', 'off', 'none', 'false') else float(_auto_confirm)
# NOTE: since the verification pipeline (apps/facts/verification/), FACT_AUTO_CONFIRM_MIN_CONFIDENCE no longer
# confirms anything on its own: AI confidence alone never confirms a fact. Kept so existing env files still load.

# Fact verification and safe automation (apps/facts/verification/policy.py).
# 'enforce' (default): verified facts the policy allows are confirmed by the system account, so people only see
# facts the rules could not settle (on the VISTAS corpus 443 of 653 facts were verified exactly and allowed).
# 'shadow': every fact is verified and the policy only records what it WOULD do; no fact changes.
FACT_VERIFICATION_MODE = os.getenv('FACT_VERIFICATION_MODE', 'enforce').strip().lower()
# Risk by data type ('low' | 'medium' | 'high'), field-key overrides, and what each risk may automate.
FACT_RISK_BY_TYPE = {}
FACT_RISK_BY_FIELD = {}
FACT_AUTOMATION_POLICY = {
    'low': {'automate': True, 'allow_precedent': True},
    'medium': {'automate': True, 'allow_precedent': True},
    'high': {'automate': False, 'allow_precedent': True},
}
# Facts the extractor rated below this always go to a person (this only adds review; never confirms).
FACT_REVIEW_BELOW_CONFIDENCE = float(os.getenv('FACT_REVIEW_BELOW_CONFIDENCE', os.getenv(
    'GAP_LOW_CONFIDENCE_THRESHOLD', 0.7)))
# Extra allowed ranges for particular fields: {field_key regex: [min, max]} (None = open).
FACT_VALIDATION_RANGES = {r'percent|pct|ratio_pct': [0, 100]}

# apps.extraction.services.pdf_reader: a page with fewer than this many
# extractable characters (or mostly non-letter garbage) is sent to OCR; if
# OCR can't read it either, it's flagged rather than treated as empty.
PDF_MIN_TEXT_CHARS_PER_PAGE = int(os.getenv('PDF_MIN_TEXT_CHARS_PER_PAGE', 40))

# OCR for scanned / image-only PDF pages (apps.extraction.services.paddle_ocr).
# OCR_PROVIDER: 'paddle' (PaddleOCR, models download on first use) or 'none'.
# OCR_DPI: resolution pages are rendered at before OCR -- higher reads small
# print better but is slower. OCR_MIN_CONFIDENCE: recognised lines below
# this score are dropped rather than risk a misread number becoming a fact.
# The test suite never loads real OCR models (slow, downloaded on first use)
# unless OCR_PROVIDER is set explicitly; OCR tests inject a fake provider.
_RUNNING_TESTS = len(sys.argv) > 1 and sys.argv[1] == 'test'
OCR_PROVIDER = os.getenv('OCR_PROVIDER', 'none' if _RUNNING_TESTS else 'paddle').strip().lower()
OCR_LANG = os.getenv('OCR_LANG', 'en')
OCR_DPI = int(os.getenv('OCR_DPI', 200))
OCR_MIN_CONFIDENCE = float(os.getenv('OCR_MIN_CONFIDENCE', 0.5))
# OCR_RETRY_DPI: a page whose first OCR pass (at OCR_DPI) finds no readable text is rendered again at this
# resolution and read once more (small or faint print). 0 = no second pass.
OCR_RETRY_DPI = int(os.getenv('OCR_RETRY_DPI', 300))
# PDF_TABLE_EXTRACTION: keep a text-layer table's header and rows together (PyMuPDF find_tables), rendered as
# "column: value" rows with the table and page number, instead of loose cell lines.
PDF_TABLE_EXTRACTION = os.getenv('PDF_TABLE_EXTRACTION', 'true').strip().lower() in ('1', 'true', 'yes')
# OCR_ENABLE_MKLDNN: PaddlePaddle's oneDNN CPU acceleration -- roughly 4-5x
# faster, but broken in paddlepaddle 3.3.x on Windows (pinned <3.3 in
# requirements); set false if your paddlepaddle version crashes with it.
# OCR_DET_MODEL: text-detection model. The mobile one reads document pages as
# well as the server one in practice and is about twice as fast on CPU; set
# 'PP-OCRv5_server_det' for hard scans, or blank for PaddleOCR's default.
OCR_ENABLE_MKLDNN = os.getenv('OCR_ENABLE_MKLDNN', 'true').strip().lower() in ('1', 'true', 'yes')
OCR_DET_MODEL = os.getenv('OCR_DET_MODEL', 'PP-OCRv5_mobile_det').strip()

# apps.extraction.services.openai_fact_extractor: a document's pages are
# grouped into chunks (never splitting a page) capped at this many
# characters each, so one document never blows past the model's input
# limit in a single request. MAX_CHUNKS is a hard safety cap on how many
# chunks (i.e. OpenAI calls) one document can trigger -- an extra-large
# document logs a warning and only its first MAX_CHUNKS chunks are
# processed, rather than an unbounded number of API calls.
OPENAI_FACT_EXTRACTION_MAX_CHUNK_CHARS = int(os.getenv('OPENAI_FACT_EXTRACTION_MAX_CHUNK_CHARS', 12000))
# Inside an extraction job this caps the NEW AI chunk calls of one attempt, not the document: past it the job
# saves its chunks and continues in a follow-up attempt (services/chunk_store.py), so every chunk is read.
# 0 = no cap. EXTRACTION_MAX_CONTINUATIONS bounds how many follow-ups one run may take.
OPENAI_FACT_EXTRACTION_MAX_CHUNKS = int(os.getenv('OPENAI_FACT_EXTRACTION_MAX_CHUNKS', 20))
EXTRACTION_MAX_CONTINUATIONS = int(os.getenv('EXTRACTION_MAX_CONTINUATIONS', 100))
EXTRACTION_CONTINUE_DELAY_SECONDS = int(os.getenv('EXTRACTION_CONTINUE_DELAY_SECONDS', 2))

# apps.extraction.services.conflict_checker: safety cap on how many
# candidate (fact, fact) pairs one document's processing can send to OpenAI
# for a semantic conflict verdict -- bounds API calls if one field_key ends
# up with an unusually large number of disagreeing documents.
GAP_CONFLICT_CHECK_MAX_PAIRS = int(os.getenv('GAP_CONFLICT_CHECK_MAX_PAIRS', 10))

# Set to true to enable apps.extraction's opt-in integration test, which
# uses a real PDF and makes a real call to the OpenAI API (spending real
# quota) instead of a mocked one. Off by default; never enabled by the
# normal `manage.py test` run in CI or local development.
RUN_OPENAI_INTEGRATION_TESTS = os.getenv('RUN_OPENAI_INTEGRATION_TESTS', 'false').lower() == 'true'

# apps.extraction retry policy: recoverable failures get this many retries,
# with exponential backoff (attempt N waits BACKOFF * 2^(N-1) seconds)
# before the job is marked permanently failed.
EXTRACTION_MAX_RETRIES = int(os.getenv('EXTRACTION_MAX_RETRIES', 3))
EXTRACTION_RETRY_BACKOFF_SECONDS = int(os.getenv('EXTRACTION_RETRY_BACKOFF_SECONDS', 30))
# Backoff gets 50-100% jitter and is capped here; a provider's Retry-After is respected (up to the cap).
EXTRACTION_RETRY_MAX_BACKOFF_SECONDS = int(os.getenv('EXTRACTION_RETRY_MAX_BACKOFF_SECONDS', 15 * 60))

# Provider-aware AI calls (apps/extraction/services/rate_limit.py):
# AI_SDK_MAX_RETRIES: the provider SDK's own quick retries per request (they honour Retry-After).
# AI_RATE_LIMIT_RPM / AI_RATE_LIMIT_TPM: requests / tokens per minute shared by every worker, per provider + model
#   + API key (0 = no limit). Set them a little under the account's real limits.
# AI_RATE_LIMIT_MAX_WAIT_SECONDS: a request waits this long for a free window, then the job is retried later.
# AI_RETRY_MAX_DELAY_SECONDS: the longest Retry-After pause shared with other workers.
# AI_QUOTA_EXHAUSTED_HOLD_SECONDS: after "out of quota / credit", other requests with that key fail at once
#   (no call, no retry loop) for this long, or until `manage.py ai_router_reactivate` clears it.
AI_SDK_MAX_RETRIES = int(os.getenv('AI_SDK_MAX_RETRIES', 2))
# Repeatable extraction: the same document gives the same facts. AI_TEMPERATURE 0 = always the most likely answer;
# AI_SEED fixes what randomness is left (OpenAI-compatible endpoints only -- Ollama, vLLM, OpenAI; Anthropic has no
# seed). Empty AI_TEMPERATURE / AI_SEED = the provider's own default.
# Explicit endpoint opt-out; preserve defaults for other configured deployments.
AI_SEND_SAMPLING_PARAMS = os.getenv('AI_SEND_SAMPLING_PARAMS', 'true').lower() == 'true'
AI_TEMPERATURE = float(os.getenv('AI_TEMPERATURE', '0')) if os.getenv('AI_TEMPERATURE', '0').strip() else None
AI_SEED = int(os.getenv('AI_SEED', '42')) if os.getenv('AI_SEED', '42').strip() else None
AI_RATE_LIMIT_ENABLED = (os.getenv('AI_RATE_LIMIT_ENABLED', 'false' if _RUNNING_TESTS else 'true').lower()
                         in ('1', 'true', 'yes'))
AI_RATE_LIMIT_RPM = int(os.getenv('AI_RATE_LIMIT_RPM', 0))
AI_RATE_LIMIT_TPM = int(os.getenv('AI_RATE_LIMIT_TPM', 0))
AI_RATE_LIMIT_MAX_WAIT_SECONDS = int(os.getenv('AI_RATE_LIMIT_MAX_WAIT_SECONDS', 90))
AI_RATE_LIMIT_OUTPUT_ESTIMATE = int(os.getenv('AI_RATE_LIMIT_OUTPUT_ESTIMATE', 2000))
AI_RETRY_MAX_DELAY_SECONDS = int(os.getenv('AI_RETRY_MAX_DELAY_SECONDS', 300))
AI_QUOTA_EXHAUSTED_HOLD_SECONDS = int(os.getenv('AI_QUOTA_EXHAUSTED_HOLD_SECONDS', 30 * 60))

# Page-level vision fallback (apps/extraction/services/vision_fallback.py):
# When local text extraction and OCR fail/return no readable text on a page, render only that page
# and send its image to the configured AI provider if the model supports vision.
AI_VISION_ENABLED = os.getenv('AI_VISION_ENABLED', 'true').lower() in ('1', 'true', 'yes')
AI_VISION_MODELS = [m.strip().lower() for m in os.getenv('AI_VISION_MODELS', '').split(',') if m.strip()]
AI_VISION_DPI = int(os.getenv('AI_VISION_DPI', '150'))

# apps.documents's Google Drive Link data source (Screen 2 "Upload Data
# Pack"): a single server-side Drive REST v3 API key -- no OAuth client, no
# per-institution token storage. Institutions must share their Drive folder
# as "Anyone with the link -- Viewer" for this key to be able to list/
# download its contents. Deliberately left unset-safe here, same reasoning
# as AI_API_KEY above -- the Celery task raises a clear, job-level
# error_message if it's missing when actually used.
GOOGLE_DRIVE_CLIENT_ID = os.getenv('GOOGLE_DRIVE_CLIENT_ID', '')
GOOGLE_DRIVE_CLIENT_SECRET = os.getenv('GOOGLE_DRIVE_CLIENT_SECRET', '')
GOOGLE_DRIVE_REDIRECT_URI = os.getenv('GOOGLE_DRIVE_REDIRECT_URI', '')
GOOGLE_DRIVE_API_KEY = os.getenv('GOOGLE_DRIVE_API_KEY', '')
# InGage's Google service account (apps/documents/drive_service_account.py). When set, link-shared folders are read
# signed in as this account instead of anonymously with the API key, which Google blocks as automated traffic after
# roughly 150-200 downloads. Either the key file's JSON (raw or base64, one line) or a path to the file.
GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON = os.getenv('GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON', '')
GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE = os.getenv('GOOGLE_DRIVE_SERVICE_ACCOUNT_FILE', '')
# Keyless alternative (key files are blocked by InGage's Google Cloud org policy): on a Compute Engine VM with the
# drive.readonly scope, read link-shared folders as the VM's own service account via the metadata server.
GOOGLE_DRIVE_USE_VM_CREDENTIALS = os.getenv('GOOGLE_DRIVE_USE_VM_CREDENTIALS', 'false').lower() == 'true'

# Hard cap on how many files one drive-import job will list/consider, so a
# huge or misconfigured folder can't make one job page through Drive
# indefinitely. Subfolders are scanned recursively (breadth-first);
# GOOGLE_DRIVE_IMPORT_MAX_FOLDERS separately caps how many folders total get
# walked, guarding against a deeply-nested or unexpectedly wide tree.
GOOGLE_DRIVE_IMPORT_MAX_FILES = int(os.getenv('GOOGLE_DRIVE_IMPORT_MAX_FILES', 1000))
GOOGLE_DRIVE_IMPORT_MAX_FOLDERS = int(os.getenv('GOOGLE_DRIVE_IMPORT_MAX_FOLDERS', 200))

# Retry policy for transient Drive API failures (network hiccups, 5xx),
# mirrors EXTRACTION_MAX_RETRIES/EXTRACTION_RETRY_BACKOFF_SECONDS but kept as
# its own knob since it's an unrelated task/queue.
# Parallel folder listings only. File downloads are paced and sequential.
GOOGLE_DRIVE_IMPORT_CONCURRENCY = int(os.getenv('GOOGLE_DRIVE_IMPORT_CONCURRENCY', 2))
GOOGLE_DRIVE_IMPORT_MAX_RETRIES = int(os.getenv('GOOGLE_DRIVE_IMPORT_MAX_RETRIES', 3))
GOOGLE_DRIVE_IMPORT_RETRY_BACKOFF_SECONDS = int(os.getenv('GOOGLE_DRIVE_IMPORT_RETRY_BACKOFF_SECONDS', 15))

def _int_env(name, default):
    """Read an int setting, tolerating a present-but-empty variable.

    `.env` files routinely carry `KEY=` for "leave this unset", and a bare
    int('') raises ValueError at import time -- which takes the whole
    application down at startup rather than degrading. Blank means "use the
    default", which is what an empty line in a .env is meant to say.
    """
    raw = (os.getenv(name) or '').strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


# ---------------------------------------------------------------------------
# Vector store (apps.vector_store) -- semantic retrieval over college document
# content, so a future benchmarking criterion can pull the relevant evidence
# and hand it to an LLM.
#
# PostgreSQL stays the source of truth for every structured record. Pinecone
# holds only embeddings of document text plus the metadata needed to filter and
# cite them; nothing here replaces or duplicates a Django model.
#
# Entirely optional. When PINECONE_API_KEY / PINECONE_INDEX_NAME (or an
# embedding key) are unset, `apps.vector_store.services.indexer.is_enabled()`
# is False: no Celery task is queued, no row is written, and document upload,
# extraction, scoring and reports behave exactly as they did before this app
# existed. The API endpoints answer 503 with a clear reason rather than 500.
# ---------------------------------------------------------------------------
PINECONE_API_KEY = os.getenv('PINECONE_API_KEY', '')
PINECONE_INDEX_NAME = os.getenv('PINECONE_INDEX_NAME', '')
# Used only when creating the index (see docs/VECTOR_STORE.md); the SDK reads
# the index by name at runtime, so these two are documentation for operators
# rather than something the client sends on every call.
PINECONE_CLOUD = os.getenv('PINECONE_CLOUD', 'aws')
PINECONE_REGION = os.getenv('PINECONE_REGION', 'us-east-1')
# Optional. Institution isolation is enforced by metadata filtering (see
# apps.vector_store.services.search), so a namespace is not required; it is
# here for operators who want one index shared across environments.
PINECONE_NAMESPACE = os.getenv('PINECONE_NAMESPACE', '')

# How vectors get their embeddings:
#   integrated -- the Pinecone index embeds server-side (an index created with
#                 an `embed` config, e.g. llama-text-embed-v2). No embedding
#                 key or model is needed here; Pinecone owns both.
#   manual     -- this app embeds via EMBEDDING_* below and upserts raw vectors.
#   auto       -- (default) ask the index which it is, once per process, and
#                 cache it. Costs one describe_index call the first time a
#                 store is built, never in the request path.
# The two use different Pinecone APIs (upsert_records/search vs upsert/query),
# which is why this is a mode and not just a different embedding provider.
PINECONE_EMBEDDING_MODE = os.getenv('PINECONE_EMBEDDING_MODE', 'auto')

# Embeddings. Deliberately separate from the extraction AI settings above:
# Anthropic publishes no embedding endpoint, so a deployment running Claude for
# extraction still needs an OpenAI-compatible key here. Falls back to
# OPENAI_API_KEY / AI_API_KEY when those are usable -- see
# apps.vector_store.services.embeddings._resolve_api_key.
EMBEDDING_API_KEY = os.getenv('EMBEDDING_API_KEY', '')
EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'text-embedding-3-small')
# Blank means "derive from the model" (see embeddings.KNOWN_MODEL_DIMENSIONS).
# Set it only for a model this app does not know the width of.
EMBEDDING_DIMENSIONS = _int_env('EMBEDDING_DIMENSIONS', 0) or None
EMBEDDING_BASE_URL = os.getenv('EMBEDDING_BASE_URL', '')

# Chunking. A chunk never spans a page (page number is the citation this
# platform promises) and never splits a sentence unless one sentence is longer
# than the whole budget. Overlap must stay below the max or chunking cannot
# terminate -- apps.vector_store.services.chunking enforces that.
VECTOR_CHUNK_MAX_CHARS = _int_env('VECTOR_CHUNK_MAX_CHARS', 1200)
VECTOR_CHUNK_OVERLAP_CHARS = _int_env('VECTOR_CHUNK_OVERLAP_CHARS', 150)
# Below this a chunk is page furniture (a header, a page number) that would
# only compete with real evidence at search time.
VECTOR_CHUNK_MIN_CHARS = _int_env('VECTOR_CHUNK_MIN_CHARS', 40)

# Indexing retry policy, mirroring EXTRACTION_MAX_RETRIES above: recoverable
# failures back off exponentially, permanent ones fail the row immediately.
VECTOR_INDEX_MAX_RETRIES = _int_env('VECTOR_INDEX_MAX_RETRIES', 3)
VECTOR_INDEX_RETRY_BACKOFF_SECONDS = _int_env('VECTOR_INDEX_RETRY_BACKOFF_SECONDS', 20)

VECTOR_SEARCH_DEFAULT_TOP_K = _int_env('VECTOR_SEARCH_DEFAULT_TOP_K', 5)
# Hard ceiling, so a caller cannot ask for an unbounded result set.
VECTOR_SEARCH_MAX_TOP_K = _int_env('VECTOR_SEARCH_MAX_TOP_K', 50)

# Logging: without this, module-level `logging.getLogger(__name__)` calls in
# apps.* (extraction's pipeline/task logging in particular) fall back to
# Python's silent last-resort handler and never appear anywhere.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{asctime} {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': os.getenv('DJANGO_LOG_LEVEL', 'INFO'),
            'propagate': False,
        },
        'apps': {
            'handlers': ['console'],
            'level': os.getenv('APP_LOG_LEVEL', 'INFO'),
            'propagate': False,
        },
        'celery': {
            'handlers': ['console'],
            'level': os.getenv('CELERY_LOG_LEVEL', 'INFO'),
            'propagate': False,
        },
    },
}

# Production: email ADMINS the traceback of every server error (HTTP 500).
if not DEBUG and ADMINS and EMAIL_HOST_USER:
    LOGGING['handlers']['mail_admins'] = {
        'class': 'django.utils.log.AdminEmailHandler', 'level': 'ERROR', 'include_html': False,
    }
    LOGGING['loggers']['django.request'] = {
        'handlers': ['console', 'mail_admins'], 'level': 'ERROR', 'propagate': False,
    }

# Production hardening -- applied automatically whenever DEBUG is off, so
# there's no separate production settings module to remember to point at.
# Set DEBUG=False (the default) in .env for any real deployment.
if not DEBUG:
    SECURE_SSL_REDIRECT = os.getenv('SECURE_SSL_REDIRECT', 'True') == 'True'
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    # The container healthcheck calls this over plain HTTP from inside the container.
    SECURE_REDIRECT_EXEMPT = [r'^api/v1/health$']


# Slow-request diagnostics (config/request_diagnostics.py): log an API request slower than this, or running
# more database queries than this.
API_SLOW_REQUEST_MS = int(os.getenv('API_SLOW_REQUEST_MS', 1000))
API_SLOW_REQUEST_QUERIES = int(os.getenv('API_SLOW_REQUEST_QUERIES', 100))

# AI-QIF tags the rules leave for an expert get an AI second opinion (apps/facts/aiqif_tagging.ai_check_pending):
# accepted when the check agrees with at least this confidence; at most this many checks per document.
# Off by default under `manage.py test` (no unmocked AI call); the AI-check tests switch it on.
AIQIF_AI_CHECK_ENABLED = os.getenv(
    'AIQIF_AI_CHECK_ENABLED', 'false' if len(sys.argv) > 1 and sys.argv[1] == 'test' else 'true',
).strip().lower() not in ('', '0', 'false', 'off')
AIQIF_AI_CHECK_MIN_CONFIDENCE = float(os.getenv('AIQIF_AI_CHECK_MIN_CONFIDENCE', 0.8))
AIQIF_AI_CHECK_MAX_PER_DOCUMENT = int(os.getenv('AIQIF_AI_CHECK_MAX_PER_DOCUMENT', 40))


# Capability assessments are additive and opt-in until development inference is validated.
CAPABILITY_ASSESSMENT_ENABLED = os.getenv('CAPABILITY_ASSESSMENT_ENABLED', 'false').lower() == 'true'
CAPABILITY_MAX_HTTP_CALLS = int(os.getenv('CAPABILITY_MAX_HTTP_CALLS', '72'))
CAPABILITY_MAX_COST_USD = os.getenv('CAPABILITY_MAX_COST_USD', '2.00')
CAPABILITY_OUTPUT_TOKENS = int(os.getenv('CAPABILITY_OUTPUT_TOKENS', '12000'))
# The transformation plan's own spending allowance (capability/transformation_plan.py), added to a run's second-layer
# budget each time a plan job writes, beside its call allowance (transformation_plan.MAX_CALLS): one plan of nine
# pillars, tasks and their implementation steps, on the writing model costs well under this.
CAPABILITY_PLAN_MAX_COST_USD = os.getenv('CAPABILITY_PLAN_MAX_COST_USD', '5')
# Accuracy: 2 assesses every indicator packet twice and leaves any requirement the two passes disagree on unknown,
# routed to review (never credited). Doubles assessment requests: raise CAPABILITY_MAX_HTTP_CALLS (about 90) and
# CAPABILITY_MAX_COST_USD accordingly. Assessment cost does not grow with corpus size (packets are bounded).
# With CAPABILITY_GEMINI_REASONING_EFFORT=high, Gemini 3 requests take 60-160 s and can use ~23k thinking tokens; unless
# set explicitly, the policy then uses a 300 s request timeout and 48000 output tokens for the assessment stage.
CAPABILITY_AGREEMENT_PASSES = int(os.getenv('CAPABILITY_AGREEMENT_PASSES', '1'))
# Frozen into each run's execution policy.
# 'parts' (default): part-level judgment under the accreditation-reviewer standard, scored with partial credit
# (part_judgment.py). 'conditions': the earlier strict met/unknown judge, kept for comparison runs.
CAPABILITY_JUDGMENT = os.getenv('CAPABILITY_JUDGMENT', 'parts').strip().lower()
# A JSON object of settings an assessment on this server must have, e.g.
# {"CAPABILITY_AI_MODEL": "claude-haiku-5-5", "CAPABILITY_RETRIEVAL_MODE": "map", "EVIDENCE_MAP_SHAPE": "areas-every"}.
# A run refuses to start while any differs (apps/scoring/capability/execution.settings_not_met). Empty: none.
CAPABILITY_REQUIRED_SETTINGS = os.getenv('CAPABILITY_REQUIRED_SETTINGS', '').strip()
# Gemini thinking level for the assessor only; empty = AI_GEMINI_REASONING_EFFORT (which extraction keeps using).
CAPABILITY_GEMINI_REASONING_EFFORT = os.getenv('CAPABILITY_GEMINI_REASONING_EFFORT', '').strip() or None

# A different model for scoring only (assessment, follow-up questions and judgments, explanations, recommendations,
# plan evaluation); extraction keeps AI_API_KEY / AI_MODEL. Off while CAPABILITY_AI_API_KEY is empty. The key's
# format picks the provider (Anthropic "sk-ant-...", OpenAI "sk-..."); CAPABILITY_AI_BASE_URL sends it to any
# OpenAI-compatible host instead (DeepInfra, Ollama, Together...). CAPABILITY_AI_EFFORT is the reasoning effort for
# Claude and OpenAI models (none, low, medium, high, xhigh, max; empty = the model's default); Gemini keeps
# CAPABILITY_GEMINI_REASONING_EFFORT. Model and effort are frozen with each run, so the settings check shows a switch.
CAPABILITY_AI_API_KEY = os.getenv('CAPABILITY_AI_API_KEY', '').strip()
CAPABILITY_AI_MODEL = os.getenv('CAPABILITY_AI_MODEL', '').strip()
CAPABILITY_AI_BASE_URL = os.getenv('CAPABILITY_AI_BASE_URL', '').strip()
CAPABILITY_AI_EFFORT = os.getenv('CAPABILITY_AI_EFFORT', '').strip().lower() or None
# Effort for calls that write or route rather than judge (question planning and linking, answer checks, explanations,
# recommendations, plan parsing); empty = the judging effort. Applies to Gemini too (xhigh and max become high,
# none becomes minimal). Frozen with each run and second-layer job.
CAPABILITY_AI_WRITING_EFFORT = os.getenv('CAPABILITY_AI_WRITING_EFFORT', '').strip().lower() or None
# A different model for the jobs that only write text a reader sees (explanations, next steps, follow-up question
# planning), with the same key and host as CAPABILITY_AI_MODEL; empty = that model. Judging never uses it. Chosen by
# the writer test (30 Nov 2026): the reports are written by ~20 calls a run, against ~100 for judging, and the reader
# sees only the writing. Needs a price in apps/extraction/pricing like any scoring model.
CAPABILITY_AI_WRITING_MODEL = os.getenv('CAPABILITY_AI_WRITING_MODEL', '').strip()
# A second model reads the report text beside its evidence (capability/verify.py, 1 Dec 2026). off: not asked;
# report (default): labels stored and shown in the audit, nothing changed; repair: overstated and unsupported text
# corrected or left out, every correction checked like the writer's text. The model runs on the scoring key and host.
CAPABILITY_TEXT_VERIFY = os.getenv('CAPABILITY_TEXT_VERIFY', 'report').strip().lower()
CAPABILITY_TEXT_VERIFY_MODEL = os.getenv('CAPABILITY_TEXT_VERIFY_MODEL', 'claude-sonnet-5-5').strip()
# Prompt ceiling for models priced by prompt length (prompt_ceiling.py): empty = off. Each assessment request is sent
# with short IDs and, if its estimated prompt is still over the ceiling, rebuilt with a smaller keyword lane. 95000
# keeps Claude Haiku 5.5 under its 100,000-token price step. Estimated at CAPABILITY_PROMPT_BYTES_PER_TOKEN (2.6 is
# conservative for Claude; Gemini measured 3.36). Frozen with each run.
CAPABILITY_PROMPT_TOKEN_CEILING = int(os.getenv('CAPABILITY_PROMPT_TOKEN_CEILING', '').strip() or 0) or None
CAPABILITY_PROMPT_BYTES_PER_TOKEN = float(os.getenv('CAPABILITY_PROMPT_BYTES_PER_TOKEN', '').strip() or 2.6)
CAPABILITY_REQUEST_TIMEOUT_SECONDS = int(os.getenv('CAPABILITY_REQUEST_TIMEOUT_SECONDS', str(AI_REQUEST_TIMEOUT_SECONDS)))
# Optional stage overrides; selected values are frozen when an execution starts.
CAPABILITY_ASSESSMENT_OUTPUT_TOKENS = int(os.environ['CAPABILITY_ASSESSMENT_OUTPUT_TOKENS']) if os.getenv('CAPABILITY_ASSESSMENT_OUTPUT_TOKENS') else None
CAPABILITY_RECOMMENDATION_OUTPUT_TOKENS = int(os.environ['CAPABILITY_RECOMMENDATION_OUTPUT_TOKENS']) if os.getenv('CAPABILITY_RECOMMENDATION_OUTPUT_TOKENS') else None
CAPABILITY_ASSESSMENT_TIMEOUT_SECONDS = int(os.environ['CAPABILITY_ASSESSMENT_TIMEOUT_SECONDS']) if os.getenv('CAPABILITY_ASSESSMENT_TIMEOUT_SECONDS') else None
CAPABILITY_RECOMMENDATION_TIMEOUT_SECONDS = int(os.environ['CAPABILITY_RECOMMENDATION_TIMEOUT_SECONDS']) if os.getenv('CAPABILITY_RECOMMENDATION_TIMEOUT_SECONDS') else None
CAPABILITY_MAX_INPUT_TOKEN_BOUND = int(os.getenv('CAPABILITY_MAX_INPUT_TOKEN_BOUND', '131072'))
# Safety stop for one assessment run. Unset = sized from the call budget, indicator concurrency and request timeout
# (see capability.execution.policy), so a slow high-effort run is never cut off while each request is within its own
# timeout. Set a number to override.
CAPABILITY_MAX_DURATION_SECONDS = int(os.environ['CAPABILITY_MAX_DURATION_SECONDS']) if os.getenv('CAPABILITY_MAX_DURATION_SECONDS') else None
# Indicators judged at once (1-8). Packets are still built in order and results assembled in rubric order, so the
# decisions do not depend on this; it only shortens wall-clock time (high effort: ~2 h sequential -> ~30-40 min at 4).
# Default 1 keeps the strictly sequential request order; set 4 for pilot runs.
CAPABILITY_INDICATOR_CONCURRENCY = int(os.getenv('CAPABILITY_INDICATOR_CONCURRENCY', '1'))
CAPABILITY_STALE_SECONDS = int(os.getenv('CAPABILITY_STALE_SECONDS', '900'))

if EXTRACTION_QUEUE:
    CELERY_TASK_ROUTES['apps.scoring.tasks.run_capability_assessment'] = {'queue': EXTRACTION_QUEUE}

# Separate explicit opt-in; shares the configured per-execution capability budget ceilings.
CAPABILITY_RECOMMENDATIONS_ENABLED = os.getenv('CAPABILITY_RECOMMENDATIONS_ENABLED', 'false').lower() == 'true'
if EXTRACTION_QUEUE:
    CELERY_TASK_ROUTES['apps.scoring.capability.recommendation_execution.generate_recommendations'] = {'queue': EXTRACTION_QUEUE}

# Experimental, explicit plan interpretation; shares configured request/cost caps.
CAPABILITY_PLANS_ENABLED = os.getenv('CAPABILITY_PLANS_ENABLED', 'false').lower() == 'true'
# Plan checks (capability/plan_mapping.py): how many a sprint allows (failed checks are not counted), and each
# check's own call and spending ceilings (a check makes about 5 to 12 calls).
PLAN_EVALUATIONS_PER_SPRINT = int(os.getenv('PLAN_EVALUATIONS_PER_SPRINT', '10'))
PLAN_REVIEW_MAX_CALLS = int(os.getenv('PLAN_REVIEW_MAX_CALLS', '30'))
PLAN_REVIEW_MAX_COST_USD = os.getenv('PLAN_REVIEW_MAX_COST_USD', '5')

# Capability retrieval: installing weights never changes the live retrieval policy.
# Workers never download artifacts or use hosted embedding inference.
# The image bakes bge-small into BAKED_EMBEDDING_PATH (Dockerfile); an empty setting uses it when it is there.
BAKED_EMBEDDING_PATH = '/opt/embeddings/bge-small-en-v1.5'
CAPABILITY_EMBEDDING_PATH = os.getenv('CAPABILITY_EMBEDDING_PATH', '').strip() or (
    BAKED_EMBEDDING_PATH if os.path.isfile(os.path.join(BAKED_EMBEDDING_PATH, 'tokenizer.json')) else '')
CAPABILITY_EMBEDDING_MODEL = os.getenv('CAPABILITY_EMBEDDING_MODEL', 'BAAI/bge-small-en-v1.5')
CAPABILITY_RETRIEVAL_MODE = os.getenv('CAPABILITY_RETRIEVAL_MODE', 'bm25')
# Retrieval options for multi-document sprints (apps/scoring/capability/structure.py). All off by
# default; each is frozen into a run's retrieval policy when on, so a run keeps the options it started with.
# Exact duplicate pages (whitespace and case ignored) are read once.
CAPABILITY_DEDUPLICATE_PAGES = os.getenv('CAPABILITY_DEDUPLICATE_PAGES', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Experimental: routed picks inside NAAC metric sections plus a per-document share cap of the keyword
# lane. Offline tests showed no recall gain yet; keep off for assessments.
CAPABILITY_STRUCTURE_ROUTING = os.getenv('CAPABILITY_STRUCTURE_ROUTING', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Keyword selection passes over a window that mostly repeats (more than half its distinct words) a window
# already chosen from a different document, so restated text (AQAR, annexures) does not crowd out new evidence.
CAPABILITY_REPEAT_SKIP = os.getenv('CAPABILITY_REPEAT_SKIP', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Empty for the default 30,000 + 6,000 character packet; 'protected-baseline-then-discovery-wide-v1' for a
# 90,000-character keyword lane; 'protected-baseline-then-discovery-xwide-v1' for 200,000 (hybrid mode only;
# raise CAPABILITY_MAX_INPUT_TOKEN_BOUND to 400000).
CAPABILITY_RETRIEVAL_ALLOCATION = os.getenv('CAPABILITY_RETRIEVAL_ALLOCATION', '')
# Evidence-map mode (CAPABILITY_RETRIEVAL_MODE=map; apps/evidence_map/packet.py): each key indicator's packet is built
# from the pages the evidence map tagged for it, then a keyword fill (at least a third of the cap). Needs the sprint
# tagged with evidence_map_tag; without a map the run falls back to keyword mode at the wide budget (200,000, test 13's
# keyword lane), and records that it did. CAPABILITY_MAX_INPUT_TOKEN_BOUND must be at least twice that fallback
# (400000), which also covers twice the cap.
CAPABILITY_MAP_CAP_CHARS = int(os.getenv('CAPABILITY_MAP_CAP_CHARS', '').strip() or 60000)
# Map mode's fill (apps/evidence_map/packet.py): 'keyword' (default), or 'semantic', which first gives up to half of
# the fill to tags for other indicators closest in meaning to a requirement (apps/evidence_map/semantic.py; local
# embeddings, CAPABILITY_EMBEDDING_PATH). A run refuses to start in 'semantic' when the model is not provisioned.
CAPABILITY_MAP_FILL = os.getenv('CAPABILITY_MAP_FILL', 'keyword').strip().lower() or 'keyword'
# Map mode's same-area band (apps/evidence_map/packet.py, same-area-1): after an indicator's own tags, its packet also
# takes pages tagged direct or supporting for the other indicators of the same area, inside the tagged share. Off by
# default until measured (scripts/retrieval/compare.py, map_same_area).
CAPABILITY_MAP_SAME_AREA = os.getenv('CAPABILITY_MAP_SAME_AREA', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# The prompt shape whose map a run uses (one: all areas in one request per chunk; areas: one request per area).
EVIDENCE_MAP_SHAPE = os.getenv('EVIDENCE_MAP_SHAPE', 'one').strip() or 'one'
# Keyword mode only (CAPABILITY_RETRIEVAL_MODE=bm25): characters of keyword evidence per key indicator, 18,000 by
# default. Test 13's 200,000-character lane is this same keyword search (hybrid only added 6,000 characters), so
# keyword mode can read as widely without the embedding model. 200,000 reproduces test 13's keyword lane (its
# embedding tail added 4 of the 127 passages test 13 credited in full). 150,000 stays under Claude Haiku 5.5's
# 100,000-token price step but, offline on test 13's pages (24 Nov), reached 85 of those 127 against 104 at 200,000.
# Above the default it needs CAPABILITY_MAX_INPUT_TOKEN_BOUND of at least twice the value (400000 for 200,000), and
# test 13's page deduplication and repeat skipping (CAPABILITY_DEDUPLICATE_PAGES, CAPABILITY_REPEAT_SKIP) to match
# its evidence. Frozen with each run (retrieval_policy.keyword_chars) when it differs from the default.
CAPABILITY_KEYWORD_CHARS = int(os.getenv('CAPABILITY_KEYWORD_CHARS', '').strip() or 18000)
# Targeted extra search after part judgment (apps/scoring/capability/follow_up.py): parts every pass marked
# not found get one more search with the part's own description; only those conditions are judged again, and
# the second judgment can only add credit. Needs hybrid retrieval and CAPABILITY_JUDGMENT=parts. Adds up to one
# request per indicator per pass, so CAPABILITY_MAX_HTTP_CALLS must allow it (150 with two passes).
# With two agreement passes: conditions the passes disagree on get a third judgment (only those, one request per
# indicator). Condition judge: the majority state stands. Part judge: passes also disagree when their credits differ
# by 0.5 or more, and the median credit of the three passes stands (part_judgment.CREDIT_GAP).
CAPABILITY_TIE_BREAK = os.getenv('CAPABILITY_TIE_BREAK', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Ask once more, per pass, for requirements whose found parts all failed their quotations (quote-repair-v1, 22 Nov
# 2026; test 13 lost full credit on two requirements in one pass to quotations alone). Frozen per run.
CAPABILITY_PART_QUOTE_REPAIR = os.getenv('CAPABILITY_PART_QUOTE_REPAIR', 'true').strip().lower() in ('1', 'true', 'yes', 'on')
# Stored judgments (apps/stored_judgments; a stopgap against judge noise, approved 24 Nov 2026): a Stage 1 request
# identical to one an earlier run sent (same model, settings, prompt, schema and packet) reuses that run's answer
# instead of asking again, so re-running an unchanged college gives the same judgments. Everything after the answer
# runs again. Never the second layer. Frozen per run; the run lists the answers it reused.
CAPABILITY_STORED_JUDGMENTS = os.getenv('CAPABILITY_STORED_JUDGMENTS', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Extracted-evidence lane (reviewed_evidence.evidence_lane): adds the source page of each relevant extracted AI item
# to the indicator's packet (up to 18,000 characters), so evidence extraction found reaches the judge.
CAPABILITY_EVIDENCE_LANE = os.getenv('CAPABILITY_EVIDENCE_LANE', 'true').strip().lower() in ('1', 'true', 'yes', 'on')
CAPABILITY_FOLLOW_UP_SEARCH = os.getenv('CAPABILITY_FOLLOW_UP_SEARCH', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Follow-up questions about the depth of evidence (apps/scoring/capability/depth.py; skeleton, Nov 2026). Depth results
# are printed by the depth_* commands and stored in their own tables; they do not change the headline score in reports.
# The settings below hold the open decisions (see docs/capability/DEPTH_FOLLOW_UP_HANDOFF.md): decisions 1 and 2 are
# still open (1 defaults to the proposal's recommendation, 2 is left undecided); decision 3 is settled.
# Every key indicator is asked about (depth.plan_all, questions-0.2, 21 Nov 2026). The old default of 25 was a
# placeholder from the 11 Nov skeleton, not a rule; 0 now means no total cap (set a number only to cut the list).
DEPTH_MAX_QUESTIONS = int(os.getenv('DEPTH_MAX_QUESTIONS', '0'))
DEPTH_MISSING_QUESTION_SLOTS = int(os.getenv('DEPTH_MISSING_QUESTION_SLOTS', '10'))   # unused since questions-0.2
# Decision 1: 'on_contradiction' (an answer that contradicts the credited evidence withdraws the credit) or 'never'.
DEPTH_ANSWERS_CAN_LOWER = os.getenv('DEPTH_ANSWERS_CAN_LOWER', 'on_contradiction').strip().lower()
# Decision 2, taken 20 Nov 2026 (Siddharth deferred it to us): 'reserve'. DEPTH_CREDIT_SHARE of each credited
# requirement's credit is held until follow-up answers show depth (evidenced earns none of it back, substantiated half,
# strong all); frozen into each new run (capability/reserve.py). '' or 'separate': nothing held (runs for comparison).
# Q6 (walkthrough decision, 4 Dec 2026): Requests, Facts to check, Conflicts and gaps and the evidence review are
# InGage staff only until they are rebuilt for colleges. true opens them to institutions again.
COLLEGE_REVIEW_SCREENS = os.getenv('COLLEGE_REVIEW_SCREENS', 'false').strip().lower() in ('1', 'true', 'yes')
DEPTH_CREDIT_MODE = os.getenv('DEPTH_CREDIT_MODE', 'reserve').strip().lower()
DEPTH_CREDIT_SHARE = os.getenv('DEPTH_CREDIT_SHARE', '0.25')
# Decision 3, decided by Harsha (12 Nov 2026): a typed answer without a supporting document counts for nothing. 'ignore'
# (default): such answers never reach the judge, and a level that still rests on one falls back to evidenced.
# 'cap_one_level' and 'same' are kept only for comparison runs.
DEPTH_UNSUPPORTED_ANSWERS = os.getenv('DEPTH_UNSUPPORTED_ANSWERS', 'ignore').strip().lower()
# Second assessment layer (apps/scoring/capability/layer2.py; skeleton, Nov 2026). When true, an answer submitted
# through the API is searched for and checked in the request (one model call, unmetered); otherwise it waits for the
# layer2_check_pending command.
SECOND_LAYER_CHECK_ON_SUBMIT = os.getenv('SECOND_LAYER_CHECK_ON_SUBMIT', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Provisional medal levels on the final part-credit score (capability/action_plan.py), pending calibration across colleges.
# Since 15 Dec 2026 Bronze to Diamond, with the earlier names (Emerging to Leading) kept as small text (glossary "plain"). "name:score" pairs; the rubric's own badge policy stays not_calibrated.
CAPABILITY_PROVISIONAL_TIERS = os.getenv('CAPABILITY_PROVISIONAL_TIERS', 'Bronze:0,Silver:20,Gold:40,Platinum:60,Diamond:80')
# Second layer, for Harsha to confirm (design doc open question 1): can an answer count because the search found support
# in documents the institution had already submitted (or in the credited evidence itself), without a new attachment?
# true (default): yes, a record already submitted is evidence. false: only documents attached to the reply count.
SECOND_LAYER_CORPUS_SUPPORT = os.getenv('SECOND_LAYER_CORPUS_SUPPORT', 'true').strip().lower() in ('1', 'true', 'yes', 'on')
# Second-layer background jobs (apps/scoring/capability/second_layer_jobs.py): questions, checks, depth and the credit
# re-judgment run in Celery, every model call metered. Off by default, like recommendations. The budget is per
# provisional run, shared by all its jobs, frozen when the first job starts: SECOND_LAYER_MAX_HTTP_CALLS and
# SECOND_LAYER_MAX_COST_USD, or, when unset, the limits of the run's own assessment (a full re-judgment of every key
# indicator costs about what the assessment did). Raise one run's budget with `manage.py layer2_budget`.
# With jobs on, a submitted answer is checked by a job (SECOND_LAYER_CHECK_ON_SUBMIT is ignored), and the beat process
# starts checks for answers whose documents finished extraction (every SECOND_LAYER_SWEEP_SECONDS).
# Depth decision 1 (Harsha, 12 Nov 2026): answers can lower a score. 'apply' (default): a credited part that both
# re-judging passes find contradicted, each citing a passage the institution sent, loses its credit in the final
# result (layer2.merge_new_evidence); fully credited requirements an answer or document is routed to are re-judged
# for that. If one document would lower more than SECOND_LAYER_LOWERING_MAX_PER_DOCUMENT requirements, none of its
# lowerings are applied: they are held for review. 'flag': contradictions are listed for review and change nothing.
SECOND_LAYER_LOWERING = os.getenv('SECOND_LAYER_LOWERING', 'apply').strip().lower()
SECOND_LAYER_LOWERING_MAX_PER_DOCUMENT = int(os.getenv('SECOND_LAYER_LOWERING_MAX_PER_DOCUMENT', '3'))
# Compact re-judge for follow-up answers (apps/scoring/capability/compact.py; design 27 Nov). Each run's follow-up
# stage freezes these the first time it reads them (FollowUpSettings), so switching one changes only later runs, and a
# switch is a named change in a new standard version. Defaults stay whole / off / hidden until the replay tests pass.
REJUDGE_PACKET = os.getenv('REJUDGE_PACKET', 'whole').strip().lower()                  # whole | compact
REJUDGE_OTHER_REQUIREMENTS = os.getenv('REJUDGE_OTHER_REQUIREMENTS', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
REJUDGE_TYPED_ANSWER = os.getenv('REJUDGE_TYPED_ANSWER', 'hidden').strip().lower()     # shown | hidden
# Compact mode tags uploaded pages with the evidence map when they have no tags yet (about a tenth of a cent a page).
REJUDGE_TAG_UPLOADS = os.getenv('REJUDGE_TAG_UPLOADS', 'true').strip().lower() in ('1', 'true', 'yes', 'on')
REJUDGE_TAG_MAX_COST_USD = os.getenv('REJUDGE_TAG_MAX_COST_USD', '0.50')
SECOND_LAYER_JOBS_ENABLED = os.getenv('SECOND_LAYER_JOBS_ENABLED', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
# Score explanations (capability/explanations.py, Harsha's requirement of 12 Nov 2026): model-written, checked against
# the run's record. An explain job runs on its own after a final result is published when this is on; for a
# provisional run it is started from the API (operation 'explain').
SECOND_LAYER_EXPLAIN_AFTER_PUBLISH = os.getenv('SECOND_LAYER_EXPLAIN_AFTER_PUBLISH', 'true').strip().lower() in (
    '1', 'true', 'yes', 'on')
# Results publish themselves once their reports pass the draft gate, with their text written by jobs started on their
# own (capability/publication.py; Siddharth, 26 Nov 2026). Off: InGage staff publish from the staff panel.
# Make a result's reports (page and PDF) as soon as they are ready, so a college's first click is fast (3 Dec 2026).
# Off in the test suite, which has no worker; tests call report_views.prepare directly.
CAPABILITY_PREPARE_REPORTS = os.getenv('CAPABILITY_PREPARE_REPORTS', 'false' if TESTING else 'true').strip().lower() in (
    '1', 'true', 'yes', 'on')
CAPABILITY_AUTO_PUBLISH = os.getenv('CAPABILITY_AUTO_PUBLISH', 'true').strip().lower() in ('1', 'true', 'yes', 'on')
SECOND_LAYER_MAX_HTTP_CALLS = int(os.environ['SECOND_LAYER_MAX_HTTP_CALLS']) if os.getenv('SECOND_LAYER_MAX_HTTP_CALLS') else None
SECOND_LAYER_MAX_COST_USD = os.getenv('SECOND_LAYER_MAX_COST_USD', '').strip() or None
SECOND_LAYER_MAX_DURATION_SECONDS = int(os.environ['SECOND_LAYER_MAX_DURATION_SECONDS']) if os.getenv('SECOND_LAYER_MAX_DURATION_SECONDS') else None
SECOND_LAYER_SWEEP_SECONDS = int(os.getenv('SECOND_LAYER_SWEEP_SECONDS', '300'))
# The second-layer cost cap counts finished calls at their billed cost (tokens at the configured prices) and calls in
# flight at their worst-case reservation. Off: every call keeps its whole reservation (before 23 Nov; test 13 reserved
# $14.34 for $3.98 of calls).
SECOND_LAYER_SETTLE_TO_ACTUAL = os.getenv('SECOND_LAYER_SETTLE_TO_ACTUAL', 'true').strip().lower() in ('1', 'true', 'yes', 'on')
if SECOND_LAYER_JOBS_ENABLED:
    CELERY_BEAT_SCHEDULE['second-layer-check-sweep'] = {
        'task': 'apps.scoring.capability.second_layer_jobs.sweep_second_layer_checks',
        'schedule': float(SECOND_LAYER_SWEEP_SECONDS),
    }
# Directory for cached passage embeddings (keyed by model artifact and exact passage text). Empty = no cache,
# every run embeds its corpus again. Cached vectors are identical to fresh ones, so packets do not change.
CAPABILITY_EMBEDDING_CACHE_DIR = os.getenv('CAPABILITY_EMBEDDING_CACHE_DIR', '')

# Evidence map (apps/evidence_map; spec: claude.ai project doc claude/ai-ready-evidence-map-spec.md): every page read once
# against the rubric, tags stored per page. Map-mode runs read it (CAPABILITY_RETRIEVAL_MODE=map). The tagger uses its
# own key and model when EVIDENCE_MAP_AI_API_KEY is set, else the scoring model (CAPABILITY_AI_*, else AI_*).
# EVIDENCE_MAP_AI_EFFORT is Claude's effort for tagging (JSON output); EVIDENCE_MAP_MAX_COST_USD stops a pass from
# starting new requests once its metered spend reaches it.
EVIDENCE_MAP_AI_API_KEY = os.getenv('EVIDENCE_MAP_AI_API_KEY', '').strip()
EVIDENCE_MAP_AI_MODEL = os.getenv('EVIDENCE_MAP_AI_MODEL', '').strip()
EVIDENCE_MAP_AI_BASE_URL = os.getenv('EVIDENCE_MAP_AI_BASE_URL', '').strip()
EVIDENCE_MAP_AI_EFFORT = os.getenv('EVIDENCE_MAP_AI_EFFORT', 'low').strip().lower() or None
# After a completed tagging pass, the requirement check on the same map (apps/evidence_map/requirement_check.py);
# after a completed assessment, its credited quotations added to the map (apps/evidence_map/learn.py). Both off.
EVIDENCE_MAP_AUTO_CHECK = os.getenv('EVIDENCE_MAP_AUTO_CHECK', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
EVIDENCE_MAP_CHECK_MAX_COST_USD = float(os.getenv('EVIDENCE_MAP_CHECK_MAX_COST_USD', '0.5') or 0.5)
EVIDENCE_MAP_AUTO_LEARN = os.getenv('EVIDENCE_MAP_AUTO_LEARN', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
EVIDENCE_MAP_MAX_COST_USD = float(os.getenv('EVIDENCE_MAP_MAX_COST_USD', '').strip() or 5)
# Tag a sprint's new pages automatically once its extraction jobs have all finished (apps/evidence_map/tasks.py). Off by
# default: each pass calls the tagging model (about $1 per VISTAS-sized sprint on Claude Haiku 5.5 or GPT-6 Luna, est.).
EVIDENCE_MAP_AUTO_TAG = os.getenv('EVIDENCE_MAP_AUTO_TAG', 'false').strip().lower() in ('1', 'true', 'yes', 'on')
EVIDENCE_MAP_CONCURRENCY = int(os.getenv('EVIDENCE_MAP_CONCURRENCY', '').strip() or 4)
# A running tagging job older than this is taken as dead (its worker stopped) and no longer blocks a new one.
EVIDENCE_MAP_STALE_SECONDS = int(os.getenv('EVIDENCE_MAP_STALE_SECONDS', '').strip() or 6 * 3600)
if EXTRACTION_QUEUE:
    CELERY_TASK_ROUTES['apps.evidence_map.tasks.tag_sprint'] = {'queue': EXTRACTION_QUEUE}

# Demo display mask (apps/demo_mask; decided 25 Nov 2026): the name of a term list in apps/demo_mask/terms/ (e.g.
# "vistas") shows that institution and its campuses under another name ("ABC University") in every API response and
# report, PDFs included, and refuses downloads of original files (letterheads can't be masked). Stored data is never
# changed. Empty (the default): off, nothing changes. Restart the backend after changing it.
DEMO_NAME_MASK = os.getenv('DEMO_NAME_MASK', '').strip().lower()
