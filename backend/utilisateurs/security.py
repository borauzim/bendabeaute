from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from .models import AuthQuota

def digest(value, purpose):
    return salted_hmac(purpose, value, secret=settings.SECRET_KEY, algorithm='sha256').hexdigest()

def ip_address(request):
    # Ne pas faire confiance à X-Forwarded-For fourni par le client.
    return request.META.get('REMOTE_ADDR', 'inconnue')

def consume_quota(rules):
    """Transaction d'écriture SQLite ; tous les quotas passent ou aucun n'est consommé."""
    now = timezone.now()
    with transaction.atomic():
        rows = []
        for value, limit, cooldown in sorted(rules):
            key = digest(value, 'auth-quota')
            AuthQuota.objects.get_or_create(cle=key, defaults={'fenetre': now})
            row = AuthQuota.objects.select_for_update().get(cle=key)
            if row.fenetre <= now - timedelta(hours=1):
                row.fenetre, row.compteur = now, 0
            if row.compteur >= limit or (cooldown and row.derniere_demande and
                    row.derniere_demande > now - timedelta(seconds=cooldown)):
                return False
            rows.append(row)
        for row in rows:
            row.compteur += 1
            row.derniere_demande = now
            row.save()
    return True
