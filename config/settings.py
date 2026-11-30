import os
import sys
from pathlib import Path
from uuid import UUID

import dj_database_url
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Без явного DJANGO_DEBUG отладка включена только для локальных команд manage.py
# (runserver, test, migrate). Боевой сервер (daphne/gunicorn через config.asgi или
# config.wsgi) стартует с выключенной отладкой и требует свой DJANGO_SECRET_KEY:
# забытая переменная больше не открывает отладочные страницы и общий ключ.
RUN_BY_MANAGE = Path(sys.argv[0]).name == "manage.py"
DEBUG = os.getenv("DJANGO_DEBUG", "1" if RUN_BY_MANAGE else "0") == "1"
DEVELOPMENT_SECRET_KEY = "django-insecure-local-development-only-change-before-deploy"
UNSAFE_SECRET_KEYS = {DEVELOPMENT_SECRET_KEY, "replace-with-a-long-random-secret"}
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = DEVELOPMENT_SECRET_KEY
    else:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG=0 "
                           "(a server started without DJANGO_DEBUG=1 runs in production mode)")
if not DEBUG and SECRET_KEY in UNSAFE_SECRET_KEYS:
    raise RuntimeError("Set a production DJANGO_SECRET_KEY.")

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "founder",
    "payments",
]

MIDDLEWARE = [
    "founder.hosting.HostedSiteMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "founder.security_middleware.RequestProtectionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

# A separate wildcard origin for user applications. Never use a path on the
# platform's origin: generated JavaScript must not access platform sessions.
BRUNOHOST_BASE_URL = os.getenv('BRUNOHOST_BASE_URL', 'http://localhost:8000' if DEBUG else '').rstrip('/')
# Optional static-only, opaque-origin sandbox for temporary path publication.
BRUNOHOST_PATH_MODE = os.getenv('BRUNOHOST_PATH_MODE', '0') == '1'
BRUNOHOST_PLATFORM_URL = os.getenv('BRUNOHOST_PLATFORM_URL', '').strip()
BRUNOHOST_ROOT = Path(os.getenv('BRUNOHOST_ROOT', str(BASE_DIR / '.runtime' / 'hosting')))
BRUNOHOST_ENGINE = os.getenv('BRUNOHOST_ENGINE', 'sandbox' if DEBUG and sys.platform == 'darwin' else 'disabled')
BRUNOHOST_DOCKER_IMAGE = os.getenv('BRUNOHOST_DOCKER_IMAGE', 'brunohost-worker:1')
BRUNOHOST_MAX_RUNNING = int(os.getenv('BRUNOHOST_MAX_RUNNING', '5'))
# Shared records and the release pointer commit in the same PostgreSQL transaction.
BRUNOHOST_SHARED_ENABLED = os.getenv('BRUNOHOST_SHARED_ENABLED', '0') == '1'
BRUNOHOST_SHARED_FILE_BYTES = int(os.getenv('BRUNOHOST_SHARED_FILE_BYTES', 4 * 1024**2))
BRUNOHOST_SHARED_STORAGE_BYTES = int(os.getenv('BRUNOHOST_SHARED_STORAGE_BYTES', 64 * 1024**2))
BRUNOHOST_SHARED_RECORDS = int(os.getenv('BRUNOHOST_SHARED_RECORDS', 20000))
BRUNOHOST_SHARED_MEMBERS = int(os.getenv('BRUNOHOST_SHARED_MEMBERS', 1000))
# Restrict generated backend publishing to reviewed projects during a beta.
BRUNOHOST_BACKEND_PROJECTS = frozenset(
    str(UUID(project.strip())) for project in os.getenv('BRUNOHOST_BACKEND_PROJECTS', '').split(',')
    if project.strip()
)
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "founder.context_processors.bruno_pet",
                "founder.context_processors.community",
                "founder.context_processors.plan",
                "payments.context_processors.wallet",

                "founder.context_processors.bruno_job",
            ],
            "builtins": ["founder.templatetags.ru"],
        },
    },
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# One process is enough for local development. Redis shares events between
# multiple workers (and the optional second Telegram server).
REDIS_URL = os.getenv("REDIS_URL", "")
CHANNEL_LAYERS = {"default": (
    {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {
        # redis-py 8 defaults to 5s, which races Channels' 5s blocking receive.
        "hosts": [{"address": REDIS_URL, "socket_timeout": 15, "socket_connect_timeout": 5}],
        "prefix": "cofounder",
    }}
    if REDIS_URL else {"BACKEND": "channels.layers.InMemoryChannelLayer"}
)}

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=60 if os.getenv("DATABASE_URL") else 0,
    )
}

AUTH_USER_MODEL = "founder.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ru-ru"
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "private_uploads"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

AI_PROVIDER = os.getenv("AI_PROVIDER", "demo").lower()
# Optional local inference for ordinary Bruno mentor messages.
BRUNO_LOCAL_CHAT = os.getenv("BRUNO_LOCAL_CHAT", "0") == "1" and sys.argv[1:2] != ["test"]
BRUNO_OLLAMA_URL = os.getenv("BRUNO_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
BRUNO_OLLAMA_MODEL = os.getenv("BRUNO_OLLAMA_MODEL", "gpt-oss:20b")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
GIGACHAT_MODEL = os.getenv("GIGACHAT_MODEL", "GigaChat-3-Pro")
GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
GIGACHAT_CA_BUNDLE = os.getenv("GIGACHAT_CA_BUNDLE", "")
# Lab coordination is short and independent from Bruno's conversation model.
LAB_BRUNO_MODEL = os.getenv("LAB_BRUNO_MODEL", "GigaChat-2-Pro")
LAB_BRUNO_PRICE_MODEL = os.getenv("LAB_BRUNO_PRICE_MODEL", "GigaChat-2-Pro")
# Conservative paid-equivalent estimate; free credits/package billing may differ.
LAB_BRUNO_RUB_PER_MILLION = os.getenv("LAB_BRUNO_RUB_PER_MILLION", "500")
CLOUDRU_MODEL = os.getenv("CLOUDRU_MODEL", "ai-sage/GigaChat3-10B-A1.8B")
LAB_CODE_PROVIDER = os.getenv("LAB_CODE_PROVIDER", "cloudru").lower()
# Temporary experiments: full model output, no ready modules or free editor.
LAB_RAW_AI_TEST_MODE = os.getenv("LAB_RAW_AI_TEST_MODE", "0") == "1" and sys.argv[1:2] != ["test"]
# Explicit, temporary local experiment; never enabled by .env on production.
LAB_UNRESTRICTED_TEST_MODE = DEBUG and os.getenv("LAB_UNRESTRICTED_TEST_MODE", "0") == "1" and sys.argv[1:2] != ["test"]
OFOX_CODE_MODEL = os.getenv("OFOX_CODE_MODEL", "openai/gpt-6.1-sol")
LAB_MODEL_ROUTING = os.getenv("LAB_MODEL_ROUTING", "1") == "1"
LAB_SOL_INPUT_USD_PER_MILLION = os.getenv("LAB_SOL_INPUT_USD_PER_MILLION", "2")
LAB_SOL_OUTPUT_USD_PER_MILLION = os.getenv("LAB_SOL_OUTPUT_USD_PER_MILLION", "10")
LAB_LUNA_INPUT_USD_PER_MILLION = os.getenv("LAB_LUNA_INPUT_USD_PER_MILLION", "0.10")
LAB_LUNA_OUTPUT_USD_PER_MILLION = os.getenv("LAB_LUNA_OUTPUT_USD_PER_MILLION", "0.50")
OFOX_CODE_API = os.getenv("OFOX_CODE_API", "responses").strip().lower()
OFOX_CODE_STREAM = os.getenv("OFOX_CODE_STREAM", "1").strip().lower() in {"1", "true", "yes"}
# Pin an upstream channel for reproducible tests; empty uses Ofox routing.
OFOX_PROVIDER_TYPE = os.getenv("OFOX_PROVIDER_TYPE", "").strip().lower()
OFOX_CODE_REASONING_EFFORT = os.getenv("OFOX_CODE_REASONING_EFFORT", "medium")
OFOX_PRICE_MODEL = os.getenv("OFOX_PRICE_MODEL", "openai/gpt-6.1-sol")
OFOX_INPUT_USD_PER_MILLION = os.getenv("OFOX_INPUT_USD_PER_MILLION", "2")
OFOX_OUTPUT_USD_PER_MILLION = os.getenv("OFOX_OUTPUT_USD_PER_MILLION", "10")
# An explicit accounting estimate, not a live currency quote or customer charge.
OFOX_USD_RUB_RATE = os.getenv("OFOX_USD_RUB_RATE", "100")
# Independent from AI_PROVIDER: website generation must not switch Bruno's model.
QWEN_CODE_MODEL = os.getenv("QWEN_CODE_MODEL", "Qwen/Qwen3-Coder-Next")
QWEN_CODE_MAX_TOKENS = int(os.getenv("QWEN_CODE_MAX_TOKENS", "24576"))
QWEN_CODE_TIMEOUT = float(os.getenv("QWEN_CODE_TIMEOUT", "300"))
LAB_REQUESTS_PER_DAY = int(os.getenv("LAB_REQUESTS_PER_DAY", "10"))
LAB_GLOBAL_REQUESTS_PER_DAY = int(os.getenv("LAB_GLOBAL_REQUESTS_PER_DAY", "300"))
# Trusted local blueprint only. Public deployment needs a separate runtime host.
LAB_BACKEND_RUNTIME_ENABLED = os.getenv("LAB_BACKEND_RUNTIME_ENABLED", "1" if DEBUG else "0") == "1"
LAB_BACKEND_MAX_RUNNING = 3
# A complete first design gets room to finish; edits remain small JSON patches.
LAB_CREATE_MAX_TOKENS = int(os.getenv("LAB_CREATE_MAX_TOKENS", "24576"))
LAB_PATCH_MAX_TOKENS = int(os.getenv("LAB_PATCH_MAX_TOKENS", "8192"))
LAB_SOL_PATCH_MAX_TOKENS = int(os.getenv("LAB_SOL_PATCH_MAX_TOKENS", "16384"))
LAB_EDIT_REPAIR_ATTEMPTS = max(1, min(3, int(os.getenv('LAB_EDIT_REPAIR_ATTEMPTS', '3'))))
LAB_CHAT_MAX_TOKENS = int(os.getenv("LAB_CHAT_MAX_TOKENS", "2048"))
LAB_PATCH_MAX_RESPONSE_CHARS = int(os.getenv("LAB_PATCH_MAX_RESPONSE_CHARS", "24000"))
LAB_PATCH_MAX_FIND_CHARS = int(os.getenv("LAB_PATCH_MAX_FIND_CHARS", "6000"))
LAB_PATCH_MAX_REPLACEMENT_CHARS = int(os.getenv("LAB_PATCH_MAX_REPLACEMENT_CHARS", "12000"))
LAB_CREATE_TEMPERATURE = float(os.getenv("LAB_CREATE_TEMPERATURE", "0.6"))
LAB_PATCH_TEMPERATURE = float(os.getenv("LAB_PATCH_TEMPERATURE", "0.2"))
QWEN_INPUT_BYTE_LIMIT = int(os.getenv("QWEN_INPUT_BYTE_LIMIT", "160000"))
if LAB_UNRESTRICTED_TEST_MODE:
    # Raw tests can inspect large diffs without inflating provider output budgets.
    LAB_PATCH_MAX_RESPONSE_CHARS = 1024000
    LAB_PATCH_MAX_FIND_CHARS = 1024000
    LAB_PATCH_MAX_REPLACEMENT_CHARS = 1024000
# RUB / million tokens, native Cloud.ru Qwen3-Coder-Next daytime rate incl. VAT.
# A model change requires its own matching price settings; no cheap-model fallback.
QWEN_PRICE_MODEL = os.getenv("QWEN_PRICE_MODEL", "Qwen/Qwen3-Coder-Next")
QWEN_INPUT_RUB_PER_MILLION = os.getenv("QWEN_INPUT_RUB_PER_MILLION", "122")
QWEN_OUTPUT_RUB_PER_MILLION = os.getenv("QWEN_OUTPUT_RUB_PER_MILLION", "244")
LAB_MAX_REQUEST_RUB = os.getenv("LAB_MAX_REQUEST_RUB", "60")
LAB_USER_DAILY_RUB = os.getenv("LAB_USER_DAILY_RUB", "100")
LAB_USER_MONTHLY_RUB = os.getenv("LAB_USER_MONTHLY_RUB", "500")
LAB_GLOBAL_DAILY_RUB = os.getenv("LAB_GLOBAL_DAILY_RUB", "1000")
LAB_GLOBAL_MONTHLY_RUB = os.getenv("LAB_GLOBAL_MONTHLY_RUB", "10000")
AI_MAX_OUTPUT_TOKENS = 900
# How many members must report a card before everyone sees "Опасно!" on it.
# The member who reported always sees the mark on their own screen.
CARD_REPORT_THRESHOLD = max(1, int(os.getenv("CARD_REPORT_THRESHOLD", "1")))
AI_REQUESTS_PER_MINUTE = int(os.getenv("AI_REQUESTS_PER_MINUTE", "12"))
AI_REQUESTS_PER_DAY = int(os.getenv("AI_REQUESTS_PER_DAY", "200"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 100
DATA_UPLOAD_MAX_NUMBER_FILES = 1
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
FILE_UPLOAD_HANDLERS = [
    "founder.upload_handlers.BoundedUploadHandler",
    "django.core.files.uploadhandler.MemoryFileUploadHandler",
    "django.core.files.uploadhandler.TemporaryFileUploadHandler",
]

SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "founder.auth_views.csrf_failure"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 3600 if not DEBUG else 0
SECURE_REFERRER_POLICY = "same-origin"
# Enable only behind a proxy that overwrites this header and shields the origin.
if os.getenv("DJANGO_TRUST_PROXY_HTTPS") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [value.strip() for value in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if value.strip()]

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_MINI_APP_URL = os.getenv("TELEGRAM_MINI_APP_URL", "")
CHAT_BUFFERED_RESPONSES = os.getenv("CHAT_BUFFERED_RESPONSES", "0") == "1"
BRUNO_HISTORY_CHAR_LIMIT = max(9000, min(60000, int(os.getenv("BRUNO_HISTORY_CHAR_LIMIT", "20000"))))
# Перед ответом Бруно отдельным коротким запросом обновляет картину проекта и
# выбирает ход наставника. В юнит-тестах выключено: они не должны ходить в сеть.
BRUNO_MENTOR_PLAN = os.getenv("BRUNO_MENTOR_PLAN", "1") == "1" and sys.argv[1:2] != ["test"]
# Поиск в открытых источниках для анализа рынка: exa (без ключа через MCP, с EXA_API_KEY через API,
# DuckDuckGo запасной), duckduckgo или off. В юнит-тестах выключен: они не ходят в сеть.
MARKET_SEARCH = "off" if sys.argv[1:2] == ["test"] else os.getenv("MARKET_SEARCH", "exa").lower()

# Separate complete model outputs for server and interface; no template modules.
LAB_BACKEND_STAGED_GENERATION = os.getenv("LAB_BACKEND_STAGED_GENERATION", "1").strip().lower() in {"1", "true", "yes"}

# Temporarily paused until surveys can be run inside the community.
KANO_SURVEYS_ENABLED = False
# --- Приём крипты (USDT TRC-20) напрямую на собственный кошелёк ---
# Сервер держит только публичный ключ (xpub) и не может распоряжаться деньгами.
PAYMENTS_ENABLED = os.getenv("PAYMENTS_ENABLED", "1" if DEBUG else "0") == "1"
PAYMENTS_XPUB = os.getenv("PAYMENTS_XPUB", "")
PAYMENTS_NETWORK = os.getenv("PAYMENTS_NETWORK", "tron")
PAYMENTS_TRONGRID_API_KEY = os.environ.get("PAYMENTS_TRONGRID_API_KEY", "")
PAYMENTS_USDT_CONTRACT = os.getenv("PAYMENTS_USDT_CONTRACT", "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t")
PAYMENTS_REQUIRED_CONFIRMATIONS = int(os.getenv("PAYMENTS_REQUIRED_CONFIRMATIONS", "19"))
PAYMENTS_INVOICE_TTL_MINUTES = int(os.getenv("PAYMENTS_INVOICE_TTL_MINUTES", "30"))
PAYMENTS_MAX_INVOICE_AMOUNT = os.getenv("PAYMENTS_MAX_INVOICE_AMOUNT", "1000")
PAYMENTS_RECEIVE_INDEX = int(os.getenv("PAYMENTS_RECEIVE_INDEX", "0"))

# --- Тарифы: цена Pro для страницы тарифов ---
# Ориентир: python manage.py lab_usage --ai-budget <руб.> --margin-percent <%>
PRO_PRICE_RUB = os.getenv("PRO_PRICE_RUB", "350")
PRO_DAYS = int(os.getenv("PRO_DAYS", "30"))
PRO_TEST_CHECKOUT_ENABLED = DEBUG and os.getenv("PRO_TEST_CHECKOUT_ENABLED", "1") == "1"

# Дочитывать страницы конкурентов целиком (agent-reach). В тестах сеть не трогаем, даже если поиск включён.
MARKET_READ_PAGES = sys.argv[1:2] != ["test"] and os.getenv("MARKET_READ_PAGES", "1") == "1"
