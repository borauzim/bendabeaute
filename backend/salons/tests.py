from datetime import timedelta
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone
from utilisateurs.models import Utilisateur
from .models import Salon, MembreSalon
from .invitations import creer_invitation, accepter_invitation

class SalonTests(TestCase):
    def setUp(self):
        self.owner = Utilisateur.objects.create_user('owner@example.fr', role='PROPRIETAIRE')
        self.hairdresser = Utilisateur.objects.create_user('coiffeur@example.fr', role='COIFFEUR')
        self.salon = Salon.objects.create(proprietaire=self.owner, nom='Beauty Star', slug='beauty-star')

    def invitation(self):
        return creer_invitation(proprietaire=self.owner, salon=self.salon, email=self.hairdresser.email)

    def test_public_salon_without_client_account(self):
        self.assertEqual(self.client.get('/salon/beauty-star').status_code, 200)
        response = self.client.get('/api/salons/beauty-star/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['donnees']['url'], '/salon/beauty-star')
        self.assertNotIn('proprietaire', response.json()['donnees'])
        self.salon.actif = False
        self.salon.save()
        self.assertEqual(self.client.get('/salon/beauty-star').status_code, 404)
        self.assertEqual(self.client.get('/api/salons/beauty-star/').status_code, 404)

    def test_salon_requires_owner(self):
        with self.assertRaises(ValidationError):
            Salon.objects.create(proprietaire=self.hairdresser, nom='Interdit', slug='interdit')

    def test_invitation_secure_single_use(self):
        invitation, token = self.invitation()
        self.assertNotEqual(invitation.token_hash, token)
        member = accepter_invitation(coiffeur=self.hairdresser, token=token)
        self.assertEqual(member.salon, self.salon)
        with self.assertRaises(ValidationError):
            accepter_invitation(coiffeur=self.hairdresser, token=token)
        self.assertEqual(MembreSalon.objects.count(), 1)

    def test_invitation_not_arbitrary_salon_id(self):
        with self.assertRaises(ValidationError):
            accepter_invitation(coiffeur=self.hairdresser, token=str(self.salon.pk))

    def test_invitation_bound_to_email_and_expiry(self):
        invitation, token = self.invitation()
        other = Utilisateur.objects.create_user('other@example.fr', role='COIFFEUR')
        with self.assertRaises(ValidationError):
            accepter_invitation(coiffeur=other, token=token)
        invitation.expire_le = timezone.now() - timedelta(seconds=1)
        invitation.save()
        with self.assertRaises(ValidationError):
            accepter_invitation(coiffeur=self.hairdresser, token=token)

    def test_other_owner_cannot_invite(self):
        other = Utilisateur.objects.create_user('other@example.fr', role='PROPRIETAIRE')
        with self.assertRaises(PermissionDenied):
            creer_invitation(proprietaire=other, salon=self.salon, email='c@example.fr')

    def test_owner_cannot_accept_hairdresser_invitation(self):
        invitation, token = self.invitation()
        with self.assertRaises(PermissionDenied):
            accepter_invitation(coiffeur=self.owner, token=token)

    def test_private_spaces_guarded_server_side(self):
        self.assertRedirects(self.client.get('/proprietaire/'), '/', fetch_redirect_response=False)
        self.client.force_login(self.hairdresser, backend='utilisateurs.authentication.PasswordlessBackend')
        self.assertRedirects(self.client.get('/proprietaire/'), '/coiffeur/', fetch_redirect_response=False)
        self.assertRedirects(self.client.get('/coiffeur/'), '/', fetch_redirect_response=False)
        self.hairdresser.nom = 'Kasongo'
        self.hairdresser.post_nom = 'Mbuyi'
        self.hairdresser.prenom = 'Jean'
        self.hairdresser.date_naissance = '1998-05-12'
        self.hairdresser.telephones = ['+243812345679']
        self.hairdresser.photo = 'profils/hair.png'
        self.hairdresser.save()
        self.assertEqual(self.client.get('/coiffeur/').status_code, 200)

    def test_pwa_resources_served(self):
        self.assertEqual(self.client.get('/manifest.json').status_code, 200)
        self.assertEqual(self.client.get('/service-worker.js').status_code, 200)
