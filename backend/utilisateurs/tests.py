import re
import uuid
from datetime import timedelta
from unittest.mock import patch
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import AuthQuota, OTPChallenge, Utilisateur
from .security import consume_quota

class AuthTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.security()

    def security(self):
        response = self.client.get('/api/auth/configuration/')
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_X_CSRFTOKEN=response.json()['donnees']['csrf_token'])
        return response.json()['donnees']

    def post(self, path, data):
        return self.client.post('/api/auth/' + path + '/', data, format='json')

    def request_code(self, email='alice@example.fr'):
        response = self.post('otp/demander', {'email': email})
        self.assertEqual(response.status_code, 200)
        code = re.search(r'connexion : ([0-9]{6})\n', mail.outbox[-1].body).group(1)
        return response.json()['donnees']['challenge_id'], code

    def connect(self):
        challenge, code = self.request_code()
        response = self.post('otp/verifier', {'challenge_id': challenge, 'code': code})
        self.assertEqual(response.status_code, 200)
        self.security()
        return response

    def test_otp_complete_flow_single_use_and_permanent_role(self):
        challenge, code = self.request_code('ALICE@example.fr')
        row = OTPChallenge.objects.get(pk=challenge)
        self.assertNotEqual(row.code_hash, code)
        self.assertEqual(len(row.code_hash), 64)
        response = self.post('otp/verifier', {'challenge_id': challenge, 'code': code})
        self.assertTrue(response.json()['donnees']['choix_role_requis'])
        user = Utilisateur.objects.get(email='alice@example.fr')
        self.assertFalse(user.has_usable_password())
        self.assertIsNotNone(user.last_login)
        self.security()
        self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 400)
        result = self.post('role', {'role': 'PROPRIETAIRE'})
        self.assertEqual(result.json()['donnees']['redirection'], '/')
        self.assertTrue(result.json()['donnees']['profil_requis'])
        self.assertEqual(self.post('role', {'role': 'COIFFEUR'}).status_code, 409)
        self.assertEqual(self.post('role', {'role': 'CLIENT'}).status_code, 400)
        self.assertEqual(self.post('role', {'role': 'PROPRIETAIRE'}).status_code, 200)

    def test_expired_code_rejected(self):
        challenge, code = self.request_code()
        OTPChallenge.objects.filter(pk=challenge).update(expire_le=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 400)
        self.assertFalse(Utilisateur.objects.exists())

    @override_settings(OTP_TTL_SECONDS=900)
    def test_code_stays_valid_until_fifteen_minutes(self):
        challenge, code = self.request_code()
        row = OTPChallenge.objects.get(pk=challenge)
        self.assertAlmostEqual((row.expire_le - row.date_creation).total_seconds(), 900, delta=1)
        self.assertIn('15 minutes', mail.outbox[-1].body)
        at_fourteen_minutes = row.expire_le - timedelta(minutes=1)
        with patch('utilisateurs.views.timezone.now', return_value=at_fourteen_minutes):
            self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 200)

    @override_settings(OTP_TTL_SECONDS=900)
    def test_code_expires_at_fifteen_minutes(self):
        challenge, code = self.request_code()
        row = OTPChallenge.objects.get(pk=challenge)
        with patch('utilisateurs.views.timezone.now', return_value=row.expire_le):
            self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 400)
        self.assertFalse(Utilisateur.objects.exists())

    def test_attempt_limit_persists_after_errors(self):
        challenge, code = self.request_code()
        wrong = '999999' if code != '999999' else '000000'
        for _ in range(5):
            self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': wrong}).status_code, 400)
        self.assertEqual(OTPChallenge.objects.get(pk=challenge).tentatives, 5)
        self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 400)

    def test_request_cooldown_and_hourly_email_limit(self):
        self.request_code()
        self.assertEqual(self.post('otp/demander', {'email': 'alice@example.fr'}).status_code, 429)
        for _ in range(4):
            AuthQuota.objects.update(derniere_demande=timezone.now() - timedelta(seconds=61))
            self.request_code()
        AuthQuota.objects.update(derniere_demande=timezone.now() - timedelta(seconds=61))
        self.assertEqual(self.post('otp/demander', {'email': 'alice@example.fr'}).status_code, 429)

    def test_quota_rejection_does_not_consume_other_counter(self):
        self.assertTrue(consume_quota([('a', 10, 0), ('b', 1, 0)]))
        self.assertFalse(consume_quota([('a', 10, 0), ('b', 1, 0)]))
        self.assertEqual(list(AuthQuota.objects.values_list('compteur', flat=True)), [1, 1])

    @override_settings(OTP_IP_HOURLY_LIMIT=2)
    def test_ip_limit_across_distinct_emails(self):
        self.request_code('a@example.fr')
        self.request_code('b@example.fr')
        self.assertEqual(self.post('otp/demander', {'email': 'c@example.fr'}).status_code, 429)

    def test_new_code_invalidates_old_code(self):
        previous, code = self.request_code()
        AuthQuota.objects.update(derniere_demande=timezone.now() - timedelta(seconds=61))
        self.request_code()
        self.assertEqual(self.post('otp/verifier', {'challenge_id': previous, 'code': code}).status_code, 400)

    @patch('utilisateurs.views.secrets.randbelow', return_value=7)
    def test_leading_zero_code(self, random_mock):
        challenge, code = self.request_code()
        self.assertEqual(code, '000007')
        random_mock.assert_called_once_with(1_000_000)
        self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 200)

    @patch('utilisateurs.views.envoyer_code_connexion', side_effect=RuntimeError('SMTP indisponible'))
    def test_email_failure_invalidates_challenge(self, send_mock):
        self.assertEqual(self.post('otp/demander', {'email': 'a@example.fr'}).status_code, 503)
        self.assertIsNotNone(OTPChallenge.objects.get().utilise_le)

    def test_inactive_user_cannot_login(self):
        Utilisateur.objects.create_user('alice@example.fr', is_active=False)
        challenge, code = self.request_code()
        self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 403)

    def test_csrf_required_even_for_anonymous_login(self):
        other = APIClient(enforce_csrf_checks=True)
        for path, data in [('otp/demander', {'email': 'a@example.fr'}), ('otp/verifier', {}), ('google', {})]:
            self.assertEqual(other.post('/api/auth/' + path + '/', data, format='json').status_code, 403)
        self.assertFalse(OTPChallenge.objects.exists())

    def test_validation_and_private_permissions(self):
        self.assertEqual(self.post('otp/demander', {'email': 'incorrect'}).status_code, 400)
        self.assertEqual(self.post('otp/verifier', {'challenge_id': str(uuid.uuid4()), 'code': '12345'}).status_code, 400)
        self.assertEqual(self.post('otp/verifier', {'challenge_id': str(uuid.uuid4()), 'code': '123456'}).status_code, 400)
        self.assertEqual(self.client.get('/api/auth/moi/').status_code, 403)
        self.assertEqual(self.post('role', {'role': 'COIFFEUR'}).status_code, 403)

    @override_settings(OTP_REQUEST_COOLDOWN=90)
    def test_resend_delay_is_supplied_by_server(self):
        config = self.security()
        self.assertEqual(config['otp_code_length'], 6)
        self.assertEqual(config['otp_resend_delay'], 90)
        response = self.post('otp/demander', {'email': 'alice@example.fr'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['donnees']['renvoi_dans'], 90)
        self.assertEqual(self.post('otp/demander', {'email': 'alice@example.fr'}).status_code, 429)

    @patch('utilisateurs.views.secrets.randbelow', side_effect=[123456, 654321])
    def test_resend_emails_new_code_and_only_latest_can_login(self, random_mock):
        previous, old_code = self.request_code()
        AuthQuota.objects.update(derniere_demande=timezone.now() - timedelta(seconds=61))
        latest, new_code = self.request_code()
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[-1].to, ['alice@example.fr'])
        self.assertNotEqual(previous, latest)
        self.assertNotEqual(old_code, new_code)
        self.assertEqual(self.post('otp/verifier', {'challenge_id': previous, 'code': old_code}).status_code, 400)
        self.assertEqual(self.post('otp/verifier', {'challenge_id': latest, 'code': old_code}).status_code, 400)
        self.assertEqual(self.post('otp/verifier', {'challenge_id': latest, 'code': new_code}).status_code, 200)

    def test_only_six_ascii_digits_are_accepted(self):
        challenge, code = self.request_code()
        for invalid in ['1234', '12345', '1234567', 'abcdef', '??????', '12345\n', ' ' + code, code + ' ']:
            with self.subTest(code=invalid):
                self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': invalid}).status_code, 400)
        self.assertEqual(OTPChallenge.objects.get(pk=challenge).tentatives, 0)
        self.assertFalse(Utilisateur.objects.exists())
        self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 200)

    @patch('utilisateurs.views.secrets.randbelow', return_value=999999)
    def test_maximum_six_digit_code(self, random_mock):
        challenge, code = self.request_code()
        self.assertEqual(code, '999999')
        self.assertEqual(self.post('otp/verifier', {'challenge_id': challenge, 'code': code}).status_code, 200)

    def test_private_cache_control_and_logout(self):
        self.connect()
        response = self.client.get('/api/auth/moi/')
        self.assertEqual(response['Cache-Control'], 'no-store, private')
        self.assertNotIn('password', response.json()['donnees']['utilisateur'])
        self.assertEqual(self.post('deconnexion', {}).status_code, 200)
        self.assertEqual(self.client.get('/api/auth/moi/').status_code, 403)

    def test_second_login_keeps_role(self):
        self.connect()
        self.post('role', {'role': 'COIFFEUR'})
        self.post('deconnexion', {})
        self.security()
        AuthQuota.objects.update(derniere_demande=timezone.now() - timedelta(seconds=61))
        challenge, code = self.request_code()
        response = self.post('otp/verifier', {'challenge_id': challenge, 'code': code})
        self.assertFalse(response.json()['donnees']['choix_role_requis'])
        self.assertTrue(response.json()['donnees']['profil_requis'])
        self.assertEqual(response.json()['donnees']['redirection'], '/')

    @override_settings(GOOGLE_CLIENT_ID='')
    def test_google_unconfigured(self):
        self.assertEqual(self.post('google', {}).status_code, 503)

    @override_settings(GOOGLE_CLIENT_ID='client-test')
    @patch('utilisateurs.views.id_token.verify_oauth2_token')
    def test_google_token_nonce_and_subject(self, verifier):
        nonce = self.security()['google_nonce']
        claims = {'sub': 'identite-test', 'email': 'alice@gmail.com', 'email_verified': True,
                  'iss': 'https://accounts.google.com', 'nonce': nonce}
        verifier.return_value = {**claims, 'nonce': 'incorrect'}
        self.assertEqual(self.post('google', {'credential': 'jeton-test'}).status_code, 400)
        verifier.return_value = claims
        self.assertEqual(self.post('google', {'credential': 'jeton-test'}).status_code, 200)
        verifier.assert_called_with('jeton-test', verifier.call_args.args[1], 'client-test')
        self.assertEqual(Utilisateur.objects.get().google_sub, 'identite-test')
        self.security()
        self.assertEqual(self.post('google', {'credential': 'jeton-test'}).status_code, 400)

    @override_settings(GOOGLE_CLIENT_ID='client-test')
    @patch('utilisateurs.views.id_token.verify_oauth2_token', side_effect=ValueError('signature invalide'))
    def test_google_invalid_signature(self, verifier):
        self.assertEqual(self.post('google', {'credential': 'faux'}).status_code, 400)
        self.assertFalse(Utilisateur.objects.exists())

    @override_settings(GOOGLE_CLIENT_ID='client-test')
    @patch('utilisateurs.views.id_token.verify_oauth2_token')
    def test_google_third_party_email_requires_otp(self, verifier):
        verifier.return_value = {'sub': 'identite-test', 'email': 'alice@example.fr', 'email_verified': True,
                                'iss': 'https://accounts.google.com', 'nonce': self.security()['google_nonce']}
        self.assertEqual(self.post('google', {'credential': 'jeton-test'}).status_code, 400)
        self.assertFalse(Utilisateur.objects.exists())

class UtilisateurModelTests(TestCase):
    def test_normalized_unique_email_and_no_password(self):
        user = Utilisateur.objects.create_user('ALICE@EXAMPLE.FR')
        self.assertEqual(user.email, 'alice@example.fr')
        self.assertFalse(user.has_usable_password())
        with self.assertRaises(ValueError):
            Utilisateur.objects.create_user('a@example.fr', password='interdit')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Utilisateur.objects.bulk_create([Utilisateur(email='ALICE@EXAMPLE.FR')])

    def test_client_role_rejected_by_database(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Utilisateur.objects.bulk_create([Utilisateur(email='c@example.fr', role='CLIENT')])

    def test_role_immutable_on_save(self):
        user = Utilisateur.objects.create_user('p@example.fr', role='PROPRIETAIRE')
        user.role = 'COIFFEUR'
        with self.assertRaises(ValidationError):
            user.save()
