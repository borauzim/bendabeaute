"""Gestion du salon : toutes les ressources sont filtrées par propriétaire."""
import uuid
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
    request = user if hasattr(user, 'session') and hasattr(user, 'user') else None
    if request:
        user = request.user
    rows = Salon.objects.select_for_update() if lock else Salon.objects
    rows = rows.filter(proprietaire=user, actif=True, configuration_terminee=True)
    selected_id = request.session.get('salon_actif_id') if request else None
    salon = rows.filter(pk=selected_id).first() if selected_id else None
    return salon or get_object_or_404(rows.order_by('date_creation', 'pk'))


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
    permission_classes = [EstProprietaire, AbonnementActif]

    def get(self, request):
        return success(salon_data(owner_salon(request)))

    def patch(self, request):
        serializer = ParametresSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request, lock=True)
            require_active_subscription(salon)
            for name, value in serializer.validated_data.items():
                if name == 'taux_usd_cdf' and value != salon.taux_usd_cdf:
                    salon.taux_modifie_le = timezone.now()
                setattr(salon, name, value)
            salon.save()
        return success(salon_data(salon), 'Paramètres enregistrés.')


class SalonsProprietaireView(APIView):
    permission_classes = [EstProprietaire]

    def get(self, request):
        salons = list(Salon.objects.filter(proprietaire=request.user, actif=True,
                                           configuration_terminee=True).order_by('date_creation', 'pk'))
        selected = owner_salon(request)
        return success({'salons': [{'id': str(salon.pk), 'nom': salon.nom,
                                   'abonnement_actif': subscription_data(salon)['actif']}
                                  for salon in salons],
                        'salon_actif': str(selected.pk)})


class SelectionSalonSerializer(serializers.Serializer):
    salon_id = serializers.UUIDField()


class SelectionSalonView(APIView):
    permission_classes = [EstProprietaire]

    def post(self, request):
        serializer = SelectionSalonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        salon = get_object_or_404(Salon, pk=serializer.validated_data['salon_id'],
                                  proprietaire=request.user, actif=True, configuration_terminee=True)
        request.session['salon_actif_id'] = str(salon.pk)
        return success({'id': str(salon.pk), 'nom': salon.nom})


class CreerSalonView(APIView):
    permission_classes = [EstProprietaire]

    def post(self, request):
        with transaction.atomic():
            user = type(request.user).objects.select_for_update().get(pk=request.user.pk)
            draft = Salon.objects.select_for_update().filter(
                proprietaire=user, configuration_terminee=False,
            ).order_by('-date_creation', '-pk').first()
            if not draft:
                first_salon = not Salon.objects.filter(proprietaire=user).exists()
                draft = Salon.objects.create(
                    proprietaire=user, nom='Mon salon', slug='s-' + uuid.uuid4().hex[:20],
                    actif=False, configuration_terminee=False, telephone=user.telephone,
                    essai_eligible=first_salon,
                )
            request.session['salon_actif_id'] = str(draft.pk)
        return success({'salon_id': str(draft.pk), 'configuration_url': '/proprietaire/configuration/'},
                       'Votre nouveau salon est prêt à être configuré.')


class GestionLogoView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = LogoSalonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request, lock=True)
            require_active_subscription(salon)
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
        salon = owner_salon(request)
        rows = salon.prestations.filter(actif=True, coiffure__actif=True).select_related('coiffure')
        return success({'prestations': [prestation_data(row) for row in rows]})

    def patch(self, request):
        serializer = TarifsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request, lock=True)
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
    permission_classes = [EstProprietaire, AbonnementActif]

    def delete(self, request, membre_id):
        with transaction.atomic():
            salon = owner_salon(request, lock=True)
            require_active_subscription(salon)
            member = get_object_or_404(MembreSalon.objects.select_for_update(), pk=membre_id, salon=salon)
            salon.commandes.filter(coiffeur_id=member.coiffeur_id, statut__in=['EN_ATTENTE', 'EN_COURS']).update(
                coiffeur=None, revision=F('revision') + 1, modifie_le=timezone.now())
            DemandeAdhesion.objects.filter(salon=salon, coiffeur=member.coiffeur).delete()
            member.delete()
        return success(message='Le coiffeur a été retiré du salon. Ses ventes enregistrées sont conservées.')
