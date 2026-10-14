"""Gestion du salon : toutes les ressources sont filtrées par propriétaire."""
from decimal import Decimal
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from config.api import success, failure
from utilisateurs.permissions import EstProprietaire
from services.models import PrestationSalon
from .models import Salon, MembreSalon, DemandeAdhesion
from .serializers import CoiffureSerializer, LogoSalonSerializer
from abonnements.logic import subscription_data, AbonnementActif, require_active_subscription


def owner_salon(user, lock=False):
    rows = Salon.objects.select_for_update() if lock else Salon.objects
    return get_object_or_404(rows, proprietaire=user, actif=True, configuration_terminee=True)


def member_name(user):
    return ' '.join(part for part in [user.prenom, user.nom, user.post_nom] if part) or user.email


def salon_data(salon):
    return {'id': str(salon.pk), 'nom': salon.nom, 'description': salon.description,
            'commandes_activees': salon.commandes_activees, 'abonnement': subscription_data(salon),
            'adresse': salon.adresse, 'telephone': salon.telephone, 'horaires': salon.horaires,
            'devise': salon.devise, 'logo_url': '/api/salons/configuration/logo/' if salon.logo else None,
            'taux_usd_cdf': str(salon.taux_usd_cdf) if salon.taux_usd_cdf is not None else None,
            'taux_modifie_le': salon.taux_modifie_le, 'url_publique': salon.get_absolute_url(),
            'equipe': [{'id': str(member.coiffeur_id), 'membre_id': member.pk, 'nom': member_name(member.coiffeur)}
                       for member in salon.equipe.filter(actif=True, coiffeur__is_active=True).select_related('coiffeur')]}


class ParametresSerializer(serializers.Serializer):
    nom = serializers.CharField(max_length=180, required=False)
    description = serializers.CharField(max_length=2000, allow_blank=True, required=False)
    adresse = serializers.CharField(max_length=1000, allow_blank=True, required=False)
    telephone = serializers.RegexField(r'^\+?[0-9 ()-]{6,30}$', allow_blank=True, required=False)
    taux_usd_cdf = serializers.DecimalField(max_digits=12, decimal_places=4, min_value=Decimal('0.0001'), required=False)
    horaires = serializers.JSONField(required=False)

    def validate_horaires(self, value):
        if not isinstance(value, dict) or set(value) - {'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'}:
            raise serializers.ValidationError('Renseignez les horaires pour chaque jour de la semaine.')
        for hours in value.values():
            if not isinstance(hours, str) or len(hours) > 80:
                raise serializers.ValidationError('Chaque horaire doit être un texte de 80 caractères maximum.')
        return value


class GestionSalonView(APIView):
    permission_classes = [EstProprietaire]

    def get(self, request):
        return success(salon_data(owner_salon(request.user)))

    def patch(self, request):
        serializer = ParametresSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            for name, value in serializer.validated_data.items():
                if name == 'taux_usd_cdf' and value != salon.taux_usd_cdf:
                    salon.taux_modifie_le = timezone.now()
                setattr(salon, name, value)
            salon.save()
        return success(salon_data(salon), 'Paramètres enregistrés.')


class GestionLogoView(APIView):
    permission_classes = [EstProprietaire]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = LogoSalonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            salon.logo = serializer.validated_data['logo']
            salon.save(update_fields=['logo'])
        return success(salon_data(salon), 'Logo enregistré.')


def prestation_data(item):
    return {'id': item.pk, 'coiffure': CoiffureSerializer(item.coiffure).data,
            'prix': str(item.prix) if item.prix is not None else None,
            'devise_prix': item.devise_prix, 'actif': item.actif}


class TarifSerializer(serializers.Serializer):
    id = serializers.IntegerField(min_value=1)
    prix = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0'), allow_null=True)
    devise_prix = serializers.ChoiceField(choices=['CDF', 'USD', 'EUR'])


class TarifsSerializer(serializers.Serializer):
    prestations = TarifSerializer(many=True, allow_empty=False)

    def validate_prestations(self, value):
        if len(value) > 1000 or len({item['id'] for item in value}) != len(value):
            raise serializers.ValidationError('Chaque prestation doit apparaître une seule fois (1 000 maximum).')
        return value


class GestionCatalogueView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]

    def get(self, request):
        salon = owner_salon(request.user)
        rows = salon.prestations.filter(actif=True, coiffure__actif=True).select_related('coiffure')
        return success({'prestations': [prestation_data(row) for row in rows]})

    def patch(self, request):
        serializer = TarifsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            require_active_subscription(salon)
            values = serializer.validated_data['prestations']
            rows = {item.pk: item for item in salon.prestations.select_for_update().filter(
                pk__in=[item['id'] for item in values], actif=True, coiffure__actif=True)}
            if len(rows) != len(values):
                return failure('Une prestation ne fait pas partie de votre catalogue actif.', 400)
            for value in values:
                row = rows[value['id']]
                row.prix = value['prix']
                row.devise_prix = value['devise_prix']
                row.save(update_fields=['prix', 'devise_prix'])
        return self.get(request)


class RetirerMembreView(APIView):
    permission_classes = [EstProprietaire]

    def delete(self, request, membre_id):
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            member = get_object_or_404(MembreSalon.objects.select_for_update(), pk=membre_id, salon=salon)
            salon.commandes.filter(coiffeur_id=member.coiffeur_id, statut__in=['EN_ATTENTE', 'EN_COURS']).update(
                coiffeur=None, revision=F('revision') + 1, modifie_le=timezone.now())
            DemandeAdhesion.objects.filter(salon=salon, coiffeur=member.coiffeur).delete()
            member.delete()
        return success(message='Le coiffeur a été retiré du salon. Ses ventes enregistrées sont conservées.')
