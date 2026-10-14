import uuid
from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from utilisateurs.models import Utilisateur
from salons.models import Salon, MembreSalon
from services.models import Coiffure, PrestationSalon
from .models import CategorieDepense, MouvementFinancier


class FinanceTests(TestCase):
    def setUp(self):
        self.owner = Utilisateur.objects.create_user('finance@example.fr', role='PROPRIETAIRE')
        self.other = Utilisateur.objects.create_user('other@example.fr', role='PROPRIETAIRE')
        self.hair = Utilisateur.objects.create_user('hair@example.fr', role='COIFFEUR')
        self.salon = Salon.objects.create(proprietaire=self.owner, nom='Prestige', slug='prestige', taux_usd_cdf='2500')
        self.other_salon = Salon.objects.create(proprietaire=self.other, nom='Autre', slug='autre', taux_usd_cdf='2600')
        self.member = MembreSalon.objects.create(salon=self.salon, coiffeur=self.hair)
        self.category = CategorieDepense.objects.get(nom='Coton', salon=None)
        self.service = PrestationSalon.objects.create(salon=self.salon, coiffure=Coiffure.objects.first(), prix='10', devise_prix='USD')
        self.client = self.login(self.owner)

    def login(self, user, csrf=True):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(user, backend='utilisateurs.authentication.PasswordlessBackend')
        if csrf:
            token = client.get('/api/auth/configuration/').json()['donnees']['csrf_token']
            client.credentials(HTTP_X_CSRFTOKEN=token)
        return client

    def expense(self, **extra):
        return {'type': 'DEPENSE', 'libelle': 'Achat de coton', 'montant': '5.00', 'devise': 'USD',
                'date': timezone.localdate().isoformat(), 'categorie': self.category.pk, **extra}

    def sale(self, **extra):
        return {'type': 'RECETTE', 'libelle': 'Coupe', 'montant': '25000.00', 'devise': 'CDF',
                'date': timezone.localdate().isoformat(), 'prestation': self.service.pk,
                'coiffeur': str(self.hair.pk), 'quantite': 2, **extra}

    def create(self, data):
        return self.client.post('/api/finances/mouvements/', data, format='json')

    def test_expense_stores_both_amounts_without_floating_point(self):
        response = self.create(self.expense())
        self.assertEqual(response.status_code, 201, response.data)
        row = MouvementFinancier.objects.get()
        self.assertEqual(row.montant_cdf, Decimal('12500.00'))
        self.assertEqual(row.montant_usd, Decimal('5.00'))
        self.assertEqual(row.taux_change, Decimal('2500'))

    def test_fractional_rate_uses_round_half_up(self):
        self.salon.taux_usd_cdf = Decimal('3')
        self.salon.save()
        self.assertEqual(self.create(self.expense(montant='1', devise='CDF')).status_code, 201)
        self.assertEqual(MouvementFinancier.objects.get().montant_usd, Decimal('0.33'))

    def test_rate_required_before_first_financial_entry(self):
        self.salon.taux_usd_cdf = None
        self.salon.save()
        self.assertEqual(self.create(self.expense()).status_code, 400)
        self.assertFalse(MouvementFinancier.objects.exists())

    def test_new_rate_does_not_revalue_old_entries(self):
        self.create(self.expense())
        self.client.patch('/api/salons/proprietaire/', {'taux_usd_cdf': '3000'}, format='json')
        self.create(self.expense(libelle='Deuxième achat'))
        rows = list(MouvementFinancier.objects.order_by('cree_le'))
        self.assertEqual([row.montant_cdf for row in rows], [Decimal('12500'), Decimal('15000')])

    def test_negative_zero_excess_precision_future_dates_are_rejected(self):
        for values in [{'montant': '-1'}, {'montant': '0'}, {'montant': '1.001'}, {'devise': 'EUR'},
                       {'quantite': 0}, {'quantite': 1001}, {'date': (timezone.localdate() + timedelta(days=1)).isoformat()}]:
            with self.subTest(values=values):
                self.assertEqual(self.create(self.expense(**values)).status_code, 400)
        self.assertFalse(MouvementFinancier.objects.exists())

    def test_overflow_is_rejected_before_sql_write(self):
        self.salon.taux_usd_cdf = Decimal('99999999')
        self.salon.save()
        self.assertEqual(self.create(self.expense(montant='999999999999.99')).status_code, 400)
        self.assertFalse(MouvementFinancier.objects.exists())

    def test_foreign_category_prestation_and_coiffeur_are_rejected(self):
        foreign_category = CategorieDepense.objects.create(salon=self.other_salon, nom='Privée')
        foreign_service = PrestationSalon.objects.create(salon=self.other_salon, coiffure=Coiffure.objects.last(), prix='15')
        stranger = Utilisateur.objects.create_user('stranger@example.fr', role='COIFFEUR')
        self.assertEqual(self.create(self.expense(categorie=foreign_category.pk)).status_code, 400)
        self.assertEqual(self.create(self.sale(prestation=foreign_service.pk)).status_code, 400)
        self.assertEqual(self.create(self.sale(coiffeur=str(stranger.pk))).status_code, 400)

    def test_cross_type_relations_are_rejected(self):
        self.assertEqual(self.create(self.expense(prestation=self.service.pk)).status_code, 400)
        self.assertEqual(self.create(self.sale(categorie=self.category.pk)).status_code, 400)

    def test_same_operation_is_idempotent_and_conflicting_reuse_is_rejected(self):
        key = str(uuid.uuid4())
        self.assertEqual(self.create(self.expense(cle_operation=key)).status_code, 201)
        self.assertEqual(self.create(self.expense(cle_operation=key)).status_code, 200)
        self.assertEqual(self.create(self.expense(cle_operation=key, montant='6')).status_code, 409)
        self.assertEqual(MouvementFinancier.objects.count(), 1)

    def test_ledger_and_report_never_expose_other_salons(self):
        self.create(self.expense())
        other_client = self.login(self.other)
        other_client.post('/api/finances/mouvements/', self.expense(montant='100'), format='json')
        data = self.client.get('/api/finances/mouvements/').json()['donnees']
        self.assertEqual(data['total'], 1)
        report = self.client.get('/api/finances/rapport/').json()['donnees']
        self.assertEqual(Decimal(report['depenses']['USD']), Decimal('5'))
        other_row = MouvementFinancier.objects.get(salon=self.other_salon)
        self.assertEqual(self.client.delete(f'/api/finances/mouvements/{other_row.pk}/', {'revision': 1, 'motif': 'Test'}, format='json').status_code, 404)

    def test_report_revenue_expenses_net_categories_and_team(self):
        self.create(self.expense())
        self.create(self.sale())
        data = self.client.get('/api/finances/rapport/').json()['donnees']
        self.assertEqual(Decimal(data['recettes']['USD']), Decimal('10'))
        self.assertEqual(Decimal(data['depenses']['USD']), Decimal('5'))
        self.assertEqual(Decimal(data['solde']['CDF']), Decimal('12500'))
        self.assertEqual(data['nombre_ventes'], 2)
        self.assertEqual(data['categories'][0]['nom'], 'Coton')
        self.assertEqual(data['equipe'][0]['nombre'], 2)

    def test_cancel_removes_from_totals_and_keeps_trace(self):
        row_id = self.create(self.expense()).json()['donnees']['id']
        response = self.client.delete(f'/api/finances/mouvements/{row_id}/', {'revision': 1, 'motif': 'Saisie en double'}, format='json')
        self.assertEqual(response.status_code, 200)
        row = MouvementFinancier.objects.get()
        self.assertTrue(row.annule)
        self.assertEqual(row.motif_annulation, 'Saisie en double')
        self.assertEqual(self.client.get('/api/finances/mouvements/').json()['donnees']['total'], 0)
        self.assertEqual(self.client.get('/api/finances/mouvements/?annules=true').json()['donnees']['total'], 1)
        self.assertEqual(Decimal(self.client.get('/api/finances/rapport/').json()['donnees']['depenses']['CDF']), Decimal('0'))

    def test_edit_keeps_original_rate_and_revision_history(self):
        row_id = self.create(self.sale()).json()['donnees']['id']
        self.client.patch('/api/salons/proprietaire/', {'taux_usd_cdf': '3000'}, format='json')
        response = self.client.patch(f'/api/finances/mouvements/{row_id}/', self.sale(montant='50000', revision=1), format='json')
        self.assertEqual(response.status_code, 200, response.data)
        row = MouvementFinancier.objects.get()
        self.assertEqual(row.taux_change, Decimal('2500'))
        self.assertEqual(row.montant_usd, Decimal('20'))
        self.assertEqual(row.revision, 2)
        self.assertEqual(row.historique[0]['montant'], '25000.00')
        self.assertEqual(row.historique[0]['coiffeur'], str(self.hair.pk))
        self.assertEqual(self.client.patch(f'/api/finances/mouvements/{row_id}/', self.sale(montant='1000', revision=1), format='json').status_code, 409)

    def test_edit_archived_category_and_removed_team_member_keeps_original_relations(self):
        category = CategorieDepense.objects.create(salon=self.salon, nom='Ancienne')
        row_id = self.create(self.expense(categorie=category.pk)).json()['donnees']['id']
        category.actif = False; category.save()
        response = self.client.patch(f'/api/finances/mouvements/{row_id}/', self.expense(categorie=category.pk, revision=1, montant='7'), format='json')
        self.assertEqual(response.status_code, 200, response.data)
        sale_id = self.create(self.sale()).json()['donnees']['id']
        self.member.delete()
        response = self.client.patch(f'/api/finances/mouvements/{sale_id}/', self.sale(revision=1, montant='26000'), format='json')
        self.assertEqual(response.status_code, 200, response.data)

    def test_edit_requires_revision_and_cannot_change_type(self):
        row_id = self.create(self.expense()).json()['donnees']['id']
        self.assertEqual(self.client.patch(f'/api/finances/mouvements/{row_id}/', self.expense(), format='json').status_code, 409)
        self.assertEqual(self.client.patch(f'/api/finances/mouvements/{row_id}/', self.sale(revision=1), format='json').status_code, 400)

    def test_unauthenticated_hairdresser_and_csrf_are_denied(self):
        for client in [APIClient(), self.login(self.hair)]:
            self.assertEqual(client.get('/api/finances/rapport/').status_code, 403)
            self.assertEqual(client.post('/api/finances/mouvements/', self.expense(), format='json').status_code, 403)
        client = self.login(self.owner, csrf=False)
        self.assertEqual(client.post('/api/finances/mouvements/', self.expense(), format='json').status_code, 403)

    def test_custom_category_scope_duplicates_and_archive(self):
        response = self.client.post('/api/finances/categories/', {'nom': 'Décoration'}, format='json')
        self.assertEqual(response.status_code, 201)
        pk = response.json()['donnees']['id']
        self.assertEqual(self.client.post('/api/finances/categories/', {'nom': 'décoration'}, format='json').status_code, 400)
        self.assertEqual(self.client.post('/api/finances/categories/', {'nom': 'Coton'}, format='json').status_code, 400)
        self.assertEqual(self.client.post('/api/finances/categories/', {'nom': 'électricité'}, format='json').status_code, 400)
        other_categories = self.login(self.other).get('/api/finances/categories/').json()['donnees']
        self.assertNotIn(pk, [row['id'] for row in other_categories])
        self.assertEqual(self.client.patch(f'/api/finances/categories/{pk}/', {'actif': False}, format='json').status_code, 200)
        self.assertEqual(self.create(self.expense(categorie=pk)).status_code, 400)
        self.assertEqual(self.client.patch(f'/api/finances/categories/{self.category.pk}/', {'nom': 'Modifié'}, format='json').status_code, 404)

    def test_period_validation_filter_and_pagination(self):
        self.create(self.expense())
        previous = (timezone.localdate() - timedelta(days=40)).isoformat()
        self.create(self.expense(date=previous, libelle='Ancien achat'))
        self.assertEqual(self.client.get('/api/finances/mouvements/?type=DEPENSE&recherche=Ancien').json()['donnees']['total'], 1)
        self.assertEqual(self.client.get('/api/finances/rapport/?debut=2026-10-10&fin=2026-10-01').status_code, 400)
        self.assertEqual(self.client.get('/api/finances/mouvements/?page=-1').status_code, 400)
        self.assertEqual(self.client.get('/api/finances/rapport/?debut=invalid').status_code, 400)

    def test_csv_protects_formulas_and_contains_original_and_converted_amounts(self):
        self.create(self.expense(libelle='=HYPERLINK("https://example.com")', note='+Formule'))
        response = self.client.get('/api/finances/export/')
        self.assertEqual(response.status_code, 200)
        text = response.content.decode('utf-8-sig')
        self.assertIn("'=HYPERLINK", text)
        self.assertIn("'+Formule", text)
        self.assertIn('12500.00', text)
        self.assertIn('Montant original', text)
        self.assertEqual(self.login(self.hair).get('/api/finances/export/').status_code, 403)

    def test_salon_deletion_cascades_financial_data(self):
        self.create(self.expense())
        category = CategorieDepense.objects.create(salon=self.salon, nom='Privée')
        self.salon.delete()
        self.assertFalse(MouvementFinancier.objects.exists())
        self.assertFalse(CategorieDepense.objects.filter(pk=category.pk).exists())
        self.assertTrue(CategorieDepense.objects.filter(pk=self.category.pk).exists())
