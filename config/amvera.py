"""Production settings for one Amvera web process and persistent storage."""
from .settings import *  # noqa: F403
from urllib.parse import urlsplit

DEBUG = False
if SECRET_KEY in UNSAFE_SECRET_KEYS:
    raise RuntimeError("Set a production DJANGO_SECRET_KEY for Amvera.")
if TELEGRAM_MINI_APP_URL:
    public_host = urlsplit(TELEGRAM_MINI_APP_URL).hostname
    if public_host:
        ALLOWED_HOSTS = [*ALLOWED_HOSTS, public_host]
        CSRF_TRUSTED_ORIGINS = [*CSRF_TRUSTED_ORIGINS, TELEGRAM_MINI_APP_URL.rstrip("/")]
DATA_DIR = Path(os.getenv("AMVERA_DATA_DIR", "/data"))
if not os.getenv("DATABASE_URL"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 30},
    }}
MEDIA_ROOT = DATA_DIR / "private_uploads"
BRUNOHOST_ROOT = Path(os.getenv('BRUNOHOST_ROOT', str(DATA_DIR / 'hosting')))
BRUNOHOST_BASE_URL = os.getenv('BRUNOHOST_BASE_URL', '').rstrip('/')
BRUNOHOST_ENGINE = os.getenv('BRUNOHOST_ENGINE', 'disabled')
MIDDLEWARE = [
    MIDDLEWARE[0],  # Hosted origins must bypass Telegram's frame/CSP overrides.
    "founder.telegram_middleware.TelegramFrameMiddleware",
    *MIDDLEWARE[1:],
]
MIDDLEWARE.insert(MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
                  "whitenoise.middleware.WhiteNoiseMiddleware")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
SESSION_COOKIE_SAMESITE = "None"
CSRF_COOKIE_SAMESITE = "None"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# Laboratory preview uses a separate, local-only runtime.
LAB_BACKEND_RUNTIME_ENABLED = False
LAB_UNRESTRICTED_TEST_MODE = False
PAYMENTS_ENABLED = False

GIGACHAT_CA_BUNDLE = str(BASE_DIR / "certs" / "russian_trusted_root_ca_pem.crt")

# Temporary static-only publication, isolated by response-level CSP sandbox.
BRUNOHOST_PATH_MODE = os.getenv("BRUNOHOST_PATH_MODE", "1") == "1"
if BRUNOHOST_PATH_MODE and not BRUNOHOST_BASE_URL:
    BRUNOHOST_BASE_URL = TELEGRAM_MINI_APP_URL.rstrip('/')
