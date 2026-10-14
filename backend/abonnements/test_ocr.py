import io
import subprocess
from unittest.mock import patch
from types import SimpleNamespace
from django.test import SimpleTestCase, override_settings
from PIL import Image
from .ocr import inspect_text, parse_amount, correct_beneficiary, reference_key, read_receipt, extract_datetime


class ReceiptReaderTests(SimpleTestCase):
    receipt = 'Airtel Money\nTransfert reussi\nBeneficiaire: MAPENDO FRANCIS\nNumero: 0980519886\nMontant envoye: 100 000 CDF\nReference: TX202610051234\nDate: 05/10/2026\nHeure: 14:32:09'

    def test_yearly_and_monthly_receipt_extraction(self):
        result = inspect_text(self.receipt, 'AIRTEL', 'ANNUEL')
        self.assertEqual(result['statut'], 'CONFORME')
        self.assertEqual(result['reference'], 'TX202610051234')
        self.assertEqual(result['date_heure_transfert'], '2026-10-05T14:32:09')
        self.assertEqual(result['montant_cdf'], '100000')
        self.assertEqual(result['mois_detectes'], 12)
        result = inspect_text(self.receipt.replace('100 000', '10 000'), 'AIRTEL', 'MENSUEL')
        self.assertEqual(result['mois_detectes'], 1)
        self.assertEqual(result['statut'], 'CONFORME')

    def test_reverse_name_and_international_number(self):
        result = inspect_text(self.receipt.replace('MAPENDO FRANCIS', 'Francis Mapendo').replace('0980519886', '+243 980 519 886'), 'AIRTEL', 'ANNUEL')
        self.assertEqual(result['statut'], 'CONFORME')

    def test_wrong_amount_operator_and_currency(self):
        self.assertEqual(inspect_text(self.receipt, 'AIRTEL', 'MENSUEL')['statut'], 'CONFORME')
        self.assertEqual(inspect_text(self.receipt, 'ORANGE', 'ANNUEL')['statut'], 'INCOHERENTE')
        self.assertEqual(inspect_text(self.receipt.replace('CDF', 'USD'), 'AIRTEL', 'ANNUEL')['statut'], 'CONFORME')
        self.assertEqual(inspect_text(self.receipt.replace('100 000', '50 000'), 'AIRTEL', 'ANNUEL')['mois_detectes'], 1)

    def test_amount_thresholds_and_refusal_causes(self):
        for amount, months in [('9 999', None), ('10 000', 1), ('15 000', 1), ('99 999', 1), ('100 000', 12), ('120 000', 12)]:
            result = inspect_text(self.receipt.replace('100 000', amount), 'AIRTEL', 'MENSUEL')
            self.assertEqual(result['mois_detectes'], months)
            self.assertEqual(result['statut'], 'CONFORME')
            if months is None:
                self.assertEqual(result['montant_cdf'], '9999')
                self.assertTrue(result['controles']['montant'])

    def test_refusal_explains_wrong_recipient_and_missing_date(self):
        result = inspect_text(self.receipt.replace('MAPENDO FRANCIS', 'AUTRE NOM').replace('0980519886', '0980000000').replace('Date: 05/10/2026', ''), 'AIRTEL', 'ANNUEL')
        reasons = ' '.join(result['raisons_refus'])
        self.assertIn('bénéficiaire', reasons)
        self.assertIn('0980519886', reasons)
        self.assertIn('date', reasons)

    def test_missing_id_and_sender_name_are_incomplete(self):
        result = inspect_text(self.receipt.replace('Reference: TX202610051234', ''), 'AIRTEL', 'ANNUEL')
        self.assertEqual(result['statut'], 'INCOMPLETE')
        result = inspect_text(self.receipt.replace('Beneficiaire:', 'Expediteur:'), 'AIRTEL', 'ANNUEL')
        self.assertEqual(result['statut'], 'INCOMPLETE'); self.assertIsNone(result['beneficiaire'])

    def test_ambiguous_amount_or_id_is_not_accepted(self):
        result = inspect_text(self.receipt + '\nMontant: 10 000 FC\nReference: TX987654', 'AIRTEL', 'ANNUEL')
        self.assertEqual(result['statut'], 'INCOMPLETE')
        self.assertIsNone(result['reference']); self.assertIsNone(result['montant_cdf'])

    def test_fees_and_balance_are_not_transfer_amount(self):
        result = inspect_text(self.receipt + '\nFrais: 1 000 FC\nSolde: 10 000 FC', 'AIRTEL', 'ANNUEL')
        self.assertEqual(result['montant_cdf'], '100000')
        self.assertEqual(result['statut'], 'CONFORME')

    def test_pending_failed_or_cancelled_screens_require_review(self):
        for status in ['Transfert échoué', 'En attente', 'Transfert annulé']:
            result = inspect_text(self.receipt.replace('Transfert reussi', status), 'AIRTEL', 'ANNUEL')
            self.assertEqual(result['statut'], 'INCOHERENTE')

    def test_reference_labels_do_not_confuse_phone_and_transaction(self):
        for label in ['ID de transaction', 'Identifiant du transfert', 'Numéro de transaction', 'Code transaction']:
            self.assertEqual(inspect_text(self.receipt.replace('Reference', label), 'AIRTEL', 'ANNUEL')['reference'], 'TX202610051234')

    def test_date_formats_and_midnight(self):
        for text in ['Date: 05/10/2026 à 00:15', 'Date: 2026-10-05 00:15', 'Date: 5 octobre 2026\nHeure: 00h15', 'Transfert réussi le 05-10-2026 à 12:15 AM']:
            self.assertEqual(extract_datetime(text)['date_heure_transfert'], '2026-10-05T00:15:00')

    def test_pm_and_separate_label_values(self):
        self.assertEqual(extract_datetime('Date du transfert\n05.10.2026\nHeure\n02:32 PM')['date_heure_transfert'], '2026-10-05T14:32:00')

    def test_ambiguous_invalid_and_phone_status_bar_time(self):
        self.assertIsNone(extract_datetime('Date: 31/02/2026\nHeure: 25:30')['date_heure_transfert'])
        self.assertIsNone(extract_datetime('Date: 05/10/2026\nDate: 06/10/2026\nHeure: 12:30')['date_transfert'])
        self.assertEqual(extract_datetime('09:41\nDate: 05/10/2026\nHeure: 14:32')['heure_transfert'], '14:32:00')

    def test_missing_transaction_date_or_time_requires_review(self):
        result = inspect_text(self.receipt.replace('\nHeure: 14:32:09', ''), 'AIRTEL', 'ANNUEL')
        self.assertEqual(result['statut'], 'INCOMPLETE'); self.assertIsNone(result['heure_transfert'])

    def test_amount_formats_and_canonical_reference(self):
        for value in ['100 000', '100,000', '100.000', '100000.00', '100000,00', '100,000.00', '100.000,00']:
            self.assertEqual(parse_amount(value), 100000)
        self.assertEqual(reference_key('MPESA', 'tx - 12345'), 'MPESA:TX12345')
        self.assertTrue(correct_beneficiary('Francis Mapendo')); self.assertFalse(correct_beneficiary('Francis Mapendo autre'))

    def test_airtel_wrapped_reference_and_incoming_receipt(self):
        text = 'TID:PP260920.1250.F8\n5726. Vous avez recu\n2000.0000 CDF de\nEXPEDITEUR EXEMPLE\nNouveau solde : 2094.1500 CDF'
        result = inspect_text(text, 'AIRTEL', 'MENSUEL')
        self.assertEqual(result['reference'], 'PP260920.1250.F85726')
        self.assertEqual(result['montant_cdf'], '2000.0000')
        self.assertFalse(result['controles']['transfert_sortant'])
        self.assertEqual(result['statut'], 'INCOHERENTE')
        self.assertIsNone(result['date_transfert'])
        self.assertFalse(result['format_capture'])

    def test_mpesa_sms_date_not_phone_clock_and_usd_fees(self):
        text = '18:58\nM-PESA\nVous avez envoye 5,00 USD\n+ 0,85 USD de frais de\nretrait au 243830000000 -\nDESTINATAIRE EXEMPLE le\n08-06-2026 a 22:59:16.\nFrais d envoi : 0,10 USD\nReference: DF8861LK69K\nSolde disponible: 4,49 USD.'
        result = inspect_text(text, 'MPESA', 'MENSUEL')
        self.assertEqual(result['reference'], 'DF8861LK69K')
        self.assertEqual(result['date_heure_transfert'], '2026-06-08T22:59:16')
        self.assertIsNone(result['montant_cdf'])
        self.assertNotEqual(result['statut'], 'CONFORME')

    def test_orange_wrapped_reference_partial_name_and_multiple_sms(self):
        text = '18:56\nOrangeMoney\nVous avez\ntransfere 4.0\nUSD a FRANCIS\n0980519886.\nNouveau solde :\n0.013 USD. Ref:\nMP260930.1820\n.A37959.\nVous avez recu\n6 USD de EXEMPLE'
        result = inspect_text(text, 'ORANGE', 'MENSUEL')
        self.assertEqual(result['reference'], 'MP260930.1820.A37959')
        self.assertIsNone(result['beneficiaire'])
        self.assertIsNone(result['heure_transfert'])
        self.assertFalse(result['controles']['capture_unique'])
        self.assertEqual(result['statut'], 'INCOHERENTE')

    def test_wrapped_outgoing_cdf_ignores_same_sentence_fees(self):
        text = 'OrangeMoney\nVous avez\ntransfere 10 000\nCDF a MAPENDO\nFRANCIS 0893569641.\nFrais : 500 CDF\nNouveau solde : 200 CDF\nRef: MP260930.1820.A37959\nDate: 30/09/2026\nHeure: 18:20'
        result = inspect_text(text, 'ORANGE', 'MENSUEL')
        self.assertEqual(result['montant_cdf'], '10000')
        self.assertEqual(result['beneficiaire'], 'MAPENDO FRANCIS')
        self.assertEqual(result['statut'], 'CONFORME')
        self.assertTrue(result['format_capture'])

    def test_unrelated_text_is_not_a_reference_capture(self):
        result = inspect_text('Photo de vacances au bord du lac', 'ORANGE', 'MENSUEL')
        self.assertFalse(result['format_capture'])

    def test_usd_thresholds_and_fees_are_read_in_original_currency(self):
        for value, months in [('2.00', None), ('5.00', 1), ('49.99', 1), ('50.00', 12), ('60.00', 12)]:
            text = f'OrangeMoney\nVous avez transfere {value} USD a MAPENDO FRANCIS 0893569641.\nFrais : 0,10 USD\nNouveau solde : 1000 USD\nRef: MP261005.1432.A37959\nDate: 05/10/2026\nHeure: 14:32:00'
            result = inspect_text(text, 'ORANGE', 'MENSUEL')
            self.assertEqual(result['statut'], 'CONFORME')
            self.assertEqual(result['devise'], 'USD')
            self.assertEqual(result['montant_usd'], value)
            self.assertIsNone(result['montant_cdf'])
            self.assertEqual(result['mois_detectes'], months)

    def test_mixed_transfer_amount_currencies_are_ambiguous(self):
        result = inspect_text(self.receipt + '\nMontant: 50 USD', 'AIRTEL', 'MENSUEL')
        self.assertEqual(result['statut'], 'INCOHERENTE')
        self.assertFalse(result['controles']['montant'])

    @override_settings(SALONPRO_OCR_ENGINE='none')
    def test_disabled_engine_retains_manual_fallback(self):
        self.assertEqual(read_receipt(b'', 'AIRTEL', 'MENSUEL')['statut'], 'INDISPONIBLE')

    @override_settings(SALONPRO_OCR_ENGINE='tesseract')
    @patch('abonnements.ocr.shutil.which', return_value='/usr/bin/tesseract')
    @patch('abonnements.ocr.subprocess.run')
    def test_tesseract_timeout_is_controlled(self, run, which):
        output = io.BytesIO(); Image.new('RGB', (200, 200), 'white').save(output, format='PNG')
        run.side_effect = subprocess.TimeoutExpired('tesseract', 25)
        self.assertEqual(read_receipt(output.getvalue(), 'AIRTEL', 'MENSUEL')['statut'], 'INDISPONIBLE')

    @override_settings(SALONPRO_OCR_ENGINE='tesseract')
    @patch('abonnements.ocr.shutil.which', return_value='/usr/bin/tesseract')
    @patch('abonnements.ocr.subprocess.run')
    def test_tesseract_tsv_and_low_confidence_require_review(self, run, which):
        output = io.BytesIO(); Image.new('RGB', (200, 200), 'white').save(output, format='PNG')
        def tsv(confidence):
            result = 'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tconf\ttext\n'
            for index, line in enumerate(self.receipt.splitlines(), 1):
                for word_index, word in enumerate(line.split(), 1):
                    result += f'5\t1\t1\t1\t{index}\t{word_index}\t{confidence}\t{word}\n'
            return result.encode()
        run.return_value = SimpleNamespace(stdout=tsv(95))
        self.assertEqual(read_receipt(output.getvalue(), 'AIRTEL', 'ANNUEL')['statut'], 'CONFORME')
        self.assertIn('tsv', run.call_args.args[0])
        self.assertFalse(run.call_args.kwargs.get('shell', False))
        run.return_value = SimpleNamespace(stdout=tsv(50))
        self.assertEqual(read_receipt(output.getvalue(), 'AIRTEL', 'ANNUEL')['statut'], 'INCOMPLETE')
