import csv
import io
import uuid
import json
from django.core.serializers.json import DjangoJSONEncoder
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum, Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.views import APIView
from config.api import success, failure
from utilisateurs.permissions import EstProprietaire
from salons.gestion import owner_salon
from abonnements.logic import AbonnementActif, require_active_subscription
from .models import CategorieDepense, MouvementFinancier
from .serializers import CategorieSerializer, MouvementSerializer, MouvementInputSerializer, PeriodeSerializer, valuations


class OwnerView(APIView):
    permission_classes = [EstProprietaire, AbonnementActif]


def scoped_categories(salon):
    return CategorieDepense.objects.filter(Q(salon=None) | Q(salon=salon))


class CategoriesView(OwnerView):
    def get(self, request):
        salon = owner_salon(request.user)
        return success(CategorieSerializer(scoped_categories(salon), many=True).data)

    def post(self, request):
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            require_active_subscription(salon)
            serializer = CategorieSerializer(data=request.data, context={'salon': salon})
            serializer.is_valid(raise_exception=True)
            category = serializer.save(salon=salon)
        return success(CategorieSerializer(category).data, 'Catégorie créée.', 201)


class CategorieDetailView(OwnerView):
    def patch(self, request, pk):
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            require_active_subscription(salon)
            category = get_object_or_404(CategorieDepense.objects.select_for_update(), pk=pk, salon=salon)
            serializer = CategorieSerializer(category, data=request.data, partial=True, context={'salon': salon})
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return success(serializer.data, 'Catégorie mise à jour.')


def period_values(request, default_month=False):
    serializer = PeriodeSerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    values = serializer.validated_data
    if default_month:
        today = timezone.localdate()
        values.setdefault('debut', today.replace(day=1))
        values.setdefault('fin', today)
        if values['debut'] > values['fin']:
            raise serializers.ValidationError('La date de début doit précéder la date de fin.')
    return values


def filtered_rows(salon, values):
    rows = salon.mouvements.select_related('categorie', 'coiffeur', 'prestation__coiffure')
    if not values.get('annules'):
        rows = rows.filter(annule=False)
    if values.get('debut'):
        rows = rows.filter(date__gte=values['debut'])
    if values.get('fin'):
        rows = rows.filter(date__lte=values['fin'])
    if values.get('type'):
        rows = rows.filter(type=values['type'])
    if values.get('categorie'):
        rows = rows.filter(categorie_id=values['categorie'])
    if values.get('recherche'):
        rows = rows.filter(Q(libelle__icontains=values['recherche']) | Q(note__icontains=values['recherche']))
    return rows


def amounts(rows):
    result = rows.aggregate(cdf=Sum('montant_cdf'), usd=Sum('montant_usd'))
    return {'CDF': str(result['cdf'] or Decimal('0.00')), 'USD': str(result['usd'] or Decimal('0.00'))}


def set_amounts(row, rate):
    cdf, usd = valuations(row.montant, row.devise, rate)
    if max(cdf, usd) >= Decimal('1000000000000000000'):
        raise serializers.ValidationError('Le montant converti est trop élevé.')
    row.taux_change = rate
    row.montant_cdf, row.montant_usd = cdf, usd


class MouvementsView(OwnerView):
    def get(self, request):
        salon = owner_salon(request.user)
        values = period_values(request)
        rows = filtered_rows(salon, values)
        paginator = Paginator(rows, 50)
        page = paginator.get_page(values.get('page', 1))
        return success({'resultats': MouvementSerializer(page.object_list, many=True).data,
                        'total': paginator.count, 'page': page.number, 'pages': paginator.num_pages})

    def post(self, request):
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            require_active_subscription(salon)
            operation = serializers.UUIDField().run_validation(request.data['cle_operation']) if 'cle_operation' in request.data else uuid.uuid4()
            previous = salon.mouvements.filter(cle_operation=operation).first()
            serializer = MouvementInputSerializer(data=request.data, context={'salon': salon, 'instance': previous})
            serializer.is_valid(raise_exception=True)
            values = dict(serializer.validated_data)
            values.pop('revision', None)
            values.pop('cle_operation', None)
            if previous:
                # Une retransmission du même clic ne crée pas une deuxième dépense.
                comparable = ['type', 'libelle', 'montant', 'devise', 'date', 'quantite', 'mode_paiement', 'note']
                if any(getattr(previous, name) != values[name] for name in comparable):
                    return failure('Cette opération a déjà été utilisée pour une autre écriture.', 409)
                for name in ['categorie', 'prestation', 'coiffeur']:
                    value = values.get(name)
                    if getattr(previous, name + '_id') != (value.pk if value else None):
                        return failure('Cette opération a déjà été utilisée pour une autre écriture.', 409)
                return success(MouvementSerializer(previous).data, 'Écriture déjà enregistrée.')
            if salon.taux_usd_cdf is None:
                return failure('Configurez d’abord le taux USD/CDF dans les paramètres du salon.', 400, 'taux_requis')
            row = MouvementFinancier(salon=salon, cle_operation=operation, **values)
            set_amounts(row, salon.taux_usd_cdf)
            row.save()
        return success(MouvementSerializer(row).data, 'Écriture enregistrée.', 201)


class MouvementDetailView(OwnerView):
    def patch(self, request, pk):
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            require_active_subscription(salon)
            row = get_object_or_404(MouvementFinancier.objects.select_for_update(), salon=salon, pk=pk)
            if row.annule:
                return failure('Une écriture annulée ne peut plus être modifiée.', 409)
            serializer = MouvementInputSerializer(data=request.data, context={'salon': salon, 'instance': row})
            serializer.is_valid(raise_exception=True)
            values = dict(serializer.validated_data)
            revision = values.pop('revision', None)
            if revision != row.revision:
                return failure('Cette écriture a changé. Actualisez le journal avant de la modifier.', 409, 'revision')
            values.pop('cle_operation', None)
            if values['type'] != row.type:
                return failure('Le type d’une écriture existante ne peut pas être changé.', 400)
            history = MouvementSerializer(row).data
            history['corrige_le'] = timezone.now().isoformat()
            # Une correction garde le taux historique et ne modifie jamais les autres écritures.
            rate = row.taux_change
            for name, value in values.items():
                setattr(row, name, value)
            set_amounts(row, rate)
            row.historique = row.historique + [json.loads(json.dumps(history, cls=DjangoJSONEncoder))]
            row.revision += 1
            row.save()
        return success(MouvementSerializer(row).data, 'Écriture corrigée.')

    def delete(self, request, pk):
        class CancelSerializer(serializers.Serializer):
            motif = serializers.CharField(max_length=300)
            revision = serializers.IntegerField(min_value=1)
        serializer = CancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            salon = owner_salon(request.user, lock=True)
            require_active_subscription(salon)
            row = get_object_or_404(MouvementFinancier.objects.select_for_update(), salon=salon, pk=pk)
            if serializer.validated_data['revision'] != row.revision:
                return failure('Cette écriture a changé. Actualisez le journal.', 409, 'revision')
            if not row.annule:
                row.annule, row.annule_le = True, timezone.now()
                row.motif_annulation = serializer.validated_data['motif']
                row.revision += 1
                row.save()
        return success(message='Écriture annulée et retirée des totaux. Son historique est conservé.')


class RapportView(OwnerView):
    def get(self, request):
        salon = owner_salon(request.user)
        values = period_values(request, default_month=True)
        # Les filtres du journal ne changent pas les chiffres globaux de la période.
        rows = salon.mouvements.filter(annule=False, date__range=(values['debut'], values['fin']))
        revenues, expenses = rows.filter(type='RECETTE'), rows.filter(type='DEPENSE')
        revenue_amounts, expense_amounts = amounts(revenues), amounts(expenses)
        net = {key: str(Decimal(revenue_amounts[key]) - Decimal(expense_amounts[key])) for key in ['CDF', 'USD']}
        categories = expenses.values('categorie__nom').annotate(cdf=Sum('montant_cdf'), usd=Sum('montant_usd'), nombre=Count('id')).order_by('-cdf')
        team = revenues.values('coiffeur__prenom', 'coiffeur__nom', 'coiffeur__post_nom', 'coiffeur__email').annotate(
            cdf=Sum('montant_cdf'), usd=Sum('montant_usd'), nombre=Sum('quantite')).order_by('-cdf')
        daily = rows.values('date', 'type').annotate(cdf=Sum('montant_cdf'), usd=Sum('montant_usd')).order_by('date')
        by_day = {}
        for item in daily:
            key = item['date'].isoformat()
            day = by_day.setdefault(key, {'date': key, 'recettes': {'CDF': '0', 'USD': '0'}, 'depenses': {'CDF': '0', 'USD': '0'}})
            day['recettes' if item['type'] == 'RECETTE' else 'depenses'] = {'CDF': str(item['cdf']), 'USD': str(item['usd'])}
        today_rows = salon.mouvements.filter(annule=False, date=timezone.localdate())
        catalogue = salon.prestations.filter(actif=True, coiffure__actif=True)
        return success({'debut': values['debut'], 'fin': values['fin'], 'recettes': revenue_amounts, 'depenses': expense_amounts,
                        'solde': net, 'nombre_ventes': revenues.aggregate(total=Sum('quantite'))['total'] or 0,
                        'nombre_depenses': expenses.count(), 'nombre_coiffures': catalogue.count(),
                        'tarifs_manquants': catalogue.filter(prix=None).count(), 'membres': salon.equipe.filter(actif=True).count(),
                        'aujourdhui': {'recettes': amounts(today_rows.filter(type='RECETTE')), 'depenses': amounts(today_rows.filter(type='DEPENSE'))},
                        'categories': [{'nom': item['categorie__nom'] or 'Sans catégorie', 'nombre': item['nombre'],
                                        'montants': {'CDF': str(item['cdf']), 'USD': str(item['usd'])}} for item in categories],
                        'equipe': [{'nom': ' '.join(filter(None, [item['coiffeur__prenom'], item['coiffeur__nom'], item['coiffeur__post_nom']])) or item['coiffeur__email'] or 'Propriétaire / non attribué',
                                    'nombre': item['nombre'], 'montants': {'CDF': str(item['cdf']), 'USD': str(item['usd'])}} for item in team],
                        'jours': list(by_day.values()),
                        'recents': MouvementSerializer(rows.select_related('categorie', 'coiffeur').order_by('-cree_le')[:6], many=True).data})


def safe_csv(value):
    text = str(value or '')
    return "'" + text if text.lstrip().startswith(('=', '+', '-', '@')) else text


class ExportView(OwnerView):
    def get(self, request):
        salon = owner_salon(request.user)
        values = period_values(request)
        rows = filtered_rows(salon, values)
        if rows.count() > 50000:
            return failure('Choisissez une période plus courte (50 000 écritures maximum).', 400)
        stream = io.StringIO()
        writer = csv.writer(stream, delimiter=';')
        writer.writerow(['Date', 'Type', 'Libellé', 'Catégorie', 'Montant original', 'Devise', 'Taux USD/CDF', 'Montant CDF',
                         'Montant USD', 'Quantité', 'Coiffeur', 'Paiement', 'Annulée', 'Motif', 'Note'])
        for row in rows.iterator():
            data = MouvementSerializer(row).data
            writer.writerow([row.date, row.type, safe_csv(row.libelle), safe_csv(data['categorie_nom']), row.montant,
                             row.devise, row.taux_change, row.montant_cdf, row.montant_usd, row.quantite,
                             safe_csv(data['coiffeur_nom']), row.mode_paiement, 'Oui' if row.annule else 'Non',
                             safe_csv(row.motif_annulation), safe_csv(row.note)])
        response = HttpResponse(stream.getvalue().encode('utf-8-sig'), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="journal-salon-{values.get("debut", "toutes")}-{values.get("fin", "dates")}.csv"'
        response['Cache-Control'] = 'private, no-store'
        return response
