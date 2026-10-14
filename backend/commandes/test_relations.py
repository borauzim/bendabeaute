"""Parcours réels entre trois sessions indépendantes, sur une base de test isolée."""
import io
import re
import tempfile
import uuid
from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from utilisateurs.models import Utilisateur
from salons.models import Salon, MembreSalon, DemandeAdhesion
from salons.onboarding import code_recrutement, hash_code
from services.models import Coiffure, PrestationSalon
from finances.models import MouvementFinancier
from .models import Commande


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class RelationsSalonTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.owner = self.user('owner', 'PROPRIETAIRE')
        self.other_owner = self.user('other-owner', 'PROPRIETAIRE')
        self.hair = self.user('hair', 'COIFFEUR')
        self.other_hair = self.user('other-hair', 'COIFFEUR')
        self.salon = self.salon_fixture(self.owner, 'relations')
        self.other_salon = self.salon_fixture(self.other_owner, 'autres-relations')
        self.service = PrestationSalon.objects.create(salon=self.salon, coiffure=Coiffure.objects.first(), prix=10000)
        self.foreign_service = PrestationSalon.objects.create(salon=self.other_salon, coiffure=Coiffure.objects.first(), prix=20000)
        self.member = MembreSalon.objects.create(salon=self.salon, coiffeur=self.hair)
        MembreSalon.objects.create(salon=self.other_salon, coiffeur=self.other_hair)
        self.owner_client = self.login(self.owner)
        self.hair_client = self.login(self.hair)
        self.other_owner_client = self.login(self.other_owner)
        self.other_hair_client = self.login(self.other_hair)
        self.guest = self.guest_client(self.salon)

    def user(self, name, role):
        return Utilisateur.objects.create_user(f'{name}@relations.example', role=role, nom='Kasongo',
            post_nom='Mbuyi', prenom=name, date_naissance='1998-05-12', photo='profils/fixture.png',
            telephone='+243812345678', telephones=['+243812345678'])

    def salon_fixture(self, owner, slug):
        salon = Salon.objects.create(proprietaire=owner, nom=slug, slug=slug, taux_usd_cdf=2500, commandes_activees=True)
        salon.code_hash = hash_code(code_recrutement(salon))
        salon.save()
        return salon

    def security(self, client):
        response = client.get('/api/auth/configuration/')
        self.assertEqual(response.status_code, 200)
        client.credentials(HTTP_X_CSRFTOKEN=response.json()['donnees']['csrf_token'])

    def login(self, user):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(user, backend='utilisateurs.authentication.PasswordlessBackend')
        self.security(client)
        return client

    def guest_client(self, salon):
        client = APIClient(enforce_csrf_checks=True)
        page = client.get(salon.get_absolute_url())
        self.assertEqual(page.status_code, 200)
        client.credentials(HTTP_X_CSRFTOKEN=page.cookies['csrftoken'].value)
        return client

    def body(self, service=None):
        return {'cle_operation': str(uuid.uuid4()), 'client_nom': 'Marie Client', 'client_telephone': '+243812345680',
            'note': 'Pour moi et ma fille', 'lignes': [{'prestation': (service or self.service).pk,
            'quantite': 2, 'beneficiaires': ['Moi', 'Amina']}]}

    def place(self, body=None, client=None, salon=None):
        response = (client or self.guest).post(f'/api/commandes/salon/{(salon or self.salon).slug}/', body or self.body(), format='json')
        self.assertIn(response.status_code, [200, 201], response.json())
        return Commande.objects.get(pk=response.json()['donnees']['id'])

    def assign(self, order, hair=None):
        response = self.owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/affectation/',
            {'coiffeur': str((hair or self.hair).pk), 'revision': order.revision}, format='json')
        self.assertEqual(response.status_code, 200, response.json())
        order.refresh_from_db()

    def status(self, order, status, client=None):
        response = (client or self.hair_client).patch(f'/api/commandes/coiffeur/{order.pk}/',
            {'statut': status, 'revision': order.revision}, format='json')
        self.assertEqual(response.status_code, 200, response.json())
        order.refresh_from_db()

    def sale_body(self):
        return {'cle_operation': str(uuid.uuid4()), 'type': 'RECETTE', 'libelle': 'Deux coiffures',
            'montant': '20000', 'devise': 'CDF', 'date': str(timezone.localdate()),
            'prestation': self.service.pk, 'coiffeur': str(self.hair.pk), 'quantite': 2}

    def sale(self, body=None):
        response = self.owner_client.post('/api/finances/mouvements/', body or self.sale_body(), format='json')
        self.assertEqual(response.status_code, 201, response.json())
        return MouvementFinancier.objects.get(pk=response.json()['donnees']['id'])

    def activity(self):
        response = self.hair_client.get('/api/salons/coiffeur/activite/')
        self.assertEqual(response.status_code, 200)
        return response.json()['donnees']

    def test_family_order_from_guest_to_owner_to_hairdresser_and_back(self):
        accounts = Utilisateur.objects.count()
        order = self.place()
        self.assertEqual(self.hair_client.get('/api/commandes/coiffeur/').json()['donnees']['total'], 0)
        owner_data = self.owner_client.get('/api/commandes/proprietaire/').json()['donnees']
        self.assertEqual(owner_data['commandes'][0]['lignes'][0]['beneficiaires'], ['Moi', 'Amina'])
        self.assign(order)
        assigned = self.hair_client.get('/api/commandes/coiffeur/').json()['donnees']
        self.assertEqual(assigned['total'], 1)
        self.assertEqual(assigned['commandes'][0]['lignes'][0]['beneficiaires'], ['Moi', 'Amina'])
        for status in ['EN_COURS', 'TERMINEE']:
            self.status(order, status)
            self.assertEqual(self.guest.get(f'/api/commandes/client/{order.pk}/').json()['donnees']['statut'], status)
            self.assertEqual(self.owner_client.get('/api/commandes/proprietaire/').json()['donnees']['commandes'][0]['statut'], status)
        self.assertFalse(MouvementFinancier.objects.exists())
        movement = self.sale()
        self.assertEqual(self.activity()['encaissements'], {'CDF': '20000.00', 'USD': '8.00', 'prestations': 2})
        self.assertEqual(Decimal(self.owner_client.get('/api/finances/rapport/').json()['donnees']['recettes']['CDF']), Decimal('20000'))
        self.assertEqual(self.owner_client.delete(f'/api/finances/mouvements/{movement.pk}/', {'motif': 'Correction de caisse', 'revision': 1}, format='json').status_code, 200)
        self.assertEqual(self.activity()['encaissements']['CDF'], '0.00')
        self.assertEqual(Utilisateur.objects.count(), accounts)

    def test_three_sessions_do_not_leak_other_salons_or_roles(self):
        order = self.place()
        self.assign(order)
        outsider = self.guest_client(self.other_salon)
        self.assertEqual(outsider.get(f'/api/commandes/client/{order.pk}/').status_code, 404)
        self.assertEqual(self.other_owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/', {'statut': 'EN_COURS', 'revision': order.revision}, format='json').status_code, 404)
        self.assertEqual(self.other_hair_client.patch(f'/api/commandes/coiffeur/{order.pk}/', {'statut': 'EN_COURS', 'revision': order.revision}, format='json').status_code, 404)
        self.assertEqual(self.owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/affectation/', {'coiffeur': str(self.other_hair.pk), 'revision': order.revision}, format='json').status_code, 400)
        for client in [self.guest, self.hair_client]:
            self.assertEqual(client.patch('/api/commandes/proprietaire/', {'active': False}, format='json').status_code, 403)
            self.assertEqual(client.get('/api/finances/rapport/').status_code, 403)
        self.assertEqual(self.guest.post('/api/commandes/salon/relations/', self.body(self.foreign_service), format='json').status_code, 409)

    def test_reassignment_invalidates_old_employee_and_stale_owner_actions(self):
        replacement = self.user('replacement', 'COIFFEUR')
        MembreSalon.objects.create(salon=self.salon, coiffeur=replacement)
        replacement_client = self.login(replacement)
        order = self.place()
        self.assign(order)
        stale = order.revision
        self.assign(order, replacement)
        self.assertEqual(self.hair_client.patch(f'/api/commandes/coiffeur/{order.pk}/', {'statut': 'EN_COURS', 'revision': stale}, format='json').status_code, 404)
        self.status(order, 'EN_COURS', replacement_client)
        self.assertEqual(self.owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/', {'statut': 'TERMINEE', 'revision': stale}, format='json').status_code, 409)
        self.assertEqual(self.guest.get(f'/api/commandes/client/{order.pk}/').json()['donnees']['statut'], 'EN_COURS')

    def test_removal_releases_open_orders_and_preserves_finished_history(self):
        opened = self.place()
        finished = self.place()
        self.assign(opened)
        self.assign(finished)
        self.status(finished, 'EN_COURS')
        self.status(finished, 'TERMINEE')
        movement = self.sale()
        old_revision = opened.revision
        self.assertEqual(self.owner_client.delete(f'/api/salons/proprietaire/equipe/{self.member.pk}/').status_code, 200)
        opened.refresh_from_db()
        finished.refresh_from_db()
        self.assertIsNone(opened.coiffeur_id)
        self.assertEqual(opened.revision, old_revision + 1)
        self.assertEqual(finished.coiffeur_id, self.hair.pk)
        self.assertTrue(MouvementFinancier.objects.filter(pk=movement.pk).exists())
        self.assertEqual(self.hair_client.get('/api/commandes/coiffeur/').status_code, 404)
        self.assertEqual(self.guest.get(f'/api/commandes/client/{opened.pk}/').json()['donnees']['statut'], 'EN_ATTENTE')
        self.assertEqual(self.hair_client.post('/api/salons/adhesion/', {'code': code_recrutement(self.salon)}, format='json').status_code, 200)
        demand = DemandeAdhesion.objects.get(coiffeur=self.hair)
        self.assertEqual(self.owner_client.post(f'/api/salons/equipe/demandes/{demand.pk}/', {'decision': 'accepter'}, format='json').status_code, 200)
        self.assertEqual(self.hair_client.get('/api/commandes/coiffeur/?actives=true').json()['donnees']['total'], 0)

    def test_reception_off_stops_new_orders_but_not_processing_or_retries(self):
        body = self.body()
        order = self.place(body)
        self.assign(order)
        self.assertEqual(self.owner_client.patch('/api/commandes/proprietaire/', {'active': False}, format='json').status_code, 200)
        self.assertEqual(self.guest.post('/api/commandes/salon/relations/', self.body(), format='json').status_code, 409)
        self.assertEqual(self.guest.post('/api/commandes/salon/relations/', body, format='json').status_code, 200)
        self.status(order, 'EN_COURS')
        self.assertEqual(self.guest.get(f'/api/commandes/client/{order.pk}/').json()['donnees']['statut'], 'EN_COURS')
        self.assertEqual(Commande.objects.count(), 1)

    def test_expiry_and_renewal_apply_to_all_three_spaces(self):
        order = self.place()
        self.assign(order)
        self.salon.essai_debut = timezone.now() - timedelta(days=8)
        self.salon.save()
        self.assertEqual(self.guest.post('/api/commandes/salon/relations/', self.body(), format='json').status_code, 409)
        self.assertEqual(self.hair_client.patch(f'/api/commandes/coiffeur/{order.pk}/', {'statut': 'EN_COURS', 'revision': order.revision}, format='json').status_code, 403)
        self.assertEqual(self.owner_client.post('/api/finances/mouvements/', self.sale_body(), format='json').status_code, 403)
        self.assertEqual(self.owner_client.get('/api/commandes/proprietaire/').status_code, 200)
        self.assertEqual(self.hair_client.get('/api/commandes/coiffeur/').status_code, 200)
        self.assertEqual(self.guest.get(f'/api/commandes/client/{order.pk}/').status_code, 200)
        self.salon.abonnement_jusqua = timezone.now() + timedelta(days=30)
        self.salon.save()
        self.status(order, 'EN_COURS')
        self.sale()
        self.place()

    def test_financial_retry_after_employee_removed_returns_original_sale(self):
        body = self.sale_body()
        movement = self.sale(body)
        self.owner_client.delete(f'/api/salons/proprietaire/equipe/{self.member.pk}/')
        response = self.owner_client.post('/api/finances/mouvements/', body, format='json')
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()['donnees']['id'], str(movement.pk))
        self.assertEqual(MouvementFinancier.objects.count(), 1)
        self.assertEqual(self.owner_client.post('/api/finances/mouvements/', {**body, 'cle_operation': str(uuid.uuid4())}, format='json').status_code, 400)

    def test_financial_retry_after_service_archived_returns_original_sale(self):
        body = self.sale_body()
        movement = self.sale(body)
        self.service.actif = False
        self.service.save()
        response = self.owner_client.post('/api/finances/mouvements/', body, format='json')
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()['donnees']['id'], str(movement.pk))
        self.assertEqual(self.owner_client.post('/api/finances/mouvements/', {**body, 'cle_operation': str(uuid.uuid4())}, format='json').status_code, 400)

    def test_rate_and_price_changes_preserve_customer_and_employee_history(self):
        order = self.place()
        self.assign(order)
        movement = self.sale()
        self.assertEqual(self.owner_client.patch('/api/salons/proprietaire/', {'taux_usd_cdf': '3000'}, format='json').status_code, 200)
        self.assertEqual(self.owner_client.patch('/api/salons/proprietaire/catalogue/', {'prestations': [{'id': self.service.pk, 'prix': '18000', 'devise_prix': 'CDF'}]}, format='json').status_code, 200)
        data = self.guest.get(f'/api/commandes/client/{order.pk}/').json()['donnees']
        self.assertEqual(data['total_cdf'], '20000.00')
        self.assertEqual(data['total_usd'], '8.00')
        self.assertEqual(self.activity()['encaissements']['USD'], '8.00')
        movement.refresh_from_db()
        self.assertEqual(str(movement.taux_change), '2500.0000')
        catalogue = self.hair_client.get('/api/salons/coiffeur/catalogue/').json()['donnees']
        self.assertEqual(catalogue['prestations'][0]['prix_convertis']['USD'], '6.00')

    def test_expiry_during_owner_status_request_is_checked_after_lock(self):
        order = self.place()
        self.salon.essai_debut = timezone.now() - timedelta(days=8)
        self.salon.save()
        # Représente l'autorisation obtenue juste avant l'expiration et l'attente du verrou.
        with patch('abonnements.logic.AbonnementActif.has_permission', return_value=True):
            response = self.owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/', {'statut': 'EN_COURS', 'revision': 1}, format='json')
        self.assertEqual(response.status_code, 403)
        order.refresh_from_db()
        self.assertEqual(order.statut, 'EN_ATTENTE')

    def test_fresh_otp_profiles_publication_and_membership_before_first_order(self):
        def register(email, role, phone):
            client = APIClient(enforce_csrf_checks=True)
            self.security(client)
            challenge = client.post('/api/auth/otp/demander/', {'email': email}, format='json')
            self.assertEqual(challenge.status_code, 200)
            code = re.search(r'connexion : ([0-9]{6})\n', mail.outbox[-1].body).group(1)
            verified = client.post('/api/auth/otp/verifier/', {'challenge_id': challenge.json()['donnees']['challenge_id'], 'code': code}, format='json')
            self.assertEqual(verified.status_code, 200)
            self.security(client)
            self.assertEqual(client.post('/api/auth/role/', {'role': role}, format='json').status_code, 200)
            content = io.BytesIO()
            Image.new('RGB', (24, 24), 'orange').save(content, format='PNG')
            profile = {'nom': 'Mapendo', 'post_nom': 'Test', 'prenom': 'Amina', 'date_naissance': '1998-05-12',
                       'telephones': '["' + phone + '"]', 'photo': SimpleUploadedFile('photo.png', content.getvalue(), content_type='image/png')}
            endpoint = '/api/auth/profil/coiffeur/' if role == 'COIFFEUR' else '/api/auth/profil/'
            self.assertEqual(client.post(endpoint, profile, format='multipart').status_code, 200)
            return client, Utilisateur.objects.get(email=email)
        owner_client, owner = register('new-owner@relations.example', 'PROPRIETAIRE', '+243812345671')
        hair_client, hair = register('new-hair@relations.example', 'COIFFEUR', '0812345672')
        logo = io.BytesIO()
        Image.new('RGB', (24, 24), 'orange').save(logo, format='PNG')
        self.assertEqual(owner_client.post('/api/salons/configuration/', {'etape': 'logo', 'logo': SimpleUploadedFile('logo.png', logo.getvalue(), content_type='image/png')}, format='multipart').status_code, 200)
        salon = Salon.objects.get(proprietaire=owner)
        self.assertEqual(APIClient().get(salon.get_absolute_url()).status_code, 404)
        for body in [{'etape': 'nom', 'nom': 'Nouveau salon'}, {'etape': 'localisation', 'mode': 'adresse', 'adresse': 'Kinshasa'},
                     {'etape': 'catalogue', 'prestations': [{'coiffure_id': self.service.coiffure_id}]}, {'etape': 'finaliser'}]:
            self.assertEqual(owner_client.post('/api/salons/configuration/', body, format='json').status_code, 200)
        salon.refresh_from_db()
        self.assertEqual(owner_client.patch('/api/salons/proprietaire/', {'taux_usd_cdf': '2500'}, format='json').status_code, 200)
        service = salon.prestations.get()
        self.assertEqual(owner_client.patch('/api/salons/proprietaire/catalogue/', {'prestations': [{'id': service.pk, 'prix': '10000', 'devise_prix': 'CDF'}]}, format='json').status_code, 200)
        self.assertEqual(owner_client.patch('/api/commandes/proprietaire/', {'active': True}, format='json').status_code, 200)
        self.assertEqual(hair_client.post('/api/salons/adhesion/', {'code': code_recrutement(salon)}, format='json').status_code, 200)
        self.assertEqual(hair_client.get('/api/commandes/coiffeur/').status_code, 404)
        pending = DemandeAdhesion.objects.get(coiffeur=hair)
        self.assertEqual(owner_client.post(f'/api/salons/equipe/demandes/{pending.pk}/', {'decision': 'accepter'}, format='json').status_code, 200)
        self.assertEqual(hair_client.get('/api/salons/coiffeur/espace/').json()['donnees']['etat'], 'MEMBRE')
        qr = owner_client.get('/api/salons/configuration/qr/?telechargement=pdf&taille=A4')
        self.assertEqual(qr.status_code, 200)
        self.assertTrue(qr.content.startswith(b'%PDF'))
        guest = self.guest_client(salon)
        order = self.place(self.body(service), guest, salon)
        self.assertEqual(owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/affectation/', {'coiffeur': str(hair.pk), 'revision': 1}, format='json').status_code, 200)
        order.refresh_from_db()
        self.status(order, 'EN_COURS', hair_client)
        self.assertEqual(guest.get(f'/api/commandes/client/{order.pk}/').json()['donnees']['statut'], 'EN_COURS')

    def test_removed_employee_joining_another_salon_cannot_recover_old_data(self):
        order = self.place()
        self.assign(order)
        self.sale()
        self.owner_client.delete(f'/api/salons/proprietaire/equipe/{self.member.pk}/')
        response = self.hair_client.post('/api/salons/adhesion/', {'code': code_recrutement(self.other_salon)}, format='json')
        self.assertEqual(response.status_code, 200)
        demand = DemandeAdhesion.objects.get(coiffeur=self.hair)
        self.assertEqual(self.other_owner_client.post(f'/api/salons/equipe/demandes/{demand.pk}/', {'decision': 'accepter'}, format='json').status_code, 200)
        self.assertEqual(self.hair_client.get('/api/commandes/coiffeur/').json()['donnees']['total'], 0)
        self.assertEqual(self.activity()['encaissements']['CDF'], '0.00')
        self.assertEqual(self.hair_client.patch(f'/api/commandes/coiffeur/{order.pk}/', {'statut': 'EN_COURS', 'revision': order.revision}, format='json').status_code, 404)
        self.assertEqual(self.owner_client.get('/api/finances/mouvements/').json()['donnees']['total'], 1)

    def test_changed_financial_retry_cannot_mutate_historical_or_foreign_relations(self):
        body = self.sale_body()
        movement = self.sale(body)
        self.owner_client.delete(f'/api/salons/proprietaire/equipe/{self.member.pk}/')
        self.assertEqual(self.owner_client.post('/api/finances/mouvements/', {**body, 'montant': '25000'}, format='json').status_code, 409)
        self.assertEqual(self.owner_client.post('/api/finances/mouvements/', {**body, 'coiffeur': str(self.other_hair.pk)}, format='json').status_code, 400)
        self.assertEqual(self.owner_client.post('/api/finances/mouvements/', {**body, 'prestation': self.foreign_service.pk}, format='json').status_code, 400)
        self.assertEqual(self.owner_client.post('/api/finances/mouvements/', {**body, 'cle_operation': 'invalide'}, format='json').status_code, 400)
        movement.refresh_from_db()
        self.assertEqual(movement.montant, Decimal('20000'))
        self.assertEqual(MouvementFinancier.objects.count(), 1)

    def test_expiry_during_financial_writes_and_price_change_is_checked_after_lock(self):
        movement = self.sale()
        self.salon.essai_debut = timezone.now() - timedelta(days=8)
        self.salon.save()
        with patch('abonnements.logic.AbonnementActif.has_permission', return_value=True):
            self.assertEqual(self.owner_client.post('/api/finances/mouvements/', self.sale_body(), format='json').status_code, 403)
            self.assertEqual(self.owner_client.patch(f'/api/finances/mouvements/{movement.pk}/', {**self.sale_body(), 'montant': '25000', 'revision': 1}, format='json').status_code, 403)
            self.assertEqual(self.owner_client.delete(f'/api/finances/mouvements/{movement.pk}/', {'motif': 'Annulation', 'revision': 1}, format='json').status_code, 403)
            self.assertEqual(self.owner_client.patch('/api/salons/proprietaire/catalogue/', {'prestations': [{'id': self.service.pk, 'prix': '18000', 'devise_prix': 'CDF'}]}, format='json').status_code, 403)
        movement.refresh_from_db()
        self.service.refresh_from_db()
        self.assertFalse(movement.annule)
        self.assertEqual(movement.montant, Decimal('20000'))
        self.assertEqual(self.service.prix, Decimal('10000'))
        self.assertEqual(MouvementFinancier.objects.count(), 1)

    def test_removal_releases_in_progress_order_and_invalidates_old_revision(self):
        order = self.place()
        self.assign(order)
        self.status(order, 'EN_COURS')
        stale = order.revision
        self.owner_client.delete(f'/api/salons/proprietaire/equipe/{self.member.pk}/')
        order.refresh_from_db()
        self.assertIsNone(order.coiffeur_id)
        self.assertEqual(order.statut, 'EN_COURS')
        self.assertEqual(order.revision, stale + 1)
        self.assertEqual(self.owner_client.patch(f'/api/commandes/proprietaire/{order.pk}/', {'statut': 'TERMINEE', 'revision': stale}, format='json').status_code, 409)
        self.assertEqual(self.guest.get(f'/api/commandes/client/{order.pk}/').json()['donnees']['statut'], 'EN_COURS')
