import io
import tempfile
from decimal import Decimal
from django.test import TestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient
from utilisateurs.models import Utilisateur
from services.models import Coiffure, PrestationSalon
from .models import Salon, MembreSalon


class GestionTests(TestCase):
    def setUp(self):
        self.owner = Utilisateur.objects.create_user('gestion@example.fr', role='PROPRIETAIRE', nom='Owner', prenom='Amina', post_nom='Test', date_naissance='1990-01-01', telephones=['+243812345678'], photo='profils/test.png')
        self.other = Utilisateur.objects.create_user('other@example.fr', role='PROPRIETAIRE')
        self.hair = Utilisateur.objects.create_user('hair@example.fr', role='COIFFEUR')
        self.salon = Salon.objects.create(proprietaire=self.owner, nom='Prestige', slug='prestige')
        self.other_salon = Salon.objects.create(proprietaire=self.other, nom='Autre', slug='autre')
        self.service = PrestationSalon.objects.create(salon=self.salon, coiffure=Coiffure.objects.first())
        self.foreign = PrestationSalon.objects.create(salon=self.other_salon, coiffure=Coiffure.objects.last(), prix='12')
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.force_login(self.owner, backend='utilisateurs.authentication.PasswordlessBackend')
        csrf = self.client.get('/api/auth/configuration/').json()['donnees']['csrf_token']
        self.client.credentials(HTTP_X_CSRFTOKEN=csrf)

    def test_metadata_and_page_render(self):
        response = self.client.get('/api/salons/proprietaire/')
        self.assertEqual(response.json()['donnees']['nom'], 'Prestige')
        page = self.client.get('/proprietaire/')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Coiffures et tarifs')
        self.assertContains(page, 'expense-form')
        self.assertContains(page, 'data-currency="USD"')
        self.assertContains(page, 'Format d’impression')
        self.assertNotContains(page, 'OWNER_QR_FRAGMENT')

    def test_rate_is_positive_decimal_and_does_not_modify_prices(self):
        self.assertEqual(self.client.patch('/api/salons/proprietaire/', {'taux_usd_cdf': '2500.1234'}, format='json').status_code, 200)
        self.salon.refresh_from_db(); self.service.refresh_from_db()
        self.assertEqual(self.salon.taux_usd_cdf, Decimal('2500.1234'))
        self.assertIsNotNone(self.salon.taux_modifie_le)
        self.assertIsNone(self.service.prix)
        for value in ['0', '-1', '1.00001', None]:
            self.assertEqual(self.client.patch('/api/salons/proprietaire/', {'taux_usd_cdf': value}, format='json').status_code, 400)

    def test_tarifs_bulk_preserve_actual_currency_and_can_be_cleared(self):
        url = '/api/salons/proprietaire/catalogue/'
        response = self.client.patch(url, {'prestations': [{'id': self.service.pk, 'prix': '10.50', 'devise_prix': 'USD'}]}, format='json')
        self.assertEqual(response.status_code, 200)
        data = response.json()['donnees']['prestations'][0]
        self.assertEqual(data['prix'], '10.50')
        self.assertEqual(data['devise_prix'], 'USD')
        public = APIClient().get('/api/salons/prestige/').json()['donnees']['prestations'][0]
        self.assertEqual(public['devise_prix'], 'USD')
        self.assertEqual(self.client.patch(url, {'prestations': [{'id': self.service.pk, 'prix': None, 'devise_prix': 'CDF'}]}, format='json').status_code, 200)
        self.service.refresh_from_db(); self.assertIsNone(self.service.prix)

    def test_foreign_and_duplicate_prices_are_rejected_atomically(self):
        url = '/api/salons/proprietaire/catalogue/'
        first = {'id': self.service.pk, 'prix': '10', 'devise_prix': 'USD'}
        foreign = {'id': self.foreign.pk, 'prix': '11', 'devise_prix': 'USD'}
        for items in [[first, foreign], [first, first]]:
            self.assertEqual(self.client.patch(url, {'prestations': items}, format='json').status_code, 400)
            self.service.refresh_from_db(); self.assertIsNone(self.service.prix)

    def test_prices_validate_negative_and_zero(self):
        url = '/api/salons/proprietaire/catalogue/'
        for value, status in [('-1', 400), ('1.001', 400), ('0', 200)]:
            self.assertEqual(self.client.patch(url, {'prestations': [{'id': self.service.pk, 'prix': value, 'devise_prix': 'CDF'}]}, format='json').status_code, status)

    def test_salon_settings_validate_and_update(self):
        response = self.client.patch('/api/salons/proprietaire/', {'nom': 'Nouveau nom', 'telephone': '+243812345678', 'horaires': {'lundi': '08:00 – 18:00', 'dimanche': 'Fermé'}}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.salon.refresh_from_db(); self.assertEqual(self.salon.nom, 'Nouveau nom')
        self.assertEqual(self.salon.horaires['dimanche'], 'Fermé')
        for hours in [{'jour_inconnu': 'Ouvert'}, {'lundi': 5}, []]:
            self.assertEqual(self.client.patch('/api/salons/proprietaire/', {'horaires': hours}, format='json').status_code, 400)

    def test_remove_member_is_scoped_and_deletes_membership(self):
        member = MembreSalon.objects.create(salon=self.salon, coiffeur=self.hair)
        self.assertEqual(self.client.delete(f'/api/salons/proprietaire/equipe/{member.pk}/').status_code, 200)
        self.assertFalse(MembreSalon.objects.filter(pk=member.pk).exists())
        self.assertTrue(Utilisateur.objects.filter(pk=self.hair.pk).exists())
        foreign = MembreSalon.objects.create(salon=self.other_salon, coiffeur=self.hair)
        self.assertEqual(self.client.delete(f'/api/salons/proprietaire/equipe/{foreign.pk}/').status_code, 404)

    def test_owner_logo_upload(self):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            data = io.BytesIO(); Image.new('RGB', (32, 32), 'orange').save(data, format='PNG')
            upload = SimpleUploadedFile('new.png', data.getvalue(), content_type='image/png')
            response = self.client.post('/api/salons/proprietaire/logo/', {'logo': upload}, format='multipart')
            self.assertEqual(response.status_code, 200, response.data)
            self.salon.refresh_from_db(); self.assertTrue(self.salon.logo.storage.exists(self.salon.logo.name))

    def test_anonymous_and_wrong_role_cannot_manage_salon(self):
        for url in ['/api/salons/proprietaire/', '/api/salons/proprietaire/catalogue/']:
            self.assertEqual(APIClient().get(url).status_code, 403)
        self.client.force_login(self.hair, backend='utilisateurs.authentication.PasswordlessBackend')
        self.assertEqual(self.client.get('/api/salons/proprietaire/').status_code, 403)
