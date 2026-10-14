"""Configure SMTP locally without showing or logging the application password."""
from getpass import getpass
from pathlib import Path
import argparse
import sys
from dotenv import set_key

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / '.env'

def main():
    parser = argparse.ArgumentParser(description='Configurer les emails SMTP de SalonPro.')
    parser.add_argument('--host', help='Serveur SMTP fourni par votre messagerie.')
    args = parser.parse_args()
    if not ENV.is_file():
        print('Créez d’abord .env avec : .venv\\Scripts\\python.exe tools\\init_env.py')
        return 1
    host = args.host or input('Serveur SMTP : ').strip()
    email = input('Adresse email du compte expéditeur : ').strip()
    port_text = input('Port SMTP avec STARTTLS [587] : ').strip() or '587'
    if not host or any(c.isspace() for c in host) or '@' not in email or any(c.isspace() for c in email):
        print('Serveur ou adresse email invalide. Aucun changement effectué.')
        return 1
    try:
        port = int(port_text)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print('Port invalide. Aucun changement effectué.')
        return 1
    password = getpass('Mot de passe d’application (saisie masquée) : ')
    if not password or '\n' in password or '\r' in password:
        print('Mot de passe vide ou invalide. Aucun changement effectué.')
        return 1
    values = {
        'EMAIL_BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
        'EMAIL_HOST': host,
        'EMAIL_PORT': str(port),
        'EMAIL_HOST_USER': email,
        'EMAIL_HOST_PASSWORD': password,
        'EMAIL_USE_TLS': 'True',
        'DEFAULT_FROM_EMAIL': f'SalonPro <{email}>',
    }
    for key, value in values.items():
        set_key(str(ENV), key, value, quote_mode='always', encoding='utf-8')
    print('Configuration SMTP enregistrée dans .env. Le mot de passe reste local.')
    print('Redémarrez Django, puis demandez un code depuis la page de connexion.')
    print('Aucun email de test n’a été envoyé par cet outil.')
    return 0

if __name__ == '__main__':
    sys.exit(main())
