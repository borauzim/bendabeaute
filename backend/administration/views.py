from collections import defaultdict
from decimal import Decimal

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import serializers
from rest_framework.views import APIView

from abonnements.logic import add_months, subscription_data
from abonnements.models import DemandePaiement
from config.api import success
from finances.models import MouvementFinancier
from salons.models import Salon
from utilisateurs.models import Utilisateur
from .models import ActionAdministrateur, DepensePlateforme
from .permissions import EstSuperAdministrateur


@ensure_csrf_cookie
def espace(request):
    if not request.user.is_authenticated:
        from django.shortcuts import redirect
        return redirect('/')
    if not (request.user.is_active and request.user.is_staff and request.user.is_superuser):
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden('Accès réservé à l’administrateur principal.')
    response = render(request, 'administration/index.html')
    response['Cache-Control'] = 'private, no-store'
    return response


class Periode(serializers.Serializer):
    debut = serializers.DateField(required=False)
    fin = serializers.DateField(required=False)

    def validate(self, attrs):
        today = timezone.localdate()
        attrs.setdefault('debut', today.replace(day=1))
        attrs.setdefault('fin', today)
        if attrs['debut'] > attrs['fin']:
            raise serializers.ValidationError('La date de début doit précéder la date de fin.')
        if (attrs['fin'] - attrs['debut']).days > 3660:
            raise serializers.ValidationError('La période ne peut pas dépasser dix ans.')
        return attrs


def payment_amount(payment):
    """Montants réellement reconnus; les anciens paiements confirmés utilisent le tarif confirmé."""
    if payment.devise == 'USD':
        amount = payment.montant_recu_usd
        if amount is None and payment.statut == 'CONFIRME':
            amount = Decimal(5 if payment.offre == 'MENSUEL' else 50)
        return ('USD', Decimal(amount or 0))
    amount = payment.montant_recu_cdf
    if amount is None and payment.statut == 'CONFIRME':
        amount = Decimal(payment.montant_cdf or 0)
    return ('CDF', Decimal(amount or 0))


def revenus_queryset(debut, fin, salon=None):
    rows = DemandePaiement.objects.filter(statut__in=['CONFIRME', 'A_COMPLETER'],
            date_creation__date__range=(debut, fin)).select_related('salon', 'salon__proprietaire')
    return rows.filter(salon=salon) if salon else rows


def sums_revenus(rows):
    sums = {'CDF': Decimal('0'), 'USD': Decimal('0')}
    for payment in rows:
        currency, amount = payment_amount(payment)
        sums[currency] += amount
    return {key: str(value.quantize(Decimal('.01'))) for key, value in sums.items()}


def salon_data(salon, debut, fin, revenue_rows=None, salon_income=None):
    subscription = subscription_data(salon)
    subscription_income = sums_revenus(revenue_rows if revenue_rows is not None else revenus_queryset(debut, fin, salon))
    if salon_income is None:
        totals = MouvementFinancier.objects.filter(salon=salon, type='RECETTE', annule=False,
            date__range=(debut, fin)).aggregate(cdf=Sum('montant_cdf'), usd=Sum('montant_usd'))
        salon_income = {'CDF': totals['cdf'], 'USD': totals['usd']}
    salon_income = {key: str((salon_income[key] or Decimal(0)).quantize(Decimal('.01'))) for key in ['CDF', 'USD']}
    team = salon.equipe.filter(actif=True, coiffeur__is_active=True).count()
    return {'id': str(salon.pk), 'nom': salon.nom, 'slug': salon.slug,
        'proprietaire': ' '.join(filter(None, [salon.proprietaire.prenom, salon.proprietaire.nom, salon.proprietaire.post_nom])) or salon.proprietaire.email,
        'email_proprietaire': salon.proprietaire.email, 'telephone': salon.telephone or salon.proprietaire.telephone,
        'adresse': salon.adresse, 'actif': salon.actif, 'date_creation': salon.date_creation,
        'coiffeurs': team, 'abonnement': subscription, 'abonnement_jusqua': salon.abonnement_jusqua,
        'revenus': salon_income, 'revenus_abonnement': subscription_income}


class TableauDeBordView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def get(self, request):
        period = Periode(data=request.query_params); period.is_valid(raise_exception=True)
        start, end = period.validated_data['debut'], period.validated_data['fin']
        salons = list(Salon.objects.select_related('proprietaire').annotate(
            nombre_coiffeurs=Count('equipe', filter=Q(equipe__actif=True, equipe__coiffeur__is_active=True), distinct=True)))
        today = timezone.now()
        active = trial = paid = expired = suspended = 0
        for salon in salons:
            status = subscription_data(salon, today)
            active += status['actif']
            trial += status['statut'] == 'ESSAI' and not status['suspendu_admin']
            paid += status['statut'] == 'ACTIF' and not status['suspendu_admin']
            expired += status['statut'] == 'EXPIRE' and not status['suspendu_admin']
            suspended += status['suspendu_admin']

        payment_rows = list(revenus_queryset(start, end))
        income = sums_revenus(payment_rows)
        salon_income_rows = MouvementFinancier.objects.filter(type='RECETTE', annule=False, date__range=(start, end))
        salon_income_totals = salon_income_rows.aggregate(cdf=Sum('montant_cdf'), usd=Sum('montant_usd'))
        salon_income = {key: str((salon_income_totals['cdf' if key == 'CDF' else 'usd'] or Decimal(0)).quantize(Decimal('.01'))) for key in ['CDF', 'USD']}
        expenses = list(DepensePlateforme.objects.filter(archivee=False, date__range=(start, end)))
        expense_sums = {'CDF': Decimal('0'), 'USD': Decimal('0')}
        by_category = defaultdict(lambda: {'CDF': Decimal('0'), 'USD': Decimal('0'), 'nombre': 0})
        for expense in expenses:
            expense_sums[expense.devise] += expense.montant
            by_category[expense.get_categorie_display()][expense.devise] += expense.montant
            by_category[expense.get_categorie_display()]['nombre'] += 1
        expense_result = {key: str(value.quantize(Decimal('.01'))) for key, value in expense_sums.items()}
        margin = {key: str((Decimal(income[key]) - expense_sums[key]).quantize(Decimal('.01'))) for key in ['CDF', 'USD']}

        month_rows = defaultdict(lambda: {'revenus': {'CDF': Decimal(0), 'USD': Decimal(0)}, 'depenses': {'CDF': Decimal(0), 'USD': Decimal(0)}})
        for payment in payment_rows:
            month_rows[payment.date_creation.strftime('%Y-%m')]['revenus'][payment_amount(payment)[0]] += payment_amount(payment)[1]
        for expense in expenses:
            month_rows[expense.date.strftime('%Y-%m')]['depenses'][expense.devise] += expense.montant
        chart = [{'mois': key, **{section: {currency: str(value.quantize(Decimal('.01'))) for currency, value in totals.items()} for section, totals in values.items()}}
                 for key, values in sorted(month_rows.items())]

        payment_counts = defaultdict(int)
        for payment in payment_rows:
            payment_counts[payment.statut] += 1
        active_users = Utilisateur.objects.filter(is_active=True)
        return success({'debut': start, 'fin': end,
            'salons': {'total': len(salons), 'actifs': sum(s.actif for s in salons), 'inactifs': sum(not s.actif for s in salons),
                       'nouveaux_periode': sum(start <= s.date_creation.date() <= end for s in salons)},
            'abonnements': {'actifs': active, 'essais': trial, 'payants': paid, 'expires': expired, 'suspendus': suspended,
                            'paiements_periode': dict(payment_counts)},
            'comptes': {'proprietaires': active_users.filter(role='PROPRIETAIRE').count(),
                        'coiffeurs': active_users.filter(role='COIFFEUR').count(), 'administrateurs': active_users.filter(is_superuser=True).count()},
            'finance': {'revenus': income, 'revenus_salons': salon_income, 'depenses': expense_result, 'net': margin,
                        'nombre_paiements': len(payment_rows), 'nombre_depenses': len(expenses),
                        'depenses_categories': [{'categorie': key, 'montants': {currency: str(value.quantize(Decimal('.01'))) if isinstance(value, Decimal) else value for currency, value in item.items() if currency in ['CDF', 'USD']}, 'nombre': item['nombre']} for key, item in sorted(by_category.items())]},
            'evolution': chart,
            'derniers_paiements': [{'id': str(row.pk), 'salon': row.salon.nom, 'proprietaire': row.salon.proprietaire.email,
                'montant': str(payment_amount(row)[1]), 'devise': payment_amount(row)[0], 'statut': row.statut,
                'offre': row.offre, 'date': row.date_creation} for row in sorted(payment_rows, key=lambda p: p.date_creation, reverse=True)[:8]],
            'dernières_depenses': [{'id': str(row.pk), 'libelle': row.libelle, 'categorie': row.get_categorie_display(),
            'montant': str(row.montant), 'devise': row.devise, 'date': row.date} for row in expenses[:8]]})


class ListeSalonsView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def get(self, request):
        period = Periode(data=request.query_params); period.is_valid(raise_exception=True)
        start, end = period.validated_data['debut'], period.validated_data['fin']
        rows = Salon.objects.select_related('proprietaire').annotate(
            nombre_coiffeurs=Count('equipe', filter=Q(equipe__actif=True, equipe__coiffeur__is_active=True), distinct=True))
        search = request.query_params.get('recherche', '').strip()[:120]
        if search:
            rows = rows.filter(Q(nom__icontains=search) | Q(slug__icontains=search) | Q(proprietaire__email__icontains=search) | Q(telephone__icontains=search))
        status = request.query_params.get('statut', '')
        if status == 'SUSPENDU': rows = rows.filter(abonnement_suspendu_admin=True)
        elif status == 'INACTIF': rows = rows.filter(actif=False)
        elif status == 'ACTIF': rows = rows.filter(actif=True)
        page = Paginator(rows.order_by('-date_creation'), 25).get_page(request.query_params.get('page', 1))
        income = defaultdict(list)
        for payment in revenus_queryset(start, end).filter(salon_id__in=[row.pk for row in page.object_list]):
            income[payment.salon_id].append(payment)
        salon_income = defaultdict(lambda: {'CDF': Decimal(0), 'USD': Decimal(0)})
        for movement in MouvementFinancier.objects.filter(salon_id__in=[row.pk for row in page.object_list],
                type='RECETTE', annule=False, date__range=(start, end)).values('salon_id').annotate(cdf=Sum('montant_cdf'), usd=Sum('montant_usd')):
            salon_income[movement['salon_id']] = {'CDF': movement['cdf'] or Decimal(0), 'USD': movement['usd'] or Decimal(0)}
        return success({'salons': [salon_data(row, start, end, income[row.pk], salon_income[row.pk]) for row in page],
                        'page': page.number, 'pages': page.paginator.num_pages, 'total': page.paginator.count})


class PaiementsAbonnementView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def get(self, request):
        period = Periode(data=request.query_params); period.is_valid(raise_exception=True)
        start, end = period.validated_data['debut'], period.validated_data['fin']
        rows = DemandePaiement.objects.filter(date_creation__date__range=(start, end)).select_related('salon', 'salon__proprietaire')
        status = request.query_params.get('statut', '')
        if status in {'EN_ATTENTE', 'A_COMPLETER', 'CONFIRME', 'REFUSE'}:
            rows = rows.filter(statut=status)
        search = request.query_params.get('recherche', '').strip()[:120]
        if search:
            rows = rows.filter(Q(salon__nom__icontains=search) | Q(salon__proprietaire__email__icontains=search) | Q(reference__icontains=search))
        page = Paginator(rows.order_by('-date_creation'), 30).get_page(request.query_params.get('page', 1))
        return success({'paiements': [{'id': str(row.pk), 'salon': row.salon.nom, 'salon_id': str(row.salon_id),
            'proprietaire': row.salon.proprietaire.email, 'telephone': row.salon.telephone or row.salon.proprietaire.telephone,
            'offre': row.offre, 'operateur': row.operateur, 'reference': row.reference,
            'statut': row.statut, 'analyse_statut': row.analyse_statut,
            'montant_recu': str(getattr(row, f'montant_recu_{row.devise.lower()}')) if getattr(row, f'montant_recu_{row.devise.lower()}') is not None else None,
            'montant_tarif_cdf': row.montant_cdf, 'devise': row.devise, 'date': row.date_creation,
            'traite_le': row.traite_le, 'preuve_url': f'/api/abonnements/{row.pk}/preuve/' if row.preuve else None}
            for row in page], 'page': page.number, 'pages': page.paginator.num_pages, 'total': page.paginator.count})


class ActionAbonnementSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['suspendre', 'retablir', 'accorder'])
    motif = serializers.CharField(min_length=5, max_length=500)
    mois = serializers.ChoiceField(choices=[1, 3, 6, 12], required=False)

    def validate(self, attrs):
        if attrs['action'] == 'accorder' and 'mois' not in attrs:
            raise serializers.ValidationError({'mois': 'Choisissez une durée pour l’accès accordé.'})
        return attrs


class AbonnementSalonView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def post(self, request, salon_id):
        data = ActionAbonnementSerializer(data=request.data); data.is_valid(raise_exception=True)
        values = data.validated_data
        with transaction.atomic():
            salon = get_object_or_404(Salon.objects.select_for_update(), pk=salon_id)
            before = salon.abonnement_jusqua
            now = timezone.now()
            if values['action'] == 'suspendre':
                salon.abonnement_suspendu_admin = True
                salon.abonnement_suspension_motif = values['motif']
                salon.abonnement_suspension_le = now
                salon.abonnement_suspension_par = request.user
                kind = ActionAdministrateur.Type.ABONNEMENT_SUSPENDU
            elif values['action'] == 'retablir':
                salon.abonnement_suspendu_admin = False
                salon.abonnement_suspension_motif = ''
                salon.abonnement_suspension_le = None
                salon.abonnement_suspension_par = None
                kind = ActionAdministrateur.Type.ABONNEMENT_RETABLI
            else:
                end = subscription_data(salon, now)['expire_le']
                salon.abonnement_jusqua = add_months(max(now, end), int(values['mois']))
                salon.abonnement_suspendu_admin = False
                salon.abonnement_suspension_motif = ''
                salon.abonnement_suspension_le = None
                salon.abonnement_suspension_par = None
                kind = ActionAdministrateur.Type.ACCES_ACCORDE
            salon.save(update_fields=['abonnement_jusqua', 'abonnement_suspendu_admin', 'abonnement_suspension_motif',
                'abonnement_suspension_le', 'abonnement_suspension_par'])
            ActionAdministrateur.objects.create(type_action=kind, salon=salon, administrateur=request.user,
                motif=values['motif'], echeance_avant=before, echeance_apres=salon.abonnement_jusqua)
        return success(salon_data(salon, timezone.localdate().replace(day=1), timezone.localdate()), 'Action enregistrée et journalisée.')


class ListeCoiffeursView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def get(self, request):
        rows = Utilisateur.objects.filter(role='COIFFEUR').select_related('appartenance_salon__salon', 'appartenance_salon__salon__proprietaire').order_by('nom', 'prenom', 'email')
        search = request.query_params.get('recherche', '').strip()[:120]
        if search:
            rows = rows.filter(Q(nom__icontains=search) | Q(post_nom__icontains=search) | Q(prenom__icontains=search) |
                Q(email__icontains=search) | Q(telephone__icontains=search) | Q(appartenance_salon__salon__nom__icontains=search))
        page = Paginator(rows, 40).get_page(request.query_params.get('page', 1))
        return success({'coiffeurs': [{'id': str(user.pk), 'nom': ' '.join(filter(None, [user.prenom, user.nom, user.post_nom])) or user.email,
            'email': user.email, 'telephone': user.telephone, 'telephones': user.telephones,
            'date_naissance': user.date_naissance, 'inscrit_le': user.date_creation, 'actif': user.is_active,
            'profil_complet': user.profil_complet,
            'salon': user.appartenance_salon.salon.nom if hasattr(user, 'appartenance_salon') and user.appartenance_salon.actif else None,
            'membre_actif': bool(hasattr(user, 'appartenance_salon') and user.appartenance_salon.actif)} for user in page],
            'page': page.number, 'pages': page.paginator.num_pages, 'total': page.paginator.count})


class DepenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepensePlateforme
        fields = ['id', 'date', 'categorie', 'libelle', 'fournisseur', 'montant', 'devise', 'recurrente', 'note', 'archivee', 'cree_le', 'modifie_le']
        read_only_fields = ['id', 'archivee', 'cree_le', 'modifie_le']

    def validate_montant(self, value):
        if value <= 0:
            raise serializers.ValidationError('Le montant doit être supérieur à zéro.')
        return value


class DepensesView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def get(self, request):
        period = Periode(data=request.query_params); period.is_valid(raise_exception=True)
        rows = DepensePlateforme.objects.filter(date__range=(period.validated_data['debut'], period.validated_data['fin']))
        if request.query_params.get('archivees') != 'true': rows = rows.filter(archivee=False)
        page = Paginator(rows, 30).get_page(request.query_params.get('page', 1))
        return success({'depenses': DepenseSerializer(page, many=True).data, 'page': page.number,
                        'pages': page.paginator.num_pages, 'total': page.paginator.count})

    def post(self, request):
        serializer = DepenseSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        row = serializer.save(cree_par=request.user)
        return success(DepenseSerializer(row).data, 'Dépense de la plateforme enregistrée.', 201)


class DepenseDetailView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def patch(self, request, depense_id):
        row = get_object_or_404(DepensePlateforme, pk=depense_id)
        serializer = DepenseSerializer(row, data=request.data, partial=True); serializer.is_valid(raise_exception=True)
        return success(DepenseSerializer(serializer.save()).data, 'Dépense mise à jour.')

    def delete(self, request, depense_id):
        row = get_object_or_404(DepensePlateforme, pk=depense_id)
        row.archivee = True; row.save(update_fields=['archivee', 'modifie_le'])
        return success(message='Dépense archivée et retirée des totaux courants.')


class JournalActionsView(APIView):
    permission_classes = [EstSuperAdministrateur]

    def get(self, request):
        rows = ActionAdministrateur.objects.select_related('salon', 'administrateur')[:50]
        return success([{'id': str(row.pk), 'action': row.get_type_action_display(), 'salon': row.salon.nom,
            'administrateur': row.administrateur.email, 'motif': row.motif, 'date': row.date_creation,
            'echeance_avant': row.echeance_avant, 'echeance_apres': row.echeance_apres} for row in rows])
