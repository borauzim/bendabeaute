import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent
load_dotenv(ROOT_DIR / '.env')

def env_bool(name, default=False):
    return os.getenv(name, str(default)).lower() == 'true'

DEBUG = env_bool('DJANGO_DEBUG')
SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', '')
if not SECRET_KEY:
    raise ImproperlyConfigured('Configurez DJANGO_SECRET_KEY dans .env.')
ALLOWED_HOSTS = os.getenv('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
CSRF_TRUSTED_ORIGINS = [v for v in os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if v]
CSRF_FAILURE_VIEW = 'config.views.erreur_csrf'
INSTALLED_APPS = [
    'django.contrib.admin', 'django.contrib.auth', 'django.contrib.contenttypes', 'django.contrib.sessions',
    'django.contrib.messages', 'django.contrib.staticfiles', 'rest_framework',
    'utilisateurs', 'salons', 'services', 'commandes', 'paiements', 'finances',
    'stocks', 'avis', 'abonnements', 'administration',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'config.middleware.PrivateResponseMiddleware',
]
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [ROOT_DIR / 'frontend'], 'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
    ]},
}]
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.sqlite3',
    'NAME': BASE_DIR / 'db.sqlite3',
    # SQLite sérialise les transactions d'écriture dès leur ouverture.
    'OPTIONS': {'timeout': 20, 'transaction_mode': 'IMMEDIATE'},
}}
AUTH_USER_MODEL = 'utilisateurs.Utilisateur'
# OTP/Google pour les utilisateurs ; mot de passe uniquement pour l’administration.
AUTHENTICATION_BACKENDS = [
    'utilisateurs.authentication.PasswordlessBackend',
    'utilisateurs.authentication.AdministratorBackend',
]
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'DEFAULT_PARSER_CLASSES': ['rest_framework.parsers.JSONParser'],
    'EXCEPTION_HANDLER': 'config.api.exception_handler',
}
LANGUAGE_CODE = 'fr-fr'
TIME_ZONE = 'Europe/Paris'
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
TEST_RUNNER = 'config.test_runner.SalonProTestRunner'
STATIC_URL = '/assets/'
STATICFILES_DIRS = [ROOT_DIR / 'frontend' / 'assets']
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_ROOT = BASE_DIR / 'media'
MEDIA_URL = '/media/'
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
EMAIL_TIMEOUT = 10
if not DEBUG and EMAIL_BACKEND != 'django.core.mail.backends.smtp.EmailBackend':
    raise ImproperlyConfigured('En production, configurez le backend SMTP pour envoyer les codes sans les afficher.')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'Benda Beauté <contact@bendabeaute.com>')
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')
OTP_TTL_SECONDS = int(os.getenv('OTP_TTL_SECONDS', '900'))
OTP_MAX_ATTEMPTS = int(os.getenv('OTP_MAX_ATTEMPTS', '5'))
OTP_REQUEST_COOLDOWN = int(os.getenv('OTP_REQUEST_COOLDOWN', '60'))
OTP_EMAIL_HOURLY_LIMIT = int(os.getenv('OTP_EMAIL_HOURLY_LIMIT', '5'))
OTP_IP_HOURLY_LIMIT = int(os.getenv('OTP_IP_HOURLY_LIMIT', '20'))
if not (1 <= OTP_MAX_ATTEMPTS <= 5 and 120 <= OTP_TTL_SECONDS <= 900
        and OTP_REQUEST_COOLDOWN >= 60 and 1 <= OTP_EMAIL_HOURLY_LIMIT <= 10
        and 1 <= OTP_IP_HOURLY_LIMIT <= 100):
    raise ImproperlyConfigured('Les paramètres OTP dépassent les limites de sécurité autorisées.')
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_AGE = 60 * 60 * 12
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
LOGGING = {
    'version': 1, 'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'WARNING'},
}

BENDABEAUTE_PUBLIC_URL = os.getenv('BENDABEAUTE_PUBLIC_URL', os.getenv('SALONPRO_PUBLIC_URL', '')).rstrip('/')
# Keep the former setting as an alias for existing deployments.
SALONPRO_PUBLIC_URL = BENDABEAUTE_PUBLIC_URL
SALONPRO_PAYMENT_INSTRUCTIONS = os.getenv('SALONPRO_PAYMENT_INSTRUCTIONS', '').strip()
PRIVATE_PAYMENT_ROOT = BASE_DIR / 'private_payments'
SALONPRO_OCR_ENGINE = os.getenv('SALONPRO_OCR_ENGINE', 'auto').lower()
TESSERACT_CMD = os.getenv('TESSERACT_CMD', 'tesseract')
TESSERACT_LANG = os.getenv('TESSERACT_LANG', 'fra+eng')
