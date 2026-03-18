import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "django-insecure-dev-only-change-me")

DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() in {"1", "true", "yes", "y"}

ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()]


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'campaigns',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'adrobot.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'adrobot.wsgi.application'


DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.getenv("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
    }
}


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


LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


STATIC_URL = 'static/'

KEITARO_API_URL = os.getenv("KEITARO_API_URL", "").rstrip("/")
KEITARO_API_KEY = os.getenv("KEITARO_API_KEY", "")
KEITARO_DEFAULT_GROUP_ID = int(os.getenv("KEITARO_DEFAULT_GROUP_ID", "1"))
KEITARO_DEFAULT_SOURCE_ID = int(os.getenv("KEITARO_DEFAULT_SOURCE_ID", "1"))
KEITARO_DEFAULT_DOMAIN_ID = int(os.getenv("KEITARO_DEFAULT_DOMAIN_ID", "1"))
KEITARO_CAMPAIGN_EXTRA_JSON = os.getenv("KEITARO_CAMPAIGN_EXTRA_JSON", "").strip()
KEITARO_STREAM_GOOGLE_JSON = os.getenv("KEITARO_STREAM_GOOGLE_JSON", "").strip()
KEITARO_STREAM_OFFER_JSON = os.getenv("KEITARO_STREAM_OFFER_JSON", "").strip()
KEITARO_STREAM_GOOGLE_ACTION_TYPE = os.getenv("KEITARO_STREAM_GOOGLE_ACTION_TYPE", "http").strip()
KEITARO_STREAM_OFFER_ACTION_TYPE = os.getenv("KEITARO_STREAM_OFFER_ACTION_TYPE", "http").strip()
KEITARO_STREAM_OFFER_SCHEMA = os.getenv("KEITARO_STREAM_OFFER_SCHEMA", "landings").strip()
KEITARO_STREAM_OFFER_ACTION_PAYLOAD_TEMPLATE = os.getenv("KEITARO_STREAM_OFFER_ACTION_PAYLOAD_TEMPLATE", "").strip()

KEITARO_DOMAIN_NAME = os.getenv("KEITARO_DOMAIN_NAME", "").strip()
KEITARO_GROUP_NAME = os.getenv("KEITARO_GROUP_NAME", "").strip()
KEITARO_TRAFFIC_SOURCE_NAME = os.getenv("KEITARO_TRAFFIC_SOURCE_NAME", "").strip()
KEITARO_GROUP_TYPE = os.getenv("KEITARO_GROUP_TYPE", "campaigns").strip()

KEITARO_CAMPAIGN_TYPE = os.getenv("KEITARO_CAMPAIGN_TYPE", "position").strip()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.getenv("DJANGO_LOG_LEVEL", "INFO")},
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
