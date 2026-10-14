import uuid
from datetime import timedelta
from decimal import Decimal
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from utilisateurs.models import Utilisateur
from salons.models import Salon
from services.models import Coiffure, PrestationSalon
from finances.models import MouvementFinancier
from .models import Commande


class CommandesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = Utilisateur.objects.create_user('order-owner@example.fr', role='PROPRIETAIRE')
        self.other = Utilisateur.objects.create_user('order-other@example.fr', role='PROPRIETAIRE')
        self.salon = Salon.objects.create(proprietaire=self.owner, nom='Commandes', slug='commandes', taux_usd_cdf='2500', commandes_activees=True)
        self.foreign = Salon.objects.create(proprietaire=self.other, nom='Autre', slug='autre-commandes', taux_usd_cdf='2500', commandes_activees=True)
        self.service = PrestationSalon.objects.create(salon=self.salon, coiffure=Coiffure.objects.first(), prix='5.25', devise_prix='USD')
        self.service_cdf = PrestationSalon.objects.create(salon=self.salon, coiffure=Coiffure.objects.last(), prix='10000', devise_prix='CDF')
        self.outside = PrestationSalon.objects.create(salon=self.foreign, coiffure=Coiffure.objects.first(), prix='10')
        self.public = APIClient(enforce_csrf_checks=True)
        page = self.public.get('/salon/commandes')
        self.csrf = page.cookies['csrftoken'].value
        self.public.credentials(HTTP_X_CSRFTOKEN=self.csrf)
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.force_login(self.owner, backend='utilisateurs.authentication.PasswordlessBackend')
        token = self.client.get('/api/auth/configuration/').json()['donnees']['csrf_token']
        self.client.credentials(HTTP_X_CSRFTOKEN=token)

    def payload(self, **changes):
        return {'cle_operation': str(uuid.uuid4()), 'client_nom': 'Marie Client', 'client_telephone': '+243812345678',
                'note': 'Demain matin', 'lignes': [{'prestation': self.service.pk, 'quantite': 2},
                                                {'prestation': self.service_cdf.pk, 'quantite': 1}], **changes}

    def post(self, data=None):
        return self.public.post('/api/commandes/salon/commandes/', data or self.payload(), format='json')

    def test_public_cart_and_owner_page(self):
        page = self.public.get('/salon/commandes')
        self.assertContains(page, 'client-order-form')
        self.assertIn('no-store', page.headers['Cache-Control'])
        self.assertContains(page, f'data-order-add="{self.service.pk}"')
        self.salon.commandes_activees = False; self.salon.save()
        self.assertNotContains(self.public.get('/salon/commandes'), 'client-order-form')
        self.assertContains(self.public.get('/salon/commandes'), 'Contacter le salon')

    def test_order_snapshots_server_prices_and_is_not_revenue(self):
        data = self.payload(total_cdf='1', statut='TERMINEE')
        self.assertEqual(self.post(data).status_code, 201)
        order = Commande.objects.get()
        self.assertEqual(order.total_cdf, Decimal('36250.00'))
        self.assertEqual(order.total_usd, Decimal('14.50'))
        self.assertEqual(order.statut, 'EN_ATTENTE')
        self.assertEqual(order.lignes[0]['prix'], '5.25')
        self.salon.taux_usd_cdf = Decimal('3000'); self.salon.save()
        self.service.prix = '10'; self.service.save()
        order.refresh_from_db()
        self.assertEqual(order.taux_change, Decimal('2500'))
        self.assertEqual(order.total_usd, Decimal('14.50'))
        self.assertFalse(MouvementFinancier.objects.exists())

    def test_idempotency_and_conflicting_replay(self):
        data = self.payload()
        first = self.post(data)
        self.assertEqual(self.post(data).status_code, 200)
        self.assertEqual(Commande.objects.count(), 1)
        self.assertEqual(self.post({**data, 'client_nom': 'Autre Client'}).status_code, 409)
        self.assertEqual(first.json()['donnees']['statut'], 'EN_ATTENTE')

    def test_guest_csrf_is_required(self):
        guest = APIClient(enforce_csrf_checks=True)
        response = guest.post('/api/commandes/salon/commandes/', self.payload(), format='json')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Commande.objects.exists())

    def test_foreign_inactive_and_missing_prices_rejected(self):
        self.assertEqual(self.post(self.payload(lignes=[{'prestation': self.outside.pk, 'quantite': 1}])).status_code, 409)
        for price, active, currency in [(None, True, 'CDF'), ('5', False, 'CDF'), ('5', True, 'EUR')]:
            self.service.prix = price; self.service.actif = active; self.service.devise_prix = currency; self.service.save()
            self.assertEqual(self.post().status_code, 409)
        self.assertFalse(Commande.objects.exists())

    def test_input_bounds_and_duplicates(self):
        for changes in [{'client_telephone': 'xxx'}, {'client_telephone': '()()---'}, {'client_telephone': '000000000'}, {'client_nom': ''}, {'lignes': []},
                        {'lignes': [{'prestation': self.service.pk, 'quantite': 0}]},
                        {'lignes': [{'prestation': self.service.pk, 'quantite': 11}]},
                        {'lignes': [{'prestation': self.service.pk, 'quantite': 1}] * 2},
                        {'cle_operation': 'incorrect'}]:
            self.assertEqual(self.post(self.payload(**changes)).status_code, 400)

    def test_disabled_expired_no_rate_and_inactive_owner(self):
        self.salon.commandes_activees = False; self.salon.save()
        self.assertEqual(self.post().status_code, 409)
        self.salon.commandes_activees = True; self.salon.essai_debut = timezone.now() - timedelta(days=8); self.salon.save()
        self.assertEqual(self.post().status_code, 409)
        self.assertNotContains(self.public.get('/salon/commandes'), 'client-order-form')
        self.salon.abonnement_jusqua = timezone.now() + timedelta(days=20); self.salon.taux_usd_cdf = None; self.salon.save()
        self.assertEqual(self.post().status_code, 409)
        self.owner.is_active = False; self.owner.save()
        self.assertEqual(self.post().status_code, 404)

    def test_owner_toggle_validates_rate_and_subscription(self):
        url = '/api/commandes/proprietaire/'
        self.assertEqual(self.client.patch(url, {'active': False}, format='json').status_code, 200)
        self.salon.refresh_from_db(); self.assertFalse(self.salon.commandes_activees)
        self.salon.taux_usd_cdf = None; self.salon.save()
        self.assertEqual(self.client.patch(url, {'active': True}, format='json').status_code, 400)
        self.salon.taux_usd_cdf = Decimal('2500'); self.salon.essai_debut = timezone.now() - timedelta(days=8); self.salon.save()
        self.assertEqual(self.client.patch(url, {'active': True}, format='json').status_code, 403)
        self.assertEqual(self.client.patch(url, {'active': False}, format='json').status_code, 200)

    def test_owner_scoping_transitions_and_revision(self):
        self.post()
        order = Commande.objects.get()
        self.client.force_authenticate(self.other)
        listing = self.client.get('/api/commandes/proprietaire/').json()['donnees']
        self.assertEqual(listing['total'], 0)
        url = f'/api/commandes/proprietaire/{order.pk}/'
        self.assertEqual(self.client.patch(url, {'statut': 'EN_COURS', 'revision': 1}, format='json').status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.patch(url, {'statut': 'TERMINEE', 'revision': 1}, format='json').status_code, 409)
        self.assertEqual(self.client.patch(url, {'statut': 'EN_COURS', 'revision': 1}, format='json').status_code, 200)
        self.assertEqual(self.client.patch(url, {'statut': 'TERMINEE', 'revision': 1}, format='json').status_code, 409)
        self.assertEqual(self.client.patch(url, {'statut': 'TERMINEE', 'revision': 2}, format='json').status_code, 200)
        self.assertEqual(self.client.patch(url, {'statut': 'ANNULEE', 'revision': 3}, format='json').status_code, 409)
        self.assertFalse(MouvementFinancier.objects.exists())

    def test_roles_cannot_read_clients(self):
        self.assertEqual(self.public.get('/api/commandes/proprietaire/').status_code, 403)
        hair = Utilisateur.objects.create_user('orders-hair@example.fr', role='COIFFEUR')
        self.client.force_authenticate(hair)
        self.assertEqual(self.client.get('/api/commandes/proprietaire/').status_code, 403)

    def test_filter_and_public_rate_limit(self):
        self.post()
        self.assertEqual(self.client.get('/api/commandes/proprietaire/?statut=EN_COURS').json()['donnees']['total'], 0)
        self.assertEqual(self.client.get('/api/commandes/proprietaire/?statut=WRONG').status_code, 400)
        data = self.payload()
        for index in range(29):
            self.public.credentials(HTTP_X_CSRFTOKEN=self.csrf, HTTP_X_FORWARDED_FOR=f'1.2.3.{index}')
            self.post(data)
        self.assertEqual(self.post(data).status_code, 429)

    def test_family_selection_keeps_each_recipient_and_checks_quantity(self):
        data = self.payload(lignes=[{'prestation': self.service.pk, 'quantite': 2, 'beneficiaires': ['Moi', 'Amina']}])
        self.assertEqual(self.post(data).status_code, 201)
        order = Commande.objects.get()
        self.assertEqual(order.lignes[0]['beneficiaires'], ['Moi', 'Amina'])
        self.assertEqual(self.post(data).status_code, 200)
        changed = {**data, 'lignes': [{'prestation': self.service.pk, 'quantite': 2, 'beneficiaires': ['Moi', 'Jean']}]}
        self.assertEqual(self.post(changed).status_code, 409)
        self.assertEqual(self.post(self.payload(lignes=[{'prestation': self.service.pk, 'quantite': 2, 'beneficiaires': ['Amina']}])).status_code, 400)
        self.assertEqual(self.post(self.payload(lignes=[{'prestation': self.service.pk, 'quantite': 1, 'beneficiaires': [' ']}])).status_code, 400)
        self.assertEqual(Commande.objects.count(), 1)

    def test_guest_tracks_only_orders_created_in_own_session(self):
        response = self.post()
        identifier = response.json()['donnees']['id']
        url = f'/api/commandes/client/{identifier}/'
        tracking = self.public.get(url)
        self.assertEqual(tracking.status_code, 200)
        self.assertIn('no-store', tracking.headers['Cache-Control'])
        self.assertEqual(tracking.json()['donnees']['statut'], 'EN_ATTENTE')
        self.assertNotIn('client_telephone', tracking.json()['donnees'])
        self.assertEqual(APIClient().get(url).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.patch(f'/api/commandes/proprietaire/{identifier}/', {'statut': 'EN_COURS', 'revision': 1}, format='json')
        self.assertEqual(self.public.get(url).json()['donnees']['statut'], 'EN_COURS')
        self.assertEqual(Utilisateur.objects.count(), 2)

    def test_retry_registers_tracking_even_after_loss_of_guest_session(self):
        data = self.payload()
        identifier = self.post(data).json()['donnees']['id']
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get('/salon/commandes').cookies['csrftoken'].value
        client.credentials(HTTP_X_CSRFTOKEN=csrf)
        url = f'/api/commandes/client/{identifier}/'
        self.assertEqual(client.get(url).status_code, 404)
        self.assertEqual(client.post('/api/commandes/salon/commandes/', data, format='json').status_code, 200)
        self.assertEqual(client.get(url).status_code, 200)
        self.assertEqual(Commande.objects.count(), 1)

    def test_public_catalogue_uses_salon_service_ids_and_exposes_unpriced_models(self):
        import json
        import re
        self.service_cdf.prix = None
        self.service_cdf.save()
        page = self.public.get('/salon/commandes')
        encoded = re.search(r'<script id="commande-catalogue" type="application/json">(.*?)</script>', page.content.decode(), re.S).group(1)
        data = json.loads(encoded)
        rows = {row['id']: row for row in data['services']}
        self.assertEqual(set(rows), {self.service.pk, self.service_cdf.pk})
        self.assertIsNone(rows[self.service_cdf.pk]['prix'])
        self.assertEqual(rows[self.service.pk]['prix_convertis']['CDF'], '13125.00')
        self.assertTrue(data['disponible'])
