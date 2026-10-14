"""Check SMTP authentication locally without sending email or printing secrets."""
import os
from pathlib import Path
import smtplib
import socket
import ssl
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.conf import settings
from django.core.mail import get_connection

def main():
    if settings.EMAIL_BACKEND != 'django.core.mail.backends.smtp.EmailBackend':
        print('ERREUR : le backend email chargé ne correspond pas au mode SMTP.')
        print('Dans .env : EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend')
        return 1
    if not all([settings.EMAIL_HOST, settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD]):
        print('ERREUR : serveur SMTP, adresse expéditeur ou mot de passe manquant dans .env.')
        return 1
    connection = get_connection()
    try:
        connection.open()
        print('OK : connexion SMTP sécurisée et authentification réussies.')
        print('Aucun email envoyé. Redémarrez runserver et demandez un nouveau code dans le navigateur.')
        return 0
    except smtplib.SMTPAuthenticationError as error:
        print(f'ERREUR : authentification refusée (SMTP {error.smtp_code}).')
        print('Vérifiez EMAIL_HOST_USER et le mot de passe d’application associé à ce même compte.')
    except smtplib.SMTPResponseException as error:
        print(f'ERREUR : serveur SMTP en échec (code {error.smtp_code}).')
    except (socket.timeout, TimeoutError):
        print('ERREUR : délai dépassé. Vérifiez la connexion internet et l’accès au port SMTP.')
    except ssl.SSLError:
        print('ERREUR : connexion TLS impossible.')
    except PermissionError:
        print('ERREUR : accès réseau refusé dans cet environnement.')
    except OSError:
        print('ERREUR : serveur SMTP inaccessible. Vérifiez le serveur, le port et le réseau.')
    except Exception as error:
        print(f'ERREUR : connexion SMTP impossible ({type(error).__name__}).')
    finally:
        try:
            connection.close()
        except Exception:
            pass
    return 1

if __name__ == '__main__':
    sys.exit(main())
