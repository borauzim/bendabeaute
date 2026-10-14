from unittest.mock import patch
from django.core import mail
from django.test import SimpleTestCase, override_settings
from django.template.loader import render_to_string
from .emails import contexte_code, envoyer_code_connexion


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   DEFAULT_FROM_EMAIL='Benda Beauté <bendabeaute@example.fr>')
class EmailConnexionTests(SimpleTestCase):
    def test_branded_email_has_text_html_and_inline_logo(self):
        envoyer_code_connexion('alice@example.fr', '000007', 900)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ['alice@example.fr'])
        self.assertEqual(message.from_email, 'Benda Beauté <bendabeaute@example.fr>')
        self.assertNotIn('000007', message.subject)
        self.assertIn('Votre code de connexion : 000007', message.body)
        self.assertIn('15 minutes', message.body)
        self.assertIn('dernier email', message.body)
        html, content_type = message.alternatives[0]
        self.assertEqual(content_type, 'text/html')
        self.assertIn('000007', html)
        self.assertIn('cid:salonpro-logo', html)
        self.assertIn('Logo Benda Beauté', html)
        self.assertNotIn('src="http', html)
        mime = message.message()
        self.assertEqual(mime.get_content_type(), 'multipart/related')
        parts = list(mime.walk())
        self.assertTrue(any(part.get_content_type() == 'multipart/alternative' for part in parts))
        image = next(part for part in parts if part.get_content_type() == 'image/png')
        self.assertEqual(image['Content-ID'], '<salonpro-logo>')
        self.assertEqual(image.get_content_disposition(), 'inline')
        self.assertTrue(image.get_payload(decode=True).startswith(b'\x89PNG'))
        self.assertEqual(message.extra_headers['Auto-Submitted'], 'auto-generated')

    def test_expiry_matches_configuration_in_both_formats(self):
        for seconds, label in [(900, '15 minutes'), (120, '2 minutes'), (180, '3 minutes'), (150, '2 min 30 s')]:
            with self.subTest(seconds=seconds):
                envoyer_code_connexion('alice@example.fr', '123456', seconds)
                message = mail.outbox[-1]
                self.assertIn(label, message.body)
                self.assertIn(label, message.alternatives[0].content)

    def test_email_template_escapes_recipient(self):
        context = contexte_code('<script>alert(1)</script>', '123456', 300)
        html = render_to_string('utilisateurs/emails/otp.html', context)
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)

    @patch('utilisateurs.emails.EmailMultiAlternatives.send', return_value=0)
    def test_backend_returning_zero_is_treated_as_delivery_failure(self, sender):
        with self.assertRaises(RuntimeError):
            envoyer_code_connexion('alice@example.fr', '123456', 300)
