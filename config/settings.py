"""
Configuración del Mantenedor de Calificaciones Tributarias (caso nuam).

Todos los valores sensibles se leen desde variables de entorno (archivo .env en
local, gestor de secretos en producción). Nunca se escriben en el código.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(nombre, defecto=None, obligatorio=False):
    valor = os.environ.get(nombre, defecto)
    if obligatorio and not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}")
    return valor


def env_bool(nombre, defecto="False"):
    return env(nombre, defecto).lower() in ("1", "true", "si", "yes")


SECRET_KEY = env("DJANGO_SECRET_KEY", obligatorio=True)
DEBUG = env_bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = [o for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]
# Render entrega el dominio público en esta variable.
HOST_RENDER = env("RENDER_EXTERNAL_HOSTNAME", "")
if HOST_RENDER:
    ALLOWED_HOSTS.append(HOST_RENDER)
    CSRF_TRUSTED_ORIGINS.append(f"https://{HOST_RENDER}")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cuentas",
    "calificaciones",
    "carga",
    "auditoria",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "cuentas.middleware.DobleFactorMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "config.middleware.CabecerasSeguridadMiddleware",
]
# Sin Nginx (Render), los archivos estáticos los entrega WhiteNoise.
if env_bool("SERVIR_ESTATICOS"):
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "cuentas.context_processors.menu",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"

# ---------------- Bases de datos ----------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "mantenedor"),
        "USER": env("POSTGRES_USER", "mantenedor"),
        "PASSWORD": env("POSTGRES_PASSWORD", obligatorio=True),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}
# MongoDB: solo el log de auditoría. El usuario de la app tiene permisos de inserción y lectura.
MONGO_URI = env("MONGO_URI", "mongodb://localhost:27017/auditoria")
MONGO_DB = env("MONGO_DB", "auditoria")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "cuentas:login"
LOGIN_REDIRECT_URL = "cuentas:panel"

# ---------------- Autenticación (NIST SP 800-63B-4) ----------------
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
]
MAX_INTENTOS_FALLIDOS = 5
CLAVE_CIFRADO = env("CLAVE_CIFRADO", obligatorio=True)   # Fernet: cifra el secreto TOTP en la base

# ---------------- Sesión y cookies ----------------
SESSION_COOKIE_AGE = 900                 # 15 minutos de inactividad
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_HTTPONLY = True             # el token se envía en formularios, no lo lee JavaScript (hallazgo ZAP)

# ---------------- Transporte (detrás de Nginx con TLS) ----------------
USAR_HTTPS = env_bool("USAR_HTTPS", "True")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = USAR_HTTPS
SECURE_SSL_REDIRECT = USAR_HTTPS
SECURE_HSTS_SECONDS = 31536000 if USAR_HTTPS else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_PRELOAD = USAR_HTTPS
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# ---------------- Archivos subidos ----------------
TAMANO_MAXIMO_CSV = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = FILE_UPLOAD_MAX_MEMORY_SIZE = TAMANO_MAXIMO_CSV

# ---------------- Idioma ----------------
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------- Logs (monitoreo) ----------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"consola": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["consola"], "level": "INFO"},
    "loggers": {"django.security": {"handlers": ["consola"], "level": "WARNING", "propagate": False}},
}
