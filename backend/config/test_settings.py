# Base isolée pour les tests ; jamais utilisée implicitement en production.
import os
os.environ.setdefault('DJANGO_SECRET_KEY', 'cle-uniquement-pour-tests-isoles-sans-valeur-en-production')
os.environ.setdefault('DJANGO_DEBUG', 'True')
from .settings import *  # noqa: F403
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:',
                         'OPTIONS': {'timeout': 20, 'transaction_mode': 'IMMEDIATE'}}}
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
PASSWORD_HASHERS = ['django.contrib.auth.hashers.PBKDF2PasswordHasher']
