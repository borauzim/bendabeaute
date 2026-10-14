"""Tests des verrouillages réels. Exécuter avec config.settings sur PostgreSQL."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest import skipUnless
from django.db import close_old_connections, connection
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import OTPChallenge, Utilisateur
from .security import consume_quota, digest

@skipUnless(connection.vendor == 'postgresql', 'Verrouillages à vérifier sur PostgreSQL, SQLite ne les reproduit pas.')
class PostgreSQLConcurrencyTests(TransactionTestCase):
    def test_same_otp_cannot_be_used_twice_in_parallel(self):
        challenge = OTPChallenge(email='parallel@example.fr', expire_le=timezone.now() + timedelta(minutes=5))
        challenge.code_hash = digest(f'{challenge.id}:123456', 'otp-code')
        challenge.save()

        def verify(_):
            close_old_connections()
            try:
                client = APIClient()
                return client.post('/api/auth/otp/verifier/', {'challenge_id': str(challenge.id), 'code': '123456'}, format='json').status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(verify, range(2)))
        self.assertEqual(sorted(statuses), [200, 400])
        self.assertEqual(Utilisateur.objects.count(), 1)

    def test_atomic_quota_under_parallel_requests(self):
        def attempt(_):
            close_old_connections()
            try:
                return consume_quota([('parallel-ip', 1, 0)])
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, range(2)))
        self.assertEqual(sorted(results), [False, True])
