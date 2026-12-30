"""Django settings. Every value that varies comes from the environment (.env.example)."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR.parent / ".env")


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Set {name} in .env (see .env.example)")
    return value


DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
SECRET_KEY = "development-only" if DEBUG else required("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", *os.environ.get("ALLOWED_HOSTS", "").split()]

# "tomtom" needs a key. "open" needs none, and is for development only.
MAPS_PROVIDER = os.environ.get("MAPS_PROVIDER", "tomtom")
if MAPS_PROVIDER == "tomtom":
    TOMTOM_API_KEY = required("TOMTOM_API_KEY")
    # Visitors can read the map's key, so in production it must be a separate one.
    TOMTOM_MAP_KEY = os.environ.get("TOMTOM_MAP_KEY", "").strip()
    if not TOMTOM_MAP_KEY:
        TOMTOM_MAP_KEY = TOMTOM_API_KEY if DEBUG else required("TOMTOM_MAP_KEY")
    MAP_STYLE_URL = (
        "https://api.tomtom.com/style/1/style/22.2.1-*"
        f"?map=2/basic_street-light&key={TOMTOM_MAP_KEY}"
    )
elif MAPS_PROVIDER == "open" and DEBUG:
    MAP_STYLE_URL = "https://tiles.openfreemap.org/styles/positron"
else:
    raise ImproperlyConfigured('MAPS_PROVIDER must be "tomtom" ("open" works only with DEBUG)')

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = ["rest_framework", "trips"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Nothing is stored: every plan is computed from live routes and forecasts.
DATABASES = {}
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 8000},
    }
}

USE_TZ = True
TIME_ZONE = "UTC"

# The built frontend. During development Vite serves it instead.
FRONTEND_DIR = BACKEND_DIR.parent / "frontend" / "dist"
if FRONTEND_DIR.is_dir():
    WHITENOISE_ROOT = FRONTEND_DIR
    WHITENOISE_INDEX_FILE = True
    WHITENOISE_IMMUTABLE_FILE_TEST = r"^/assets/"

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# The map key can be limited to our address, which only works if it is sent.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "trips.views.handle_exception",
    # The endpoints are public and spend paid quota, so each visitor is limited.
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"plan": "15/min", "places": "120/min"},
    "NUM_PROXIES": 1,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    # httpx logs every request URL at INFO.
    "loggers": {"httpx": {"level": "WARNING"}},
}
