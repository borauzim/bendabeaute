"""Données de l'espace coiffeur, limitées à son salon et à son activité."""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView
from abonnements.logic import subscription_data
from config.api import success
from finances.models import MouvementFinancier
from utilisateurs.permissions import EstCoiffeur, EstProprietaire
from utilisateurs.serializers import UtilisateurSerializer
from .models import MembreSalon, DemandeAdhesion
from .gestion import owner_salon, member_name
from .serializers import CoiffureSerializer


def active_member(user):
    if not user.profil_complet:
        raise PermissionDenied('Complétez votre identité et votre numéro WhatsApp avant de rejoindre un salon.')
    return get_object_or_404(MembreSalon.objects.select_related('salon'), coiffeur=user, actif=True,
                            salon__actif=True, salon__configuration_terminee=True,
                            salon__proprietaire__is_active=True)


class CoiffeurEspaceView(APIView):
    permission_classes = [EstCoiffeur]

    def get(self, request):
        user = request.user
        member = MembreSalon.objects.filter(coiffeur=user, actif=True, salon__actif=True,
                    salon__configuration_terminee=True, salon__proprietaire__is_active=True).select_related('salon').first()
        requests = DemandeAdhesion.objects.filter(coiffeur=user).select_related('salon')
        pending = requests.filter(statut='EN_ATTENTE').first() or requests.first()
        state = 'PROFIL' if not user.profil_complet else 'MEMBRE' if member else 'EN_ATTENTE' if pending and pending.statut == 'EN_ATTENTE' else 'REFUSEE' if pending and pending.statut == 'REFUSEE' else 'A_REJOINDRE'
        salon = member.salon if member and state == 'MEMBRE' else None
        return success({'etat': state, 'utilisateur': UtilisateurSerializer(user).data,
            'demande': {'id': str(pending.pk), 'salon': pending.salon.nom, 'statut': pending.statut,
                         'date_creation': pending.date_creation} if pending else None,
            'salon': {'id': str(salon.pk), 'nom': salon.nom, 'adresse': salon.adresse,
                      'telephone': salon.telephone, 'horaires': salon.horaires,
                      'logo_url': f'/api/salons/{salon.slug}/logo/' if salon.logo else None,
                      'url_publique': salon.get_absolute_url(),
                      'taux_usd_cdf': str(salon.taux_usd_cdf) if salon.taux_usd_cdf else None,
                      'abonnement_actif': subscription_data(salon)['actif']} if salon else None})


class CoiffeurCatalogueView(APIView):
    permission_classes = [EstCoiffeur]

    def get(self, request):
        salon = active_member(request.user).salon
        services = []
        for row in salon.prestations.filter(actif=True, coiffure__actif=True).select_related('coiffure'):
            converted = {'CDF': None, 'USD': None}
            if row.prix is not None and row.devise_prix in converted:
                converted[row.devise_prix] = str(row.prix)
                if salon.taux_usd_cdf:
                    target = 'USD' if row.devise_prix == 'CDF' else 'CDF'
                    value = row.prix / salon.taux_usd_cdf if target == 'USD' else row.prix * salon.taux_usd_cdf
                    converted[target] = str(value.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
            services.append({'id': row.pk, 'coiffure': CoiffureSerializer(row.coiffure).data,
                             'prix': str(row.prix) if row.prix is not None else None,
                             'devise': row.devise_prix, 'prix_convertis': converted})
        return success({'prestations': services})


class PeriodeCoiffeur(serializers.Serializer):
    debut = serializers.DateField(required=False)
    fin = serializers.DateField(required=False)

    def validate(self, attrs):
        today = timezone.localdate()
        attrs.setdefault('debut', today.replace(day=1))
        attrs.setdefault('fin', today)
        if attrs['debut'] > attrs['fin'] or attrs['fin'] - attrs['debut'] > timedelta(days=366):
            raise serializers.ValidationError('Choisissez une période dans le bon ordre et de 366 jours maximum.')
        return attrs


def totals(rows):
    values = rows.aggregate(cdf=Sum('montant_cdf'), usd=Sum('montant_usd'), quantity=Sum('quantite'))
    return {'CDF': str((values['cdf'] or Decimal(0)).quantize(Decimal('.01'))),
            'USD': str((values['usd'] or Decimal(0)).quantize(Decimal('.01'))),
            'prestations': values['quantity'] or 0}


class CoiffeurActiviteView(APIView):
    permission_classes = [EstCoiffeur]

    def get(self, request):
        salon = active_member(request.user).salon
        serializer = PeriodeCoiffeur(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        period = serializer.validated_data
        own = MouvementFinancier.objects.filter(salon=salon, coiffeur=request.user,
                                                 type='RECETTE', annule=False)
        rows = own.filter(date__gte=period['debut'], date__lte=period['fin'])
        page = Paginator(rows, 25).get_page(request.query_params.get('page', 1))
        orders = salon.commandes.filter(coiffeur=request.user)
        return success({**period, 'encaissements': totals(rows),
            'aujourdhui': totals(own.filter(date=timezone.localdate())),
            'commandes_en_attente': orders.filter(statut='EN_ATTENTE').count(),
            'commandes_en_cours': orders.filter(statut='EN_COURS').count(),
            'commandes_terminees': orders.filter(statut='TERMINEE', modifie_le__date__gte=period['debut'], modifie_le__date__lte=period['fin']).count(),
            'mouvements': [{'id': str(row.pk), 'date': row.date, 'libelle': row.libelle,
                           'quantite': row.quantite, 'montant_cdf': str(row.montant_cdf),
                           'montant_usd': str(row.montant_usd), 'mode_paiement': row.mode_paiement}
                          for row in page], 'page': page.number, 'pages': page.paginator.num_pages,
            'total': page.paginator.count})


class ActiviteMembreProprietaireView(APIView):
    """Consultation en lecture seule de l'activitÃ© d'un membre par son propriÃ©taire."""
    permission_classes = [EstProprietaire]

    def get(self, request, membre_id):
        salon = owner_salon(request.user)
        member = get_object_or_404(MembreSalon.objects.select_related('coiffeur'),
                                   pk=membre_id, salon=salon, actif=True, coiffeur__is_active=True)
        serializer = PeriodeCoiffeur(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        period = serializer.validated_data
        user = member.coiffeur
        rows = MouvementFinancier.objects.filter(salon=salon, coiffeur=user, type='RECETTE', annule=False,
                    date__gte=period['debut'], date__lte=period['fin']).order_by('-date', '-cree_le')
        page = Paginator(rows, 25).get_page(request.query_params.get('page', 1))
        orders = salon.commandes.filter(coiffeur=user)
        return success({'coiffeur': {'nom': member_name(user), 'email': user.email,
                    'telephone': user.telephone, 'telephones': user.telephones},
            'debut': period['debut'], 'fin': period['fin'], 'encaissements': totals(rows),
            'commandes': {'en_attente': orders.filter(statut='EN_ATTENTE').count(),
                          'en_cours': orders.filter(statut='EN_COURS').count(),
                          'terminees': orders.filter(statut='TERMINEE').count()},
            'mouvements': [{'date': row.date, 'libelle': row.libelle, 'quantite': row.quantite,
                            'montant_cdf': str(row.montant_cdf), 'montant_usd': str(row.montant_usd),
                            'mode_paiement': row.mode_paiement} for row in page],
            'page': page.number, 'pages': page.paginator.num_pages, 'total': page.paginator.count})
