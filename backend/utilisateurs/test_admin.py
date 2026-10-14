import re
from django.contrib.auth import authenticate
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from .models import Utilisateur


class AdministrateurTests(TestCase):
    def setUp(self):
        self.admin = Utilisateur.objects.create_superuser('admin@example.fr', 'Test-Admin-Password-937!')

    def test_create_superuser_has_permissions_and_password(self):
        self.assertTrue(self.admin.is_staff)
        self.assertTrue(self.admin.is_superuser)
        self.assertTrue(self.admin.is_active)
        self.assertTrue(self.admin.check_password('Test-Admin-Password-937!'))
        self.assertTrue(self.admin.has_perm('utilisateurs.change_utilisateur'))
        user = authenticate(username='admin@example.fr', password='Test-Admin-Password-937!')
        self.assertEqual(user, self.admin)
        self.assertIsNone(authenticate(username='admin@example.fr', password='wrong'))

    def test_createsuperuser_command_without_password_requires_password_setup(self):
        call_command('createsuperuser', email='new@example.fr', interactive=False, verbosity=0)
        user = Utilisateur.objects.get(email='new@example.fr')
        self.assertTrue(user.is_staff and user.is_superuser)
        self.assertFalse(user.has_usable_password())

    def test_invalid_superuser_flags_are_rejected(self):
        for field in ['is_staff', 'is_superuser', 'is_active']:
            with self.subTest(field=field), self.assertRaises(ValueError):
                Utilisateur.objects.create_superuser('bad@example.fr', 'password', **{field: False})

    def test_password_login_is_reserved_to_administrators(self):
        user = Utilisateur.objects.create_user('regular@example.fr')
        user.set_password('Test-Regular-Password-938!')
        user.save(update_fields=['password'])
        self.assertIsNone(authenticate(username=user.email, password='Test-Regular-Password-938!'))
        self.admin.is_active = False
        self.admin.save(update_fields=['is_active'])
        self.assertIsNone(authenticate(username=self.admin.email, password='Test-Admin-Password-937!'))

    def test_admin_login_and_user_list_are_available(self):
        client = APIClient(enforce_csrf_checks=True)
        login = client.get('/admin/login/')
        self.assertEqual(login.status_code, 200)
        token = client.cookies['csrftoken'].value
        response = client.post('/admin/login/', {'username': self.admin.email,
                               'password': 'Test-Admin-Password-937!',
                               'csrfmiddlewaretoken': token, 'next': '/admin/'})
        self.assertRedirects(response, '/admin/', fetch_redirect_response=False)
        self.assertEqual(client.get('/admin/').status_code, 200)
        self.assertEqual(client.get('/admin/utilisateurs/utilisateur/').status_code, 200)
        self.assertEqual(client.get('/api/auth/moi/').json()['donnees']['redirection'], '/admin/')

    def test_admin_cannot_login_with_otp_and_password_is_preserved(self):
        client = APIClient(enforce_csrf_checks=True)
        config = client.get('/api/auth/configuration/').json()['donnees']
        client.credentials(HTTP_X_CSRFTOKEN=config['csrf_token'])
        response = client.post('/api/auth/otp/demander/', {'email': self.admin.email}, format='json')
        code = re.search(r'connexion : ([0-9]{6})', mail.outbox[-1].body).group(1)
        response = client.post('/api/auth/otp/verifier/',
                               {'challenge_id': response.json()['donnees']['challenge_id'], 'code': code}, format='json')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()['erreur']['code'], 'compte_administrateur')
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('Test-Admin-Password-937!'))
        self.assertEqual(client.get('/api/auth/moi/').status_code, 403)
