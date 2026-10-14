"""Emails transactionnels de connexion Benda Beauté, en HTML et texte."""
from email.mime.image import MIMEImage
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone


def contexte_code(email, code, ttl_seconds):
    minutes, seconds = divmod(ttl_seconds, 60)
    if seconds:
        duration = f'{minutes} min {seconds} s' if minutes else f'{seconds} secondes'
    else:
        duration = f'{minutes} minute' + ('s' if minutes != 1 else '')
    return {'email': email, 'code': code, 'validite': duration,
            'annee': timezone.localdate().year, 'logo_url': 'cid:salonpro-logo'}


def envoyer_code_connexion(email, code, ttl_seconds):
    context = contexte_code(email, code, ttl_seconds)
    text = render_to_string('utilisateurs/emails/otp.txt', context)
    html = render_to_string('utilisateurs/emails/otp.html', context)
    message = EmailMultiAlternatives(
        subject='Votre code de connexion Benda Beauté', body=text,
        from_email=settings.DEFAULT_FROM_EMAIL, to=[email],
        headers={'Auto-Submitted': 'auto-generated', 'X-Auto-Response-Suppress': 'All'},
    )
    # Le logo est embarqué : il ne dépend ni d’un domaine public ni d’une image distante.
    message.mixed_subtype = 'related'
    message.attach_alternative(html, 'text/html')
    logo = MIMEImage((settings.ROOT_DIR / 'frontend/assets/images/icon-192.png').read_bytes(), _subtype='png')
    logo.add_header('Content-ID', '<salonpro-logo>')
    logo.add_header('Content-Disposition', 'inline', filename='salonpro-logo.png')
    message.attach(logo)
    if message.send(fail_silently=False) != 1:
        raise RuntimeError('Email non envoyé.')
