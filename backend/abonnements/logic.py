import calendar
import math
from decimal import Decimal, InvalidOperation
from datetime import timedelta
from django.utils import timezone
from rest_framework.permissions import BasePermission, SAFE_METHODS
from rest_framework.exceptions import PermissionDenied

PRIX_MENSUEL = 10000
OFFRES = {'MENSUEL': {'nom': 'Un mois', 'montant_cdf': 10000, 'montant_usd': 5, 'mois': 1},
          'ANNUEL': {'nom': 'Un an', 'montant_cdf': 100000, 'montant_usd': 50, 'mois': 12}}
OPERATEURS = {'AIRTEL': {'nom': 'Airtel Money', 'numero': '0980519886'},
              'ORANGE': {'nom': 'Orange Money', 'numero': '0893569641'},
              'MPESA': {'nom': 'M-Pesa', 'numero': '0819863993'}}
BENEFICIAIRE = 'MAPENDO FRANCIS'


def credit_amount(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite() or not 0 < amount <= Decimal('99999999999999.9999'):
        return None
    if amount.normalize().as_tuple().exponent < -4:
        return None
    return amount


def offer_for_amount(value, currency='CDF'):
    if currency not in {'CDF', 'USD'}:
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite():
        return None
    if amount >= OFFRES['ANNUEL'][f'montant_{currency.lower()}']:
        return 'ANNUEL'
    if amount >= OFFRES['MENSUEL'][f'montant_{currency.lower()}']:
        return 'MENSUEL'
    return None


def subscription_data(salon, now=None):
    now = now or timezone.now()
    trial_end = salon.essai_debut + timedelta(days=7) if salon.essai_eligible else salon.date_creation
    paid = salon.abonnement_jusqua and salon.abonnement_jusqua > now
    trial = salon.essai_eligible and trial_end > now
    end = salon.abonnement_jusqua if paid else trial_end
    suspended = bool(salon.abonnement_suspendu_admin)
    return {'statut': 'ACTIF' if paid else 'ESSAI' if trial else 'EXPIRE',
            'actif': bool((paid or trial) and not suspended), 'suspendu_admin': suspended,
            'motif_suspension_admin': salon.abonnement_suspension_motif if suspended else '',
            'essai_fin': trial_end, 'expire_le': end,
            'jours_restants': max(0, math.ceil((end - now).total_seconds() / 86400)),
            'prix_mensuel_cdf': PRIX_MENSUEL, 'prix_annuel_cdf': 100000,
            'prix_mensuel_usd': 5, 'prix_annuel_usd': 50, 'duree_essai_jours': 7}


def add_months(value, months):
    year, offset = divmod(value.year * 12 + value.month - 1 + months, 12)
    month = offset + 1
    return value.replace(year=year, month=month, day=min(value.day, calendar.monthrange(year, month)[1]))


def next_month(value):
    return add_months(value, 1)


def require_active_subscription(salon):
    """Revérifie l'abonnement sur le salon verrouillé avant une écriture."""
    if not subscription_data(salon)['actif']:
        raise PermissionDenied(AbonnementActif.message)


class AbonnementActif(BasePermission):
    message = 'Le salon est en lecture seule : renouvelez l’abonnement pour reprendre les modifications et les opérations.'

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        salon = None
        if request.user.is_authenticated and request.user.role == 'PROPRIETAIRE':
            salons = request.user.salons_possedes.filter(actif=True, configuration_terminee=True)
            selected_id = request.session.get('salon_actif_id')
            salon = salons.filter(pk=selected_id).first() if selected_id else None
            salon = salon or salons.order_by('date_creation', 'pk').first()
        elif request.user.is_authenticated and request.user.role == 'COIFFEUR':
            from salons.models import MembreSalon
            member = MembreSalon.objects.select_related('salon').filter(
                coiffeur=request.user, actif=True, salon__actif=True,
                salon__configuration_terminee=True, salon__proprietaire__is_active=True,
            ).first()
            salon = member.salon if member else None
        return bool(salon and subscription_data(salon)['actif'])
