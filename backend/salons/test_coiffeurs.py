"""Parcours coiffeur et isolation des données entre employés et salons."""
import io
import tempfile
import uuid
from datetime import timedelta
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from utilisateurs.models import Utilisateur
from services.models import Coiffure, PrestationSalon
from finances.models import MouvementFinancier
from commandes.models import Commande
from .models import Salon, MembreSalon, DemandeAdhesion
from .onboarding import code_recrutement, hash_code


class CoiffeurParcoursTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        config = override_settings(MEDIA_ROOT=media.name)
        config.enable()
        self.addCleanup(config.disable)
        self.owner = self.user('owner', 'PROPRIETAIRE')
        self.other_owner = self.user('other-owner', 'PROPRIETAIRE')
        self.hair = self.user('hair')
        self.other_hair = self.user('other-hair')
        self.salon = Salon.objects.create(proprietaire=self.owner, nom='Prestige', slug='prestige', taux_usd_cdf=2500)
        self.other_salon = Salon.objects.create(proprietaire=self.other_owner, nom='Autre', slug='autre', taux_usd_cdf=2500)
        for salon in [self.salon, self.other_salon]:
            salon.code_hash = hash_code(code_recrutement(salon))
            salon.save()
        self.client = self.login(self.hair)
        self.owner_client = self.login(self.owner)

    def user(self, name, role='COIFFEUR', complete=True):
        attrs = {'nom': 'Kasongo', 'post_nom': 'Mbuyi', 'prenom': name,
                 'date_naissance': '1998-05-12', 'telephones': ['+243812345678'],
                 'telephone': '+243812345678', 'photo': 'profils/fixture.png'} if complete else {}
        return Utilisateur.objects.create_user(f'{name}@example.fr', role=role, **attrs)

    def login(self, user):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(user, backend='utilisateurs.authentication.PasswordlessBackend')
        token = client.get('/api/auth/configuration/').json()['donnees']['csrf_token']
        client.credentials(HTTP_X_CSRFTOKEN=token)
        return client

    def join(self, salon=None):
        return self.client.post('/api/salons/adhesion/', {'code': code_recrutement(salon or self.salon)}, format='json')

    def member(self, user=None, salon=None):
        return MembreSalon.objects.create(coiffeur=user or self.hair, salon=salon or self.salon)

    def order(self, user=None, salon=None, **extra):
        return Commande.objects.create(salon=salon or self.salon, coiffeur=user, cle_operation=uuid.uuid4(),
            client_nom='Client Test', client_telephone='+243812345679', lignes=[{'nom': 'Coupe', 'quantite': 1,
            'montant_cdf': '10000', 'montant_usd': '4'}], total_cdf=10000, total_usd=4, taux_change=2500, **extra)

    def sale(self, user=None, salon=None, **extra):
        values = {'type': 'RECETTE', 'libelle': 'Coupe', 'montant': 10000, 'devise': 'CDF',
                  'taux_change': 2500, 'montant_cdf': 10000, 'montant_usd': 4, 'date': timezone.localdate(), 'quantite': 2}
        values.update(extra)
        return MouvementFinancier.objects.create(salon=salon or self.salon, coiffeur=user or self.hair, **values)

    def profile(self, phone='0812345678', **extra):
        data = {'nom': 'Kasongo', 'post_nom': 'Mbuyi', 'prenom': 'Jean', 'date_naissance': '1998-05-12',
                'telephones': [phone]}
        data.update(extra)
        return self.client.post('/api/auth/profil/coiffeur/', data, format='json')

    def test_whatsapp_normalized_and_role_retained(self):
        response = self.profile()
        self.assertEqual(response.status_code, 200)
        self.hair.refresh_from_db()
        self.assertEqual(self.hair.telephones, ['+243812345678'])
        self.assertEqual(self.hair.telephone, '+243812345678')
        self.assertEqual(self.hair.role, 'COIFFEUR')
        self.assertEqual(response.json()['donnees']['redirection'], '/coiffeur/')
        self.assertEqual(self.profile('0044812345678').status_code, 200)
        self.hair.refresh_from_db()
        self.assertEqual(self.hair.telephone, '+44812345678')

    def test_multiple_or_missing_country_code_rejected(self):
        self.assertEqual(self.profile(telephones=['+243812345678', '+243812345679']).status_code, 400)
        self.assertEqual(self.profile('812345678').status_code, 400)
        self.assertEqual(self.profile('+000000000').status_code, 400)

    def test_owner_cannot_edit_coiffeur_profile(self):
        self.assertEqual(self.owner_client.post('/api/auth/profil/coiffeur/', {}, format='json').status_code, 403)
        self.assertEqual(self.client.post('/api/auth/profil/', {}, format='json').status_code, 403)

    def test_initial_profile_requires_photo_and_upload_completes_profile(self):
        incomplete = self.user('new', complete=False)
        self.client = self.login(incomplete)
        self.assertEqual(self.profile().status_code, 400)
        content = io.BytesIO()
        Image.new('RGB', (24, 24), 'orange').save(content, format='PNG')
        data = {'nom': 'Kasongo', 'post_nom': 'Mbuyi', 'prenom': 'Jean', 'date_naissance': '1998-05-12',
            'telephones': '["0812345678"]', 'photo': SimpleUploadedFile('portrait.png', content.getvalue(), content_type='image/png')}
        response = self.client.post('/api/auth/profil/coiffeur/', data, format='multipart')
        self.assertEqual(response.status_code, 200, response.json())
        self.assertTrue(response.json()['donnees']['utilisateur']['profil_complet'])

    def test_incomplete_profile_cannot_join_or_read_workspace(self):
        self.client = self.login(self.user('incomplete', complete=False))
        self.assertEqual(self.join().status_code, 403)
        self.assertEqual(self.client.get('/api/salons/coiffeur/espace/').json()['donnees']['etat'], 'PROFIL')
        self.assertEqual(self.client.get('/api/salons/coiffeur/catalogue/').status_code, 403)

    def test_membership_requires_owner_confirmation(self):
        self.assertEqual(self.join().status_code, 200)
        self.assertFalse(MembreSalon.objects.filter(coiffeur=self.hair).exists())
        state = self.client.get('/api/salons/coiffeur/espace/').json()['donnees']
        self.assertEqual(state['etat'], 'EN_ATTENTE')
        self.assertIsNone(state['salon'])
        self.assertEqual(self.client.get('/api/salons/coiffeur/catalogue/').status_code, 404)
        pending = DemandeAdhesion.objects.get(coiffeur=self.hair)
        url = f'/api/salons/equipe/demandes/{pending.pk}/'
        self.assertEqual(self.login(self.other_owner).post(url, {'decision': 'accepter'}, format='json').status_code, 404)
        self.assertEqual(self.owner_client.post(url, {'decision': 'accepter'}, format='json').status_code, 200)
        state = self.client.get('/api/salons/coiffeur/espace/').json()['donnees']
        self.assertEqual(state['etat'], 'MEMBRE')
        self.assertEqual(state['salon']['nom'], 'Prestige')
        self.assertNotIn('code_hash', state['salon'])

    def test_cancel_allows_another_salon_and_owner_cannot_accept_cancelled_request(self):
        self.join()
        pending = DemandeAdhesion.objects.get(coiffeur=self.hair)
        self.assertEqual(self.join(self.other_salon).status_code, 409)
        self.assertEqual(self.client.delete('/api/salons/adhesion/').status_code, 200)
        self.assertEqual(self.owner_client.post(f'/api/salons/equipe/demandes/{pending.pk}/', {'decision': 'accepter'}, format='json').status_code, 409)
        self.assertEqual(self.join(self.other_salon).status_code, 200)
        self.assertEqual(self.client.get('/api/salons/coiffeur/espace/').json()['donnees']['demande']['salon'], 'Autre')

    def test_refused_request_can_be_resubmitted(self):
        self.join()
        pending = DemandeAdhesion.objects.get(coiffeur=self.hair)
        self.owner_client.post(f'/api/salons/equipe/demandes/{pending.pk}/', {'decision': 'refuser'}, format='json')
        self.assertEqual(self.client.get('/api/salons/coiffeur/espace/').json()['donnees']['etat'], 'REFUSEE')
        self.assertEqual(self.join().status_code, 200)
        pending.refresh_from_db()
        self.assertEqual(pending.statut, 'EN_ATTENTE')

    def test_reusing_older_code_shows_current_pending_request(self):
        self.join()
        self.client.delete('/api/salons/adhesion/')
        self.join(self.other_salon)
        self.client.delete('/api/salons/adhesion/')
        self.assertEqual(self.join().status_code, 200)
        state = self.client.get('/api/salons/coiffeur/espace/').json()['donnees']
        self.assertEqual(state['etat'], 'EN_ATTENTE')
        self.assertEqual(state['demande']['salon'], 'Prestige')

    def test_catalogue_only_selected_active_services_and_converts(self):
        self.member()
        coiffure = Coiffure.objects.get(code='tresses-collees')
        PrestationSalon.objects.create(salon=self.salon, coiffure=coiffure, prix=10000, devise_prix='CDF')
        PrestationSalon.objects.create(salon=self.other_salon, coiffure=coiffure, prix=20000, devise_prix='CDF')
        data = self.client.get('/api/salons/coiffeur/catalogue/').json()['donnees']['prestations']
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['prix_convertis']['USD'], '4.00')
        self.assertEqual(self.client.patch('/api/salons/proprietaire/catalogue/', {}, format='json').status_code, 403)

    def test_revenues_only_own_non_cancelled_sales_and_historical_amounts(self):
        self.member()
        own = self.sale()
        self.sale(user=self.other_hair)
        self.sale(type='DEPENSE')
        self.sale(annule=True)
        self.sale(salon=self.other_salon)
        self.salon.taux_usd_cdf = 3000
        self.salon.save()
        data = self.client.get('/api/salons/coiffeur/activite/').json()['donnees']
        self.assertEqual(data['total'], 1)
        self.assertEqual(data['mouvements'][0]['id'], str(own.pk))
        self.assertEqual(data['encaissements'], {'CDF': '10000.00', 'USD': '4.00', 'prestations': 2})
        self.assertNotIn('note', data['mouvements'][0])
        self.assertEqual(self.client.get('/api/salons/coiffeur/activite/?debut=2026-10-05&fin=2026-10-01').status_code, 400)

    def test_owner_assigns_only_own_active_members_and_checks_revision(self):
        self.member()
        self.member(self.other_hair, self.other_salon)
        order = self.order()
        url = f'/api/commandes/proprietaire/{order.pk}/affectation/'
        self.assertEqual(self.owner_client.patch(url, {'coiffeur': str(self.other_hair.pk), 'revision': 1}, format='json').status_code, 400)
        self.assertEqual(self.owner_client.patch(url, {'coiffeur': str(self.hair.pk), 'revision': 1}, format='json').status_code, 200)
        self.assertEqual(self.owner_client.patch(url, {'coiffeur': None, 'revision': 1}, format='json').status_code, 409)
        order.refresh_from_db()
        self.assertEqual(order.coiffeur, self.hair)
        self.assertEqual(self.login(self.other_owner).patch(url, {'coiffeur': None, 'revision': 2}, format='json').status_code, 404)

    def test_order_list_scoped_to_employee_and_current_salon(self):
        self.member()
        own = self.order(self.hair)
        self.order(self.other_hair)
        self.order(self.hair, self.other_salon)
        self.order()
        data = self.client.get('/api/commandes/coiffeur/').json()['donnees']
        self.assertEqual(data['total'], 1)
        self.assertEqual(data['commandes'][0]['id'], str(own.pk))

    def test_order_workflow_without_automatic_financial_entry(self):
        self.member()
        order = self.order(self.hair)
        url = f'/api/commandes/coiffeur/{order.pk}/'
        self.assertEqual(self.client.patch(url, {'statut': 'TERMINEE', 'revision': 1}, format='json').status_code, 409)
        self.assertEqual(self.client.patch(url, {'statut': 'EN_COURS', 'revision': 1}, format='json').status_code, 200)
        self.assertEqual(self.client.patch(url, {'statut': 'TERMINEE', 'revision': 1}, format='json').status_code, 409)
        self.assertEqual(self.client.patch(url, {'statut': 'TERMINEE', 'revision': 2}, format='json').status_code, 200)
        self.assertFalse(MouvementFinancier.objects.exists())
        self.assertEqual(self.owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/affectation/', {'coiffeur': None, 'revision': 3}, format='json').status_code, 409)

    def test_employee_cannot_modify_other_order_or_owner_finances(self):
        self.member()
        order = self.order(self.other_hair)
        self.assertEqual(self.client.patch(f'/api/commandes/coiffeur/{order.pk}/', {'statut': 'EN_COURS', 'revision': 1}, format='json').status_code, 404)
        self.assertEqual(self.client.patch(f'/api/commandes/proprietaire/{order.pk}/affectation/', {'coiffeur': str(self.hair.pk), 'revision': 1}, format='json').status_code, 403)
        self.assertEqual(self.client.get('/api/finances/mouvements/').status_code, 403)

    def test_revoked_membership_immediately_revokes_data_and_orders(self):
        member = self.member()
        order = self.order(self.hair)
        member.delete()
        self.assertEqual(self.client.get('/api/salons/coiffeur/espace/').json()['donnees']['etat'], 'A_REJOINDRE')
        for url in ['/api/salons/coiffeur/catalogue/', '/api/salons/coiffeur/activite/', '/api/commandes/coiffeur/']:
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.patch(f'/api/commandes/coiffeur/{order.pk}/', {'statut': 'EN_COURS', 'revision': 1}, format='json').status_code, 404)

    def test_expired_subscription_keeps_read_access_but_blocks_processing(self):
        self.member()
        order = self.order(self.hair)
        self.salon.essai_debut = timezone.now() - timedelta(days=8)
        self.salon.save()
        self.assertEqual(self.client.get('/api/commandes/coiffeur/').status_code, 200)
        self.assertFalse(self.client.get('/api/commandes/coiffeur/').json()['donnees']['traitement_disponible'])
        self.assertEqual(self.client.patch(f'/api/commandes/coiffeur/{order.pk}/', {'statut': 'EN_COURS', 'revision': 1}, format='json').status_code, 403)

    def test_anonymous_and_owner_cannot_read_coiffeur_data(self):
        for url in ['/api/salons/coiffeur/espace/', '/api/salons/coiffeur/catalogue/', '/api/salons/coiffeur/activite/', '/api/commandes/coiffeur/']:
            self.assertEqual(APIClient().get(url).status_code, 403)
            self.assertEqual(self.owner_client.get(url).status_code, 403)

    def test_mutations_require_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.hair, backend='utilisateurs.authentication.PasswordlessBackend')
        self.assertEqual(client.post('/api/salons/adhesion/', {'code': code_recrutement(self.salon)}, format='json').status_code, 403)
