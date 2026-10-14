from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
import io
import hashlib
from pathlib import Path
import tempfile
from unittest.mock import patch
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from utilisateurs.models import Utilisateur
from salons.models import Salon
from .logic import subscription_data, next_month, add_months
from .models import DemandePaiement
from .admin import confirm_payment
from .activation import activate_from_receipt
from .ocr import inspect_text


class AbonnementsTests(TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        config = override_settings(PRIVATE_PAYMENT_ROOT=directory.name)
        config.enable(); self.addCleanup(config.disable)
        self.owner = Utilisateur.objects.create_user('subscription-owner@example.fr', role='PROPRIETAIRE')
        self.other = Utilisateur.objects.create_user('subscription-other@example.fr', role='PROPRIETAIRE')
        self.admin = Utilisateur.objects.create_superuser('billing-admin@example.fr', 'A-real-admin-password')
        self.salon = Salon.objects.create(proprietaire=self.owner, nom='Essai', slug='essai')
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.force_login(self.owner, backend='utilisateurs.authentication.PasswordlessBackend')
        csrf = self.client.get('/api/auth/configuration/').json()['donnees']['csrf_token']
        self.client.credentials(HTTP_X_CSRFTOKEN=csrf)

    def proof(self, color='orange', size=(400, 600), format='PNG'):
        output = io.BytesIO(); Image.new('RGB', size, color).save(output, format=format)
        return SimpleUploadedFile('capture.' + format.lower(), output.getvalue(), content_type='image/' + format.lower())

    def upload(self, **values):
        return self.client.post('/api/abonnements/', {'offre': 'MENSUEL', 'operateur': 'AIRTEL', 'preuve': self.proof(), **values}, format='multipart')

    def legacy_payment(self, offer='MENSUEL', operator='AIRTEL', salon=None, color='orange'):
        # Ancien dépôt privé : fixture pour les accès et la confirmation manuelle.
        proof = self.proof(color)
        with Image.open(proof) as image:
            image = image.convert('RGB')
            digest = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()
        proof.seek(0)
        return DemandePaiement.objects.create(salon=salon or self.salon, offre=offer, operateur=operator,
            preuve=proof, preuve_hash=digest, montant_cdf=100000 if offer == 'ANNUEL' else 10000)

    def expire(self):
        self.salon.essai_debut = timezone.now() - timedelta(days=8)
        self.salon.save(update_fields=['essai_debut'])

    def valid_analysis(self, offer='MENSUEL'):
        amount = '100 000' if offer == 'ANNUEL' else '10 000'
        return inspect_text(f'OrangeMoney\nVous avez transfere {amount} CDF a MAPENDO FRANCIS 0893569641.\nNouveau solde : 200 CDF.\nRef: MP261005.1432.A37959\nDate: 05/10/2026\nHeure: 14:32:00', 'ORANGE', offer)

    def transfer_analysis(self, amount, suffix):
        return inspect_text(f'OrangeMoney\nVous avez transfere {amount} CDF a MAPENDO FRANCIS 0893569641.\nNouveau solde : 200 CDF.\nRef: MP261005.1432.{suffix}\nDate: 05/10/2026\nHeure: 14:32:00', 'ORANGE', 'MENSUEL')

    @patch('abonnements.views.read_receipt')
    def test_partial_transfers_add_up_and_activate_once(self, reader):
        self.expire()
        reader.return_value = self.transfer_analysis('4000', 'A40001')
        response = self.upload(operateur='ORANGE')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Decimal(response.json()['donnees']['reste_mensuel_cdf']), 6000)
        first = DemandePaiement.objects.get()
        self.assertEqual(first.statut, 'A_COMPLETER')
        self.salon.refresh_from_db()
        self.assertIsNone(self.salon.abonnement_jusqua)
        # La même image ou référence ne doit pas augmenter le crédit.
        self.assertEqual(self.upload(operateur='ORANGE').status_code, 200)
        self.assertEqual(self.upload(operateur='ORANGE', preuve=self.proof('blue')).status_code, 409)
        self.assertEqual(DemandePaiement.objects.count(), 1)
        reader.return_value = self.transfer_analysis('6000', 'A60002')
        response = self.upload(operateur='ORANGE', preuve=self.proof('blue'))
        self.assertEqual(response.status_code, 201)
        self.salon.refresh_from_db()
        end = self.salon.abonnement_jusqua
        self.assertTrue(subscription_data(self.salon)['actif'])
        self.assertEqual(Decimal(response.json()['donnees']['credit_cdf']), 0)
        second = DemandePaiement.objects.exclude(pk=first.pk).get()
        self.assertEqual(second.analyse['cumul_cdf'], '10000.0000')
        self.assertEqual(second.analyse['activation'], 'AUTOMATIQUE_OCR')
        first.refresh_from_db()
        self.assertEqual(first.statut, 'CONFIRME')
        self.assertIsNotNone(first.utilise_le)
        self.assertFalse(activate_from_receipt(first.pk))
        self.assertFalse(activate_from_receipt(second.pk))
        self.assertEqual(self.upload(operateur='ORANGE', preuve=self.proof('blue')).status_code, 200)
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, end)

    @patch('abonnements.views.read_receipt')
    def test_partial_credit_plus_large_transfer_activates_year(self, reader):
        reader.return_value = self.transfer_analysis('9000', 'A90001')
        self.upload(operateur='ORANGE')
        start = subscription_data(self.salon)['expire_le']
        reader.return_value = self.transfer_analysis('91000', 'A91002')
        response = self.upload(operateur='ORANGE', preuve=self.proof('blue'))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()['donnees']['paiements'][0]['offre'], 'ANNUEL')
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, add_months(start, 12))

    @patch('abonnements.views.read_receipt')
    def test_fractional_credits_are_added_without_rounding(self, reader):
        reader.return_value = self.transfer_analysis('0.5000', 'A00001')
        response = self.upload(operateur='ORANGE')
        self.assertEqual(Decimal(response.json()['donnees']['credit_cdf']), Decimal('0.5'))
        self.assertEqual(Decimal(response.json()['donnees']['reste_mensuel_cdf']), Decimal('9999.5'))
        reader.return_value = self.transfer_analysis('9999.5000', 'A99992')
        response = self.upload(operateur='ORANGE', preuve=self.proof('blue'))
        self.assertEqual(response.json()['donnees']['paiements'][0]['analyse']['cumul_cdf'], '10000.0000')
        self.assertEqual(response.json()['donnees']['paiements'][0]['statut'], 'CONFIRME')

    @patch('abonnements.views.read_receipt')
    def test_rejected_receipt_does_not_add_to_credit(self, reader):
        reader.return_value = self.transfer_analysis('3000', 'A30001')
        self.upload(operateur='ORANGE')
        reader.return_value = inspect_text('Photo sans transfert', 'ORANGE', 'MENSUEL')
        self.assertEqual(self.upload(operateur='ORANGE', preuve=self.proof('blue')).status_code, 422)
        data = self.client.get('/api/abonnements/').json()['donnees']
        self.assertEqual(Decimal(data['credit_cdf']), 3000)
        self.assertEqual(Decimal(data['reste_mensuel_cdf']), 7000)
        self.assertEqual(DemandePaiement.objects.count(), 1)

    @patch('abonnements.views.read_receipt')
    def test_credits_are_scoped_and_spent_credits_are_not_reused(self, reader):
        reader.return_value = self.transfer_analysis('5000', 'A50001')
        self.upload(operateur='ORANGE')
        other_salon = Salon.objects.create(proprietaire=self.other, nom='Other credits', slug='other-credits')
        self.client.force_authenticate(self.other)
        reader.return_value = self.transfer_analysis('5000', 'A50002')
        response = self.upload(operateur='ORANGE', preuve=self.proof('blue'))
        self.assertEqual(Decimal(response.json()['donnees']['credit_cdf']), 5000)
        other_salon.refresh_from_db()
        self.assertIsNone(other_salon.abonnement_jusqua)
        self.client.force_authenticate(self.owner)
        reader.return_value = self.transfer_analysis('5000', 'A50003')
        self.upload(operateur='ORANGE', preuve=self.proof('green'))
        reader.return_value = self.transfer_analysis('2000', 'A20004')
        response = self.upload(operateur='ORANGE', preuve=self.proof('purple'))
        self.assertEqual(Decimal(response.json()['donnees']['credit_cdf']), 2000)
        self.assertEqual(Decimal(response.json()['donnees']['reste_mensuel_cdf']), 8000)

    @patch('abonnements.views.read_receipt')
    def test_conforming_capture_activates_automatically_once(self, reader):
        self.expire()
        reader.return_value = self.valid_analysis()
        response = self.upload(operateur='ORANGE', statut='CONFIRME', montant_cdf=1)
        self.assertEqual(response.status_code, 201)
        payment = DemandePaiement.objects.get()
        self.assertEqual(payment.statut, 'CONFIRME')
        self.assertEqual(payment.analyse['activation'], 'AUTOMATIQUE_OCR')
        self.assertEqual(payment.montant_cdf, 10000)
        self.assertIsNone(payment.traite_par)
        self.salon.refresh_from_db()
        end = self.salon.abonnement_jusqua
        self.assertTrue(subscription_data(self.salon)['actif'])
        self.assertFalse(activate_from_receipt(payment.pk))
        self.assertFalse(confirm_payment(payment.pk, self.admin))
        self.assertEqual(self.upload(operateur='ORANGE').status_code, 200)
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, end)

    @patch('abonnements.views.read_receipt')
    def test_automatic_annual_activation_preserves_trial(self, reader):
        reader.return_value = self.valid_analysis('ANNUEL')
        start = subscription_data(self.salon)['expire_le']
        self.assertEqual(self.upload(operateur='ORANGE', offre='ANNUEL').status_code, 201)
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, add_months(start, 12))

    @patch('abonnements.views.read_receipt')
    def test_nonconforming_photo_is_rejected_without_blocking_retry(self, reader):
        for text in ['', 'Photo de vacances', 'Tasse a cafe', 'Portrait de personne', 'Animal : chat', 'OrangeMoney\nVous avez recu 10000 CDF de MAPENDO FRANCIS',
                     'OrangeMoney\nVous avez transfere 10 USD a MAPENDO FRANCIS']:
            reader.return_value = inspect_text(text, 'ORANGE', 'MENSUEL')
            response = self.upload(operateur='ORANGE')
            self.assertEqual(response.status_code, 422)
            self.assertIn('non conforme', response.json()['message'])
            self.assertFalse(DemandePaiement.objects.exists())
            self.assertFalse(list(Path(settings.PRIVATE_PAYMENT_ROOT).rglob('*')))
        reader.return_value = self.valid_analysis()
        self.assertEqual(self.upload(operateur='ORANGE').status_code, 201)

    @patch('abonnements.views.read_receipt')
    def test_wrong_details_and_foreign_format_do_not_activate(self, reader):
        base = self.valid_analysis()
        for changes in [{'statut': 'INCOMPLETE'}, {'format_capture': False}, {'statut': 'INCOHERENTE'}]:
            reader.return_value = {**base, **changes}
            self.assertEqual(self.upload(operateur='ORANGE').status_code, 422)
        self.salon.refresh_from_db()
        self.assertIsNone(self.salon.abonnement_jusqua)

    @patch('abonnements.views.read_receipt')
    def test_higher_payment_amount_determines_offer_and_retry_is_idempotent(self, reader):
        analysis = self.valid_analysis('ANNUEL')
        analysis['montant_cdf'] = '120000'
        analysis['montant'] = '120000'
        reader.return_value = analysis
        start = subscription_data(self.salon)['expire_le']
        self.assertEqual(self.upload(operateur='ORANGE', offre='MENSUEL').status_code, 201)
        payment = DemandePaiement.objects.get()
        self.assertEqual(payment.offre, 'ANNUEL')
        self.assertEqual(payment.analyse['montant_cdf'], '120000')
        self.assertEqual(self.upload(operateur='ORANGE', offre='MENSUEL').status_code, 200)
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, add_months(start, 12))

    @patch('abonnements.views.read_receipt')
    def test_partial_payment_uses_sent_amount_without_fees_or_balance(self, reader):
        text = 'OrangeMoney\nVous avez transfere 9000 CDF a MAPENDO FRANCIS 0893569641.\nNouveau solde : 120000 CDF\nFrais : 1000 CDF\nRef: MP261005.1432.A37959\nDate: 05/10/2026\nHeure: 14:32:00'
        reader.return_value = inspect_text(text, 'ORANGE', 'MENSUEL')
        response = self.upload(operateur='ORANGE')
        self.assertEqual(response.status_code, 201)
        payment = DemandePaiement.objects.get()
        self.assertEqual(payment.statut, 'A_COMPLETER')
        self.assertEqual(payment.montant_recu_cdf, 9000)
        data = response.json()['donnees']
        self.assertEqual(Decimal(data['credit_cdf']), 9000)
        self.assertEqual(Decimal(data['reste_mensuel_cdf']), 1000)

    @patch('abonnements.views.read_receipt')
    def test_usd_partial_payments_activate_at_five_dollars(self, reader):
        reader.return_value = self.transfer_analysis('2.00', 'A20001')
        reader.return_value.update(devise='USD', montant='2.00', montant_usd='2.00', montant_cdf=None)
        response = self.upload(operateur='ORANGE')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Decimal(response.json()['donnees']['credit_usd']), 2)
        self.assertEqual(Decimal(response.json()['donnees']['reste_mensuel_usd']), 3)
        first = DemandePaiement.objects.get()
        self.assertIsNone(first.montant_recu_cdf)
        self.assertEqual(first.montant_recu_usd, 2)
        self.assertEqual(first.devise, 'USD')
        reader.return_value = self.transfer_analysis('3.00', 'A30002')
        reader.return_value.update(devise='USD', montant='3.00', montant_usd='3.00', montant_cdf=None)
        response = self.upload(operateur='ORANGE', preuve=self.proof('blue'))
        self.assertEqual(response.json()['donnees']['paiements'][0]['statut'], 'CONFIRME')
        self.assertEqual(response.json()['donnees']['paiements'][0]['montant_tarif'], 5)
        self.assertEqual(Decimal(response.json()['donnees']['credit_usd']), 0)

    @patch('abonnements.views.read_receipt')
    def test_usd_fifty_dollars_activates_year(self, reader):
        analysis = self.transfer_analysis('50', 'A50001')
        analysis.update(devise='USD', montant='50', montant_usd='50', montant_cdf=None)
        reader.return_value = analysis
        start = subscription_data(self.salon)['expire_le']
        response = self.upload(operateur='ORANGE')
        self.assertEqual(response.json()['donnees']['paiements'][0]['offre'], 'ANNUEL')
        self.assertEqual(response.json()['donnees']['paiements'][0]['montant_tarif'], 50)
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, add_months(start, 12))

    @patch('abonnements.views.read_receipt')
    def test_usd_and_cdf_credits_are_not_combined(self, reader):
        reader.return_value = self.transfer_analysis('9000', 'A90001')
        self.upload(operateur='ORANGE')
        reader.return_value = self.transfer_analysis('1.00', 'A10002')
        reader.return_value.update(devise='USD', montant='1.00', montant_usd='1.00', montant_cdf=None)
        response = self.upload(operateur='ORANGE', preuve=self.proof('blue'))
        data = response.json()['donnees']
        self.assertEqual(Decimal(data['credit_usd']), 1)
        self.assertEqual(Decimal(data['credit_cdf']), 9000)
        self.assertEqual(Decimal(data['reste_mensuel_cdf']), 1000)
        self.assertEqual(Decimal(data['reste_mensuel_usd']), 4)
        self.salon.refresh_from_db()
        self.assertIsNone(self.salon.abonnement_jusqua)

    def test_exact_trial_duration_and_boundary(self):
        start = self.salon.essai_debut
        self.assertTrue(subscription_data(self.salon, start + timedelta(days=7) - timedelta(seconds=1))['actif'])
        data = subscription_data(self.salon, start + timedelta(days=7))
        self.assertFalse(data['actif'])
        self.assertEqual(data['statut'], 'EXPIRE')
        self.assertEqual(data['prix_mensuel_cdf'], 10000)
        self.assertEqual(data['jours_restants'], 0)

    def test_calendar_month_handles_end_of_month_and_leap_year(self):
        self.assertEqual(next_month(datetime(2028, 1, 31, tzinfo=dt_timezone.utc)).day, 29)
        self.assertEqual(next_month(datetime(2027, 1, 31, tzinfo=dt_timezone.utc)).day, 28)
        self.assertEqual(next_month(datetime(2027, 12, 15, tzinfo=dt_timezone.utc)).year, 2028)

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_owner_cannot_bypass_unavailable_analysis(self):
        self.expire()
        response = self.upload(montant_cdf=1, statut='CONFIRME', format_capture=True)
        self.assertEqual(response.status_code, 503)
        self.assertFalse(DemandePaiement.objects.exists())
        self.salon.refresh_from_db()
        self.assertFalse(subscription_data(self.salon)['actif'])

    def test_reference_without_image_cannot_request_activation(self):
        self.assertEqual(self.client.post('/api/abonnements/', {'reference': 'TRANS-12345', 'offre': 'MENSUEL', 'operateur': 'AIRTEL'}, format='multipart').status_code, 400)
        self.assertFalse(DemandePaiement.objects.exists())

    def test_admin_confirmation_extends_once_and_preserves_trial(self):
        payment = DemandePaiement.objects.create(salon=self.salon, reference='PAID-1')
        trial_end = subscription_data(self.salon)['essai_fin']
        self.assertTrue(confirm_payment(payment.pk, self.admin))
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, next_month(trial_end))
        self.assertFalse(confirm_payment(payment.pk, self.admin))
        payment.refresh_from_db()
        self.assertEqual(payment.traite_par, self.admin)
        second = DemandePaiement.objects.create(salon=self.salon, reference='PAID-2')
        self.assertTrue(confirm_payment(second.pk, self.admin))
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, next_month(next_month(trial_end)))

    def test_expired_payment_starts_from_confirmation(self):
        self.expire()
        payment = DemandePaiement.objects.create(salon=self.salon, reference='PAID-EXPIRED')
        before = timezone.now()
        self.assertTrue(confirm_payment(payment.pk, self.admin))
        self.salon.refresh_from_db()
        self.assertGreaterEqual(self.salon.abonnement_jusqua, next_month(before))
        self.assertTrue(subscription_data(self.salon)['actif'])

    def test_expiration_blocks_activity_but_keeps_read_access_and_renewal(self):
        self.expire()
        self.assertEqual(self.client.get('/api/finances/rapport/').status_code, 200)
        self.assertEqual(self.client.get('/api/salons/proprietaire/catalogue/').status_code, 200)
        self.assertEqual(self.client.post('/api/finances/categories/', {'nom': 'Nouvelle'}, format='json').status_code, 403)
        self.assertEqual(self.client.post('/api/finances/mouvements/', {}, format='json').status_code, 403)
        self.assertEqual(self.client.patch('/api/salons/proprietaire/catalogue/', {'prestations': []}, format='json').status_code, 403)
        self.assertEqual(self.client.get('/api/abonnements/').json()['donnees']['statut'], 'EXPIRE')
        self.assertEqual(self.client.patch('/api/salons/proprietaire/', {'taux_usd_cdf': 2500}, format='json').status_code, 200)

    def test_payment_scoping_and_roles(self):
        DemandePaiement.objects.create(salon=self.salon, reference='PRIVATE-1')
        foreign = Salon.objects.create(proprietaire=self.other, nom='Other', slug='billing-other')
        self.client.force_authenticate(self.other)
        data = self.client.get('/api/abonnements/').json()['donnees']
        self.assertEqual(data['paiements'], [])
        self.client.force_authenticate(None); self.client.logout()
        self.assertEqual(self.client.get('/api/abonnements/').status_code, 403)

    def test_tariffs_and_operator_numbers_are_fixed_server_side(self):
        data = self.client.get('/api/abonnements/').json()['donnees']
        self.assertEqual([(row['montant_cdf'], row['mois']) for row in data['offres']], [(10000, 1), (100000, 12)])
        self.assertEqual([row['numero'] for row in data['operateurs']], ['0980519886', '0893569641', '0819863993'])
        self.assertEqual(data['beneficiaire'], 'MAPENDO FRANCIS')

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_unavailable_ocr_rejects_upload_without_saving(self):
        response = self.upload(offre='ANNUEL', operateur='ORANGE')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['erreur']['code'], 'analyse_indisponible')
        self.assertFalse(DemandePaiement.objects.exists())
        self.salon.refresh_from_db(); self.assertIsNone(self.salon.abonnement_jusqua)

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_private_image_permissions_and_no_store(self):
        payment = self.legacy_payment()
        url = f'/api/abonnements/{payment.pk}/preuve/'
        image = self.client.get(url)
        self.assertEqual(image.status_code, 200); self.assertEqual(image['Content-Type'], 'image/png')
        self.assertIn('no-store', image['Cache-Control']); image.close()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_authenticate(self.admin)
        image = self.client.get(url); self.assertEqual(image.status_code, 200); image.close()
        self.assertEqual(APIClient().get(url).status_code, 403)

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_same_image_cannot_be_used_by_another_salon(self):
        self.legacy_payment()
        Salon.objects.create(proprietaire=self.other, nom='Autre', slug='another-proof')
        self.client.force_authenticate(self.other)
        self.assertEqual(self.upload().status_code, 409)
        self.assertEqual(DemandePaiement.objects.count(), 1)

    @patch('abonnements.views.read_receipt')
    def test_same_transfer_cannot_be_used_with_different_image_or_salon(self, reader):
        reader.return_value = self.valid_analysis()
        self.upload(operateur='ORANGE')
        Salon.objects.create(proprietaire=self.other, nom='Autre', slug='another-transfer')
        self.client.force_authenticate(self.other)
        self.assertEqual(self.upload(preuve=self.proof('blue'), operateur='ORANGE').status_code, 409)
        self.assertEqual(DemandePaiement.objects.count(), 1)

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_yearly_confirmation_grants_twelve_months_once(self):
        payment = self.legacy_payment(offer='ANNUEL', operator='MPESA')
        with self.assertRaises(ValidationError):
            confirm_payment(payment.pk, self.admin)
        payment.reference_verifiee = 'MP202610051234'; payment.montant_verifie_cdf = 100000; payment.beneficiaire_verifie = 'FRANCIS MAPENDO'; payment.save()
        start = subscription_data(self.salon)['expire_le']
        self.assertTrue(confirm_payment(payment.pk, self.admin)); self.assertFalse(confirm_payment(payment.pk, self.admin))
        self.salon.refresh_from_db()
        self.assertEqual(self.salon.abonnement_jusqua, add_months(start, 12))
        self.assertEqual(add_months(datetime(2028, 2, 29, tzinfo=dt_timezone.utc), 12).day, 28)

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_confirmation_checks_exact_amount_name_reference_and_permissions(self):
        payment = self.legacy_payment(offer='ANNUEL')
        payment.reference_verifiee = 'TX99999'; payment.montant_verifie_cdf = 0; payment.beneficiaire_verifie = 'MAPENDO FRANCIS'; payment.save()
        with self.assertRaises(ValidationError): confirm_payment(payment.pk, self.admin)
        payment.montant_verifie_cdf = 100000; payment.beneficiaire_verifie = 'Autre personne'; payment.save()
        with self.assertRaises(ValidationError): confirm_payment(payment.pk, self.admin)
        payment.beneficiaire_verifie = 'MAPENDO FRANCIS'; payment.save()
        with self.assertRaises(ValidationError): confirm_payment(payment.pk, self.owner)
        self.salon.refresh_from_db(); self.assertIsNone(self.salon.abonnement_jusqua)

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_invalid_images_and_offer_codes_rejected(self):
        for changes in [{'offre': 'FAKE'}, {'operateur': 'FAKE'}, {'preuve': self.proof(size=(100, 100))},
                        {'preuve': SimpleUploadedFile('fake.png', b'Not an image', content_type='image/png')}]:
            self.assertEqual(self.upload(**changes).status_code, 400)
        self.assertFalse(DemandePaiement.objects.exists())

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_pending_proof_rate_limit(self):
        for _ in range(10): self.upload()
        self.assertEqual(self.upload().status_code, 429)

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_manual_reference_duplicate_cannot_activate_another_salon(self):
        first = self.legacy_payment()
        first.reference_verifiee = 'TX-123456'; first.montant_verifie_cdf = 10000; first.beneficiaire_verifie = 'MAPENDO FRANCIS'; first.save()
        self.assertTrue(confirm_payment(first.pk, self.admin))
        other_salon = Salon.objects.create(proprietaire=self.other, nom='Autre', slug='manual-proof-duplicate')
        self.client.force_authenticate(self.other)
        second = self.legacy_payment(salon=other_salon, color='blue')
        second.reference_verifiee = 'tx123456'; second.montant_verifie_cdf = 10000; second.beneficiaire_verifie = 'FRANCIS MAPENDO'; second.save()
        with self.assertRaises(ValidationError): confirm_payment(second.pk, self.admin)
        other_salon.refresh_from_db(); self.assertIsNone(other_salon.abonnement_jusqua)
