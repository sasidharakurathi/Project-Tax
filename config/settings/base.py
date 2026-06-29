"""
Base settings shared across all environments for TaxPilot AI.

Environment-specific overrides live in ``dev.py`` and ``prod.py``.
Configuration is read from the environment (12-factor) via ``django-environ``.
"""
from __future__ import annotations

from pathlib import Path

import environ

# BASE_DIR points at the repository root (the folder containing manage.py).
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
)

# Read .env if present (dev convenience; prod uses real env vars).
env_file = BASE_DIR / ".env"
if env_file.exists():
    env.read_env(str(env_file))

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-change-me")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "django_htmx",
]

# Local apps follow Domain-Driven Design: each is a bounded context.
LOCAL_APPS = [
    "apps.core",          # shared kernel: base models, audit, repositories
    "apps.accounts",      # users, tax profiles, RBAC
    "apps.taxengine",     # configurable, DB-driven tax rules + calculations
    "apps.dashboard",     # financial-year overview UI
    "apps.documents",     # Phase 1: document upload + parsing pipeline
    "apps.banking",       # Phase 1: bank accounts, transactions, categorisation
    "apps.income",        # Phase 2: salary records, freelance invoices
    "apps.investments",   # Phase 2: 80C/80D/NPS/home-loan deduction tracking
    "apps.expenses",      # Phase 2: manual cash/non-bank expense entries
    "apps.aiassistant",   # Phase 3: AI assistant, RAG, tool calling
    # Future bounded contexts:
    # "apps.gst", "apps.compliance", "apps.reports",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "apps.core.middleware.AuditContextMiddleware",
]

ROOT_URLCONF = "config.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database — overridden per environment.
# ---------------------------------------------------------------------------
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
    )
}

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Argon2 preferred for password hashing.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

LOGIN_URL = "/admin/login/"
LOGIN_REDIRECT_URL = "/"

# ---------------------------------------------------------------------------
# I18N / TZ — defaults tuned for Indian taxpayers.
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static & media
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TIMEZONE = TIME_ZONE

# ---------------------------------------------------------------------------
# AI Assistant (Phase 3)
# ---------------------------------------------------------------------------
# Primary models via Gemini API (free tier: 15 RPM, 1500 RPD, unlimited TPM).
GEMINI_PRIMARY_MODEL = env("GEMINI_PRIMARY_MODEL", default="gemma-4-31b-it")
GEMINI_SECONDARY_MODEL = env("GEMINI_SECONDARY_MODEL", default="gemma-4-26b-a4b-it")
GEMINI_RPM_LIMIT = env.int("GEMINI_RPM_LIMIT", default=15)
GEMINI_RPD_LIMIT = env.int("GEMINI_RPD_LIMIT", default=1500)
# Future providers slot in here via env vars (no code changes needed).
OLLAMA_BASE_URL = env("OLLAMA_BASE_URL", default="http://localhost:11434")
VECTOR_STORE_DIR = BASE_DIR / "vector_store"
TAX_DOCS_DIR = BASE_DIR / "data" / "tax_docs"

# Field-level encryption key for sensitive PII (PAN, account numbers).
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}
