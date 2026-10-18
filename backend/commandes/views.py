from decimal import Decimal, ROUND_HALF_UP
import re
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.http import Http404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView
from config.api import success, failure
from salons.models import Salon
from salons.gestion import owner_salon, member_name
from services.models import PrestationSalon
from utilisateurs.permissions import EstProprietaire
from utilisateurs.security import consume_quota, ip_address
from abonnements.logic import subscription_data, AbonnementActif
from .models import Commande


class OrderThrottle(BaseThrottle):
    def allow_request(self, request, view):
        return consume_quota([(f'commande-client:{ip_address(request)}', 30, 0)])

    def wait(self):
        return 3600


class LigneSerializer(serializers.Serializer):
    prestation = serializers.IntegerField(min_value=1)
    quantite = serializers.IntegerField(min_value=1, max_value=10)
    beneficiaires = serializers.ListField(child=serializers.CharField(min_length=1, max_length=60), max_length=10, required=False, default=list)

    def validate(self, attrs):
        if attrs['beneficiaires'] and len(attrs['beneficiaires']) != attrs['quantite']:
            raise serializers.ValidationError('Indiquez une personne pour chaque prestation demandée.')
        return attrs


class CommandeInput(serializers.Serializer):
    cle_operation = serializers.UUIDField()
    client_nom = serializers.CharField(min_length=2, max_length=120)
    client_telephone = serializers.RegexField(r'^\+?[0-9 ()-]{6,30}$')
    note = serializers.CharField(max_length=500, allow_blank=True, default='')
    lignes = LigneSerializer(many=True, min_length=1, max_length=10)

    def validate_client_telephone(self, value):
        compact = re.sub(r'[\s()-]', '', value)
        if not re.fullmatch(r'\+?[0-9]{7,15}', compact) or not any(char in '123456789' for char in compact):
            raise serializers.ValidationError('Indiquez un téléphone de contact contenant de 7 à 15 chiffres, avec son indicatif si nécessaire.')
        return value

    def validate_lignes(self, value):
        ids = [line['prestation'] for line in value]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError('Chaque prestation doit apparaître une seule fois.')
        return value


def order_data(order):
    return {'id': str(order.pk), 'client_nom': order.client_nom, 'client_telephone': order.client_telephone,
            'coiffeur': str(order.coiffeur_id) if order.coiffeur_id else None,
            'coiffeur_nom': member_name(order.coiffeur) if order.coiffeur_id else None,
            'note': order.note, 'lignes': order.lignes, 'total_cdf': str(order.total_cdf),
            'total_usd': str(order.total_usd), 'statut': order.statut, 'revision': order.revision,
            'date_creation': order.date_creation}


def remember_client_order(request, order):
    ids = request.session.get('commandes_clients', [])
    identifier = str(order.pk)
    request.session['commandes_clients'] = [value for value in ids if value != identifier][-19:] + [identifier]


class SuiviCommandeClientView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        if str(pk) not in request.session.get('commandes_clients', []):
            raise Http404
        order = get_object_or_404(Commande, pk=pk, salon__actif=True, salon__configuration_terminee=True, salon__proprietaire__is_active=True)
        return success({'id': str(order.pk), 'salon': order.salon.nom, 'slug': order.salon.slug,
            'statut': order.statut, 'lignes': order.lignes, 'total_cdf': str(order.total_cdf),
            'total_usd': str(order.total_usd), 'date_creation': order.date_creation, 'modifie_le': order.modifie_le})


@method_decorator(csrf_protect, name='dispatch')
class CommandeClientView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [OrderThrottle]

    def post(self, request, slug):
        serializer = CommandeInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            salon = get_object_or_404(Salon.objects.select_for_update(), slug=slug, actif=True,
                                      configuration_terminee=True, proprietaire__is_active=True)
            prior = salon.commandes.filter(cle_operation=data['cle_operation']).first()
            if prior:
                prior_lines = [{'prestation': line['prestation'], 'quantite': line['quantite'], 'beneficiaires': line.get('beneficiaires', [])} for line in prior.lignes]
                if prior.client_nom != data['client_nom'] or prior.client_telephone != data['client_telephone'] or prior.note != data['note'] or prior_lines != data['lignes']:
                    return failure('Cette tentative correspond à une autre commande.', 409)
                remember_client_order(request, prior)
                return success({'id': str(prior.pk), 'statut': prior.statut}, 'Commande déjà reçue.')
            if not salon.commandes_activees or not subscription_data(salon)['actif']:
                return failure('Ce salon ne reçoit pas de commandes en ligne actuellement.', 409)
            if not salon.taux_usd_cdf:
                return failure('Le salon doit configurer son taux de change avant de recevoir des commandes.', 409)
            ids = [line['prestation'] for line in data['lignes']]
            services = {row.pk: row for row in PrestationSalon.objects.select_for_update().filter(
                salon=salon, pk__in=ids, actif=True, coiffure__actif=True).select_related('coiffure')}
            if len(services) != len(ids):
                return failure('Une prestation n’est plus disponible. Actualisez le catalogue.', 409)
            lines = []
            total_cdf = Decimal('0'); total_usd = Decimal('0')
            for line in data['lignes']:
                service = services[line['prestation']]
                if service.prix is None or service.devise_prix not in ['CDF', 'USD']:
                    return failure('Le tarif de cette prestation doit être configuré par le salon.', 409)
                amount = service.prix * line['quantite']
                cdf = amount if service.devise_prix == 'CDF' else amount * salon.taux_usd_cdf
                usd = amount if service.devise_prix == 'USD' else amount / salon.taux_usd_cdf
                cdf = cdf.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
                usd = usd.quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
                total_cdf += cdf; total_usd += usd
                lines.append({**line, 'nom': service.coiffure.nom, 'prix': str(service.prix),
                              'devise': service.devise_prix, 'montant_cdf': str(cdf), 'montant_usd': str(usd)})
            order = Commande.objects.create(salon=salon, cle_operation=data['cle_operation'],
                client_nom=data['client_nom'], client_telephone=data['client_telephone'], note=data['note'],
                lignes=lines, total_cdf=total_cdf, total_usd=total_usd, taux_change=salon.taux_usd_cdf)
        remember_client_order(request, order)
        return success({'id': str(order.pk), 'statut': order.statut}, 'Votre commande a été transmise au salon.', 201)


class ReglagesSerializer(serializers.Serializer):
    active = serializers.BooleanField()


class CommandesOwnerView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]

    def get(self, request):
        salon = owner_salon(request)
        rows = salon.commandes.select_related('coiffeur')
        status = request.query_params.get('statut', '')
        if status:
            if status not in dict(Commande._meta.get_field('statut').choices):
                return failure('Statut invalide.')
            rows = rows.filter(statut=status)
        page = Paginator(rows, 30).get_page(request.query_params.get('page', 1))
        return success({'commandes_activees': salon.commandes_activees,
                        'reception_disponible': subscription_data(salon)['actif'],
                        'equipe': [{'id': str(row.coiffeur_id), 'nom': member_name(row.coiffeur)} for row in salon.equipe.filter(actif=True, coiffeur__is_active=True).select_related('coiffeur')],
                        'en_attente': salon.commandes.filter(statut='EN_ATTENTE').count(),
                        'commandes': [order_data(row) for row in page], 'page': page.number,
                        'pages': page.paginator.num_pages, 'total': page.paginator.count})

    def patch(self, request):
        serializer = ReglagesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request, lock=True)
            active = serializer.validated_data['active']
            if active and not subscription_data(salon)['actif']:
                return failure('Renouvelez votre abonnement à 10 000 FC/mois pour recevoir les commandes.', 403)
            if active and not salon.taux_usd_cdf:
                return failure('Configurez votre taux de change dans Paramètres avant l’activation.')
            salon.commandes_activees = active
            salon.save(update_fields=['commandes_activees'])
        return success({'commandes_activees': active}, 'Réception activée.' if active else 'Réception suspendue.')


class StatutSerializer(serializers.Serializer):
    statut = serializers.ChoiceField(choices=['EN_COURS', 'TERMINEE', 'REFUSEE', 'ANNULEE'])
    revision = serializers.IntegerField(min_value=1)


class CommandeDetailView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]

    def patch(self, request, pk):
        serializer = StatutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request, lock=True)
            if not subscription_data(salon)['actif']:
                return failure('Votre essai ou abonnement est terminé. Renouvelez pour traiter les commandes.', 403)
            order = get_object_or_404(Commande.objects.select_for_update(), pk=pk, salon=salon)
            data = serializer.validated_data
            if order.revision != data['revision']:
                return failure('La commande a changé. Actualisez la liste.', 409)
            transitions = {'EN_ATTENTE': ['EN_COURS', 'REFUSEE', 'ANNULEE'], 'EN_COURS': ['TERMINEE', 'ANNULEE']}
            if data['statut'] not in transitions.get(order.statut, []):
                return failure('Ce changement de statut n’est pas autorisé.', 409)
            order.statut = data['statut']; order.revision += 1
            order.save(update_fields=['statut', 'revision', 'modifie_le'])
        return success(order_data(order), 'Commande mise à jour.')
