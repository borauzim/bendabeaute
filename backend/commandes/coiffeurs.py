from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.views import APIView
from abonnements.logic import AbonnementActif, subscription_data
from config.api import success, failure
from salons.coiffeurs import active_member
from salons.gestion import owner_salon
from salons.models import MembreSalon, Salon
from utilisateurs.permissions import EstCoiffeur, EstProprietaire
from .models import Commande
from .views import order_data


class AffectationInput(serializers.Serializer):
    coiffeur = serializers.UUIDField(allow_null=True)
    revision = serializers.IntegerField(min_value=1)


class AffectationCommandeView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]

    def patch(self, request, pk):
        serializer = AffectationInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            salon = owner_salon(request, lock=True)
            if not subscription_data(salon)['actif']:
                return failure('L’abonnement du salon est expiré. Renouvelez-le pour attribuer une commande.', 403)
            order = get_object_or_404(Commande.objects.select_for_update(), pk=pk, salon=salon)
            if order.revision != data['revision']:
                return failure('La commande a changé. Actualisez la liste.', 409)
            if order.statut not in {'EN_ATTENTE', 'EN_COURS'}:
                return failure('Une commande clôturée ne peut plus être réattribuée.', 409)
            if data['coiffeur'] and not MembreSalon.objects.filter(salon=salon, coiffeur_id=data['coiffeur'], actif=True, coiffeur__is_active=True, coiffeur__role='COIFFEUR').exists():
                return failure('Choisissez un coiffeur actif de votre salon.', 400)
            if order.coiffeur_id != data['coiffeur']:
                order.coiffeur_id = data['coiffeur']
                order.revision += 1
                order.save(update_fields=['coiffeur', 'revision', 'modifie_le'])
        return success(order_data(order), 'Attribution mise à jour.')


class CommandesCoiffeurView(APIView):
    permission_classes = [EstCoiffeur]

    def get(self, request):
        salon = active_member(request.user).salon
        rows = salon.commandes.filter(coiffeur=request.user).select_related('coiffeur')
        if request.query_params.get('actives') == 'true':
            rows = rows.filter(statut__in=['EN_ATTENTE', 'EN_COURS'])
        status = request.query_params.get('statut', '')
        if status:
            if status not in dict(Commande._meta.get_field('statut').choices):
                return failure('Statut invalide.')
            rows = rows.filter(statut=status)
        page = Paginator(rows, 20).get_page(request.query_params.get('page', 1))
        return success({'commandes': [order_data(row) for row in page], 'page': page.number,
                        'pages': page.paginator.num_pages, 'total': page.paginator.count,
                        'traitement_disponible': subscription_data(salon)['actif']})


class StatutCoiffeur(serializers.Serializer):
    statut = serializers.ChoiceField(choices=['EN_COURS', 'TERMINEE'])
    revision = serializers.IntegerField(min_value=1)


class CommandeCoiffeurDetailView(APIView):
    permission_classes = [EstCoiffeur, AbonnementActif]

    def patch(self, request, pk):
        serializer = StatutCoiffeur(data=request.data)
        serializer.is_valid(raise_exception=True)
        initial = active_member(request.user)
        with transaction.atomic():
            salon = get_object_or_404(Salon.objects.select_for_update(), pk=initial.salon_id,
                actif=True, configuration_terminee=True, proprietaire__is_active=True)
            if not MembreSalon.objects.filter(pk=initial.pk, coiffeur=request.user, actif=True).exists():
                return failure('Votre rattachement au salon a changé. Actualisez votre espace.', 403)
            if not subscription_data(salon)['actif']:
                return failure('L’abonnement du salon est expiré. Le propriétaire doit le renouveler.', 403)
            order = get_object_or_404(Commande.objects.select_for_update(), pk=pk, salon=salon, coiffeur=request.user)
            data = serializer.validated_data
            if order.revision != data['revision']:
                return failure('La commande a changé. Actualisez la liste.', 409)
            allowed = {'EN_ATTENTE': 'EN_COURS', 'EN_COURS': 'TERMINEE'}
            if allowed.get(order.statut) != data['statut']:
                return failure('Ce changement de statut n’est pas autorisé.', 409)
            order.statut = data['statut']
            order.revision += 1
            order.save(update_fields=['statut', 'revision', 'modifie_le'])
        return success(order_data(order), 'Commande mise à jour.')
