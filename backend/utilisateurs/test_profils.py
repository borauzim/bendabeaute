import io
import json
import tempfile
from datetime import timedelta
from pathlib import Path
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from .models import Utilisateur


class ProfilProprietaireTests(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        settings_override = override_settings(MEDIA_ROOT=self.media.name)
        settings_override.enable()
        self.addCleanup(settings_override.disable)
        self.user = Utilisateur.objects.create_user('owner@example.fr', role='PROPRIETAIRE')
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.force_login(self.user, backend='utilisateurs.authentication.PasswordlessBackend')
        self.security()

    def security(self):
        response = self.client.get('/api/auth/configuration/')
        self.client.credentials(HTTP_X_CSRFTOKEN=response.json()['donnees']['csrf_token'])

    def photo(self):
        buffer = io.BytesIO()
        Image.new('RGB', (32, 32), 'orange').save(buffer, format='PNG')
        return SimpleUploadedFile('portrait.png', buffer.getvalue(), content_type='image/png')

    def payload(self, **changes):
        values = {'nom': 'Mapendo', 'post_nom': 'Borauzima', 'prenom': 'Amina',
                  'date_naissance': '1998-05-12',
                  'telephones': json.dumps(['+243 812 345 678', '+33 6 12 34 56 78']),
                  'photo': self.photo()}
        values.update(changes)
        return values

    def post(self, values):
        return self.client.post('/api/auth/profil/', values, format='multipart')

    def test_owner_role_immediately_requires_profile_and_survives_reload(self):
        self.user.role = ''
        Utilisateur.objects.filter(pk=self.user.pk).update(role='')
        response = self.client.post('/api/auth/role/', {'role': 'PROPRIETAIRE'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['donnees']['profil_requis'])
        self.assertFalse(response.json()['donnees']['choix_role_requis'])
        self.assertEqual(response.json()['donnees']['redirection'], '/')
        self.assertTrue(self.client.get('/api/auth/moi/').json()['donnees']['profil_requis'])
        self.assertRedirects(self.client.get('/proprietaire/'), '/', fetch_redirect_response=False)

    def test_multipart_profile_with_multiple_phones_and_private_photo(self):
        response = self.post(self.payload())
        self.assertEqual(response.status_code, 200, response.data)
        data = response.json()['donnees']
        self.assertFalse(data['profil_requis'])
        self.assertEqual(data['redirection'], '/proprietaire/configuration/')
        self.assertTrue(data['salon_requis'])
        self.user.refresh_from_db()
        self.assertTrue(self.user.profil_complet)
        self.assertEqual(self.user.nom, 'Mapendo')
        self.assertEqual(self.user.post_nom, 'Borauzima')
        self.assertEqual(self.user.prenom, 'Amina')
        self.assertEqual(str(self.user.date_naissance), '1998-05-12')
        self.assertEqual(self.user.telephones, ['+243812345678', '+33612345678'])
        self.assertEqual(self.user.telephone, '+243812345678')
        self.assertTrue(Path(self.user.photo.path).is_file())
        self.assertEqual(data['utilisateur']['photo_url'], '/api/auth/profil/photo/')
        self.assertNotIn('photo', data['utilisateur'])
        photo = self.client.get('/api/auth/profil/photo/')
        self.assertEqual(photo.status_code, 200)
        self.assertEqual(photo['Content-Type'], 'image/png')
        self.assertIn('no-store', photo['Cache-Control'])
        photo.close()
        page = self.client.get('/proprietaire/')
        self.assertRedirects(page, '/proprietaire/configuration/', fetch_redirect_response=False)
        self.assertEqual(self.client.get('/proprietaire/configuration/').status_code, 200)
        self.assertFalse(self.client.get('/api/auth/moi/').json()['donnees']['profil_requis'])

    def test_profile_photo_is_required_and_fake_images_rejected(self):
        values = self.payload()
        del values['photo']
        self.assertEqual(self.post(values).status_code, 400)
        bad = SimpleUploadedFile('fake.png', b'not an image', content_type='image/png')
        self.assertEqual(self.post(self.payload(photo=bad)).status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.profil_complet)
        self.assertFalse(self.user.photo)

    def test_photo_size_and_formats_are_checked_before_saving(self):
        photo = self.photo()
        oversized = SimpleUploadedFile('large.png', photo.read() + b'0' * (5 * 1024 * 1024), content_type='image/png')
        self.assertEqual(self.post(self.payload(photo=oversized)).status_code, 400)
        buffer = io.BytesIO()
        Image.new('RGB', (32, 32)).save(buffer, format='GIF')
        unsupported = SimpleUploadedFile('portrait.gif', buffer.getvalue(), content_type='image/gif')
        self.assertEqual(self.post(self.payload(photo=unsupported)).status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.photo)
        self.assertFalse(list(Path(self.media.name).rglob('*')))

    def test_names_and_birth_date_are_required_and_future_date_rejected(self):
        for field in ['nom', 'post_nom', 'prenom', 'date_naissance']:
            with self.subTest(field=field):
                values = self.payload()
                del values[field]
                self.assertEqual(self.post(values).status_code, 400)
        future = str(timezone.localdate() + timedelta(days=1))
        self.assertEqual(self.post(self.payload(date_naissance=future)).status_code, 400)
        self.assertEqual(self.post(self.payload(nom='   ')).status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.nom, '')

    def test_phone_validation_rejects_empty_duplicate_and_invalid_lists(self):
        for numbers in [[], ['12'], ['+243812345678', '+243 812 345 678'], ['abcdefghi'],
                        [123456789], '123456789', ['123456789'] * 11]:
            with self.subTest(numbers=numbers):
                self.assertEqual(self.post(self.payload(telephones=json.dumps(numbers))).status_code, 400)
        self.assertEqual(self.post(self.payload(telephones='not json')).status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.telephones, [])

    def test_single_phone_is_supported_and_existing_photo_is_retained(self):
        self.assertEqual(self.post(self.payload(telephones=json.dumps(['+243812345678']))).status_code, 200)
        self.user.refresh_from_db()
        path = self.user.photo.name
        values = self.payload(prenom='Jean')
        del values['photo']
        self.assertEqual(self.post(values).status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.photo.name, path)
        self.assertEqual(self.user.prenom, 'Jean')

    def test_profile_endpoint_requires_owner_and_csrf(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.post('/api/auth/profil/', {}, format='json').status_code, 403)
        self.assertEqual(anonymous.get('/api/auth/profil/photo/').status_code, 403)
        self.client.credentials()
        self.assertEqual(self.post(self.payload()).status_code, 403)
        coiffeur = Utilisateur.objects.create_user('hair@example.fr', role='COIFFEUR')
        self.client.force_login(coiffeur, backend='utilisateurs.authentication.PasswordlessBackend')
        self.security()
        self.assertEqual(self.post(self.payload()).status_code, 403)
        self.assertEqual(self.client.get('/api/auth/profil/photo/').status_code, 404)

    def test_payload_cannot_change_email_role_or_another_account(self):
        other = Utilisateur.objects.create_user('other@example.fr', role='PROPRIETAIRE')
        values = self.payload(email='evil@example.fr', role='COIFFEUR', id=str(other.pk))
        self.assertEqual(self.post(values).status_code, 200)
        self.user.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(self.user.email, 'owner@example.fr')
        self.assertEqual(self.user.role, 'PROPRIETAIRE')
        self.assertEqual(other.nom, '')
        self.client.force_login(other, backend='utilisateurs.authentication.PasswordlessBackend')
        self.assertEqual(self.client.get('/api/auth/profil/photo/').status_code, 404)
