import io
import tempfile
from datetime import timedelta
from django.utils import timezone
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient
from utilisateurs.models import Utilisateur
from services.models import Coiffure, PrestationSalon
from .models import Salon, MembreSalon, DemandeAdhesion
from .onboarding import code_recrutement, hash_code, qr_svg


class ConfigurationSalonTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        config = override_settings(MEDIA_ROOT=media.name)
        config.enable()
        self.addCleanup(config.disable)
        self.owner = Utilisateur.objects.create_user('owner@example.fr', role='PROPRIETAIRE', nom='Mapendo',
            post_nom='Borauzima', prenom='Amina', date_naissance='1998-05-12', telephones=['+243812345678'],
            telephone='+243812345678', photo='profils/owner.png')
        self.hair = Utilisateur.objects.create_user('hair@example.fr', role='COIFFEUR', nom='Kasongo',
            post_nom='Mbuyi', prenom='Jean', date_naissance='1998-05-12', telephones=['+243812345679'],
            telephone='+243812345679', photo='profils/hair.png')
        self.client = self.login(self.owner)
        self.coiffure = Coiffure.objects.get(code='tresses-collees')

    def login(self, user):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(user, backend='utilisateurs.authentication.PasswordlessBackend')
        token = client.get('/api/auth/configuration/').json()['donnees']['csrf_token']
        client.credentials(HTTP_X_CSRFTOKEN=token)
        return client

    def logo(self):
        data = io.BytesIO()
        Image.new('RGB', (32, 32), 'orange').save(data, format='PNG')
        return SimpleUploadedFile('logo.png', data.getvalue(), content_type='image/png')

    def step(self, etape, **values):
        return self.client.post('/api/salons/configuration/', {'etape': etape, **values},
                                format='multipart' if etape == 'logo' else 'json')

    def configure(self, publish=True):
        self.assertEqual(self.step('logo', logo=self.logo()).status_code, 200)
        self.assertEqual(self.step('nom', nom='Beauty Star').status_code, 200)
        self.assertEqual(self.step('localisation', mode='adresse', adresse='Av. de la Paix, Kinshasa').status_code, 200)
        self.assertEqual(self.step('catalogue', devise='CDF', prestations=[{'coiffure_id': self.coiffure.pk, 'prix': '12000.00'}]).status_code, 200)
        if publish:
            response = self.step('finaliser')
            self.assertEqual(response.status_code, 200, response.data)
        return Salon.objects.get(proprietaire=self.owner)

    def test_selection_without_prices_can_be_published_and_resumed(self):
        salon = self.configure(publish=False)
        other = Coiffure.objects.exclude(pk=self.coiffure.pk).first()
        response = self.step('catalogue', prestations=[{'coiffure_id': other.pk}])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(salon.prestations.get(coiffure=other).prix)
        self.assertEqual(self.step('finaliser').status_code, 200)
        data = self.client.get('/api/salons/configuration/').json()['donnees']['salon']
        self.assertEqual(len(data['prestations']), 1)
        self.assertIsNone(data['prestations'][0]['prix'])
        public = APIClient().get(f'/api/salons/{salon.slug}/').json()['donnees']
        self.assertIsNone(public['prestations'][0]['prix'])
        page = self.client.get(salon.get_absolute_url())
        self.assertContains(page, 'Tarif \u00e0 venir')
        self.assertEqual(self.client.get('/proprietaire/').status_code, 200)

    def test_trial_starts_on_publication_and_cannot_restart_through_catalogue(self):
        salon = self.configure(publish=False)
        salon.essai_debut = timezone.now() - timedelta(days=30)
        salon.save(update_fields=['essai_debut'])
        before = timezone.now()
        self.assertEqual(self.step('finaliser').status_code, 200)
        salon.refresh_from_db()
        self.assertGreaterEqual(salon.essai_debut, before)
        start = salon.essai_debut
        self.assertEqual(self.step('catalogue', prestations=[{'coiffure_id': self.coiffure.pk}]).status_code, 200)
        salon.refresh_from_db()
        self.assertEqual(salon.essai_debut, start)
        salon.essai_debut = timezone.now() - timedelta(days=8)
        salon.save(update_fields=['essai_debut'])
        self.assertEqual(self.step('catalogue', prestations=[{'coiffure_id': self.coiffure.pk, 'prix': '1'}]).status_code, 403)

    def test_selection_without_prices_preserves_existing_prices_and_currency(self):
        salon = self.configure()
        other = Coiffure.objects.exclude(pk=self.coiffure.pk).first()
        response = self.step('catalogue', prestations=[{'coiffure_id': self.coiffure.pk}, {'coiffure_id': other.pk}])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(salon.prestations.get(coiffure=self.coiffure).prix, 12000)
        self.assertIsNone(salon.prestations.get(coiffure=other).prix)
        salon.refresh_from_db()
        self.assertEqual(salon.devise, 'CDF')

    def test_profile_completion_routes_owner_to_setup(self):
        response = self.client.get('/api/auth/moi/').json()['donnees']
        self.assertTrue(response['salon_requis'])
        self.assertEqual(response['redirection'], '/proprietaire/configuration/')
        self.assertRedirects(self.client.get('/proprietaire/'), '/proprietaire/configuration/', fetch_redirect_response=False)
        self.assertEqual(self.client.get('/proprietaire/configuration/').status_code, 200)

    def test_initial_read_does_not_create_a_salon_and_catalogue_is_seeded(self):
        data = self.client.get('/api/salons/configuration/').json()['donnees']
        self.assertIsNone(data['salon'])
        self.assertEqual(len(data['catalogue']), 12)
        self.assertEqual(Salon.objects.count(), 0)

    def test_wizard_persists_each_step_and_draft_is_not_public(self):
        self.assertEqual(self.step('logo', logo=self.logo()).status_code, 200)
        salon = Salon.objects.get()
        self.assertEqual(salon.etape_configuration, 1)
        self.assertFalse(salon.actif)
        self.assertFalse(salon.configuration_terminee)
        self.assertEqual(self.client.get(salon.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(f'/api/salons/{salon.slug}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/salons/{salon.slug}/logo/').status_code, 404)
        self.assertEqual(self.client.get('/api/salons/configuration/').json()['donnees']['salon']['etape_configuration'], 1)
        self.assertEqual(self.step('nom', nom='Beauty Star').status_code, 200)
        self.assertEqual(Salon.objects.get().etape_configuration, 2)
        self.assertEqual(self.step('logo', logo=self.logo()).status_code, 200)
        self.assertEqual(Salon.objects.count(), 1)
        self.assertEqual(Salon.objects.get().etape_configuration, 2)

    def test_cannot_skip_steps_or_publish_incomplete_salon(self):
        self.assertEqual(self.step('nom', nom='Test').status_code, 409)
        self.assertEqual(self.step('finaliser').status_code, 409)
        self.step('logo', logo=self.logo())
        self.assertEqual(self.step('catalogue', devise='CDF', prestations=[{'coiffure_id': self.coiffure.pk, 'prix': '1'}]).status_code, 409)
        self.assertEqual(self.step('finaliser').status_code, 409)
        self.assertFalse(Salon.objects.get().configuration_terminee)

    def test_logo_is_validated_before_draft_creation(self):
        invalid = SimpleUploadedFile('logo.png', b'not an image', content_type='image/png')
        self.assertEqual(self.step('logo', logo=invalid).status_code, 400)
        self.assertEqual(Salon.objects.count(), 0)

    def test_address_or_gps_are_validated_and_manual_mode_clears_old_coordinates(self):
        self.step('logo', logo=self.logo())
        self.step('nom', nom='Test')
        self.assertEqual(self.step('localisation', mode='adresse', adresse='').status_code, 400)
        self.assertEqual(self.step('localisation', mode='gps', latitude='-4.325').status_code, 400)
        self.assertEqual(self.step('localisation', mode='gps', latitude='91', longitude='0').status_code, 400)
        self.assertEqual(self.step('localisation', mode='gps', latitude='0', longitude='0').status_code, 200)
        salon = Salon.objects.get()
        self.assertEqual(salon.latitude, 0)
        self.assertEqual(salon.longitude, 0)
        self.assertEqual(self.step('localisation', mode='adresse', adresse='Kinshasa').status_code, 200)
        salon.refresh_from_db()
        self.assertIsNone(salon.latitude)
        self.assertIsNone(salon.longitude)

    def test_catalogue_only_selected_styles_and_prices_are_published(self):
        salon = self.configure()
        response = self.client.get(f'/api/salons/{salon.slug}/')
        data = response.json()['donnees']
        self.assertEqual(data['devise'], 'CDF')
        self.assertEqual(len(data['prestations']), 1)
        self.assertEqual(data['prestations'][0]['prix'], '12000.00')
        self.assertEqual(data['prestations'][0]['coiffure']['nom'], 'Tresses collées')
        for key in ['code_coiffeurs', 'code_hash', 'code_nonce', 'proprietaire']:
            self.assertNotIn(key, data)
        self.assertContains(self.client.get(salon.get_absolute_url()), 'Tresses collées')
        self.assertNotContains(self.client.get(salon.get_absolute_url()), 'Box braids')
        self.assertEqual(self.client.get('/api/auth/moi/').json()['donnees']['redirection'], '/proprietaire/')
        self.assertEqual(self.client.get('/proprietaire/').status_code, 200)
        logo = self.client.get(f'/api/salons/{salon.slug}/logo/')
        self.assertEqual(logo.status_code, 200)
        logo.close()

    def test_empty_negative_duplicate_or_unknown_catalogue_items_are_rejected(self):
        self.configure(publish=False)
        for values in [[], [{'coiffure_id': self.coiffure.pk, 'prix': '-1'}],
                       [{'coiffure_id': 999999, 'prix': '1'}],
                       [{'coiffure_id': self.coiffure.pk, 'prix': '1'}] * 2]:
            with self.subTest(values=values):
                self.assertEqual(self.step('catalogue', devise='CDF', prestations=values).status_code, 400)
        self.assertEqual(PrestationSalon.objects.get().prix, 12000)

    def test_only_latest_catalogue_selection_remains_active(self):
        self.configure(publish=False)
        other = Coiffure.objects.get(code='brushing')
        self.assertEqual(self.step('catalogue', devise='USD', prestations=[{'coiffure_id': other.pk, 'prix': '15.50'}]).status_code, 200)
        self.assertEqual(self.step('finaliser').status_code, 200)
        salon = Salon.objects.get()
        data = self.client.get(f'/api/salons/{salon.slug}/').json()['donnees']
        self.assertEqual(data['devise'], 'USD')
        self.assertEqual(len(data['prestations']), 1)
        self.assertEqual(data['prestations'][0]['coiffure']['nom'], 'Brushing')

    @override_settings(SALONPRO_PUBLIC_URL='https://salonpro.example')
    def test_qr_contains_public_link_only_and_code_is_private(self):
        salon = self.configure()
        data = self.client.get('/api/salons/configuration/').json()['donnees']['salon']
        self.assertEqual(data['url_publique'], 'https://salonpro.example' + salon.get_absolute_url())
        self.assertEqual(hash_code(data['code_coiffeurs']), salon.code_hash)
        with patch('salons.views.qr_svg', wraps=qr_svg) as generator:
            response = self.client.get('/api/salons/configuration/qr/')
            self.assertEqual(response.status_code, 200)
            generator.assert_called_once_with(data['url_publique'])
            self.assertIn('image/svg+xml', response['Content-Type'])
            self.assertIn(b'<svg', response.content)
            self.assertNotIn(data['code_coiffeurs'].encode(), response.content)

    @override_settings(SALONPRO_PUBLIC_URL='https://salonpro.example')
    def test_qr_affiche_preserves_code_and_escapes_salon_name(self):
        from xml.etree import ElementTree as ET
        salon = self.configure()
        salon.nom = 'Salon <Prestige> & Beaut?'
        salon.save()
        response = self.client.get('/api/salons/configuration/qr/?affiche=1')
        self.assertEqual(response.status_code, 200)
        root = ET.fromstring(response.content)
        ns = {'svg': 'http://www.w3.org/2000/svg'}
        raw = ET.fromstring(qr_svg('https://salonpro.example' + salon.get_absolute_url()))
        self.assertEqual(root.find('.//svg:path', ns).attrib['d'], raw.find('svg:path', ns).attrib['d'])
        self.assertIn(salon.nom, ''.join(root.itertext()))
        self.assertNotIn(code_recrutement(salon).encode(), response.content)
        self.assertIn('affiche-salon.svg', response['Content-Disposition'])
        self.assertEqual({value.strip() for value in response['Cache-Control'].split(',')}, {'private', 'no-store'})

    def test_qr_download_returns_a4_pdf_and_requires_owner(self):
        self.configure()
        url = '/api/salons/configuration/qr/?telechargement=pdf'
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="affiche-salon-A4.pdf"')
        self.assertTrue(response.content.startswith(b'%PDF-'))
        self.assertIn(b'595.2', response.content)
        self.assertIn(b'841.92', response.content)
        self.assertEqual(APIClient().get(url).status_code, 403)
        self.assertEqual(self.login(self.hair).get(url).status_code, 403)

    def test_qr_pdf_formats_and_invalid_sizes(self):
        self.configure()
        from .onboarding import QR_PAPER_SIZES
        for size in QR_PAPER_SIZES:
            with self.subTest(size=size), patch('salons.views.qr_affiche_pdf', return_value=b'%PDF-test') as render:
                response = self.client.get(f'/api/salons/configuration/qr/?telechargement=pdf&taille={size.lower()}')
                self.assertEqual(response.status_code, 200)
                self.assertIn(f'affiche-salon-{size}.pdf', response['Content-Disposition'])
                self.assertEqual(render.call_args.args[2], size)
                self.assertEqual(render.call_args.kwargs['salon_logo'].name, Salon.objects.get().logo.name)
        with patch('salons.views.qr_affiche_pdf') as render:
            response = self.client.get('/api/salons/configuration/qr/?telechargement=pdf&taille=A0')
            self.assertEqual(response.status_code, 400)
            render.assert_not_called()

    def test_qr_pdf_generated_page_dimensions(self):
        import re
        from .onboarding import qr_affiche_pdf, QR_PAPER_SIZES
        for size in ['A5', 'A2']:
            with self.subTest(size=size):
                pdf = qr_affiche_pdf('https://salonpro.example/salon/demo', 'Salon Prestige', size)
                match = re.search(rb'/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]', pdf)
                self.assertIsNotNone(match)
                width, height = QR_PAPER_SIZES[size]
                self.assertAlmostEqual(float(match[1]) * 25.4 / 72, width, delta=0.05)
                self.assertAlmostEqual(float(match[2]) * 25.4 / 72, height, delta=0.05)

    def test_qr_pdf_renders_both_logos_without_covering_qr(self):
        from .onboarding import qr_affiche_pdf
        logo = io.BytesIO()
        Image.new('RGBA', (300, 120), (25, 130, 70, 255)).save(logo, format='PNG')
        logo.seek(0)
        captured = []
        def capture(image, output, **kwargs):
            captured.append(image.copy())
            output.write(b'%PDF-test')
        with patch.object(Image.Image, 'save', capture):
            qr_affiche_pdf('https://salonpro.example/salon/demo', 'Salon Prestige', salon_logo=logo)
        page = captured[0]
        self.assertEqual(page.getpixel((1240, 700)), (25, 130, 70))
        # La marque domine le haut de page ; la marge du QR reste blanche.
        header = page.crop((450, 200, 2050, 500))
        orange_pixels = sum(red > 230 and 80 < green < 190 and blue < 60 for red, green, blue in header.getdata())
        self.assertGreater(orange_pixels, 10000)
        self.assertEqual(page.getpixel((450, 1140)), (255, 255, 255))

    def test_setup_requires_owner_profile_and_csrf(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get('/api/salons/configuration/').status_code, 403)
        hair_client = self.login(self.hair)
        self.assertEqual(hair_client.get('/api/salons/configuration/').status_code, 403)
        self.client.credentials()
        self.assertEqual(self.step('logo', logo=self.logo()).status_code, 403)
        self.owner.post_nom = ''
        self.owner.save(update_fields=['post_nom'])
        self.client = self.login(self.owner)
        self.assertEqual(self.client.get('/api/salons/configuration/').status_code, 403)

    def test_code_requests_require_owner_confirmation(self):
        salon = self.configure()
        client = self.login(self.hair)
        response = client.post('/api/salons/adhesion/', {'code': code_recrutement(salon)}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json()['donnees']['statut'], 'EN_ATTENTE')
        self.assertEqual(MembreSalon.objects.count(), 0)
        request = DemandeAdhesion.objects.get()
        self.assertEqual(client.get('/api/salons/adhesion/').json()['donnees']['demande']['statut'], 'EN_ATTENTE')
        owner_data = self.client.get('/api/salons/equipe/').json()['donnees']
        self.assertEqual(len(owner_data['demandes']), 1)
        response = self.client.post(f'/api/salons/equipe/demandes/{request.pk}/', {'decision': 'accepter'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(MembreSalon.objects.get().salon, salon)
        self.assertEqual(client.get('/api/salons/adhesion/').json()['donnees']['salon']['nom'], salon.nom)
        self.assertEqual(self.client.post(f'/api/salons/equipe/demandes/{request.pk}/', {'decision': 'accepter'}, format='json').status_code, 409)
        self.assertEqual(client.post('/api/salons/adhesion/', {'code': code_recrutement(salon)}, format='json').status_code, 409)
        self.assertEqual(MembreSalon.objects.count(), 1)

    def test_other_owner_and_hairdresser_cannot_approve_request(self):
        salon = self.configure()
        client = self.login(self.hair)
        client.post('/api/salons/adhesion/', {'code': code_recrutement(salon)}, format='json')
        request = DemandeAdhesion.objects.get()
        other = self.login(Utilisateur.objects.create_user('other@example.fr', role='PROPRIETAIRE'))
        self.assertEqual(other.post(f'/api/salons/equipe/demandes/{request.pk}/', {'decision': 'accepter'}, format='json').status_code, 404)
        self.assertEqual(client.post(f'/api/salons/equipe/demandes/{request.pk}/', {'decision': 'accepter'}, format='json').status_code, 403)
        self.assertEqual(MembreSalon.objects.count(), 0)

    def test_renewing_code_invalidates_previous_code(self):
        salon = self.configure()
        old = code_recrutement(salon)
        response = self.client.post('/api/salons/configuration/code/renouveler/', {}, format='json')
        new = response.json()['donnees']['code_coiffeurs']
        self.assertNotEqual(old, new)
        client = self.login(self.hair)
        self.assertEqual(client.post('/api/salons/adhesion/', {'code': old}, format='json').status_code, 400)
        self.assertEqual(client.post('/api/salons/adhesion/', {'code': new}, format='json').status_code, 200)

    def test_join_attempts_are_limited_and_owner_cannot_join_as_employee(self):
        self.configure()
        self.assertEqual(self.client.post('/api/salons/adhesion/', {'code': 'SP-0000-0000-0000'}, format='json').status_code, 403)
        client = self.login(self.hair)
        for _ in range(10):
            self.assertEqual(client.post('/api/salons/adhesion/', {'code': 'SP-0000-0000-0000'}, format='json').status_code, 400)
        self.assertEqual(client.post('/api/salons/adhesion/', {'code': 'SP-0000-0000-0000'}, format='json').status_code, 429)

    def test_published_catalogue_can_change_without_changing_identity_or_join_code(self):
        salon = self.configure()
        old_code, old_slug = code_recrutement(salon), salon.slug
        another = Coiffure.objects.get(code='brushing')
        response = self.step('catalogue', devise='USD', prestations=[{'coiffure_id': another.pk, 'prix': '15.00'}])
        self.assertEqual(response.status_code, 200)
        salon.refresh_from_db()
        self.assertTrue(salon.configuration_terminee)
        self.assertTrue(salon.actif)
        self.assertEqual(salon.slug, old_slug)
        self.assertEqual(code_recrutement(salon), old_code)
        self.assertEqual(salon.prestations.filter(actif=True).get().coiffure_id, another.pk)
        self.assertEqual(salon.devise, 'USD')
        self.assertEqual(self.step('nom', nom='Autre salon').status_code, 409)
        self.assertEqual(self.step('finaliser').status_code, 409)
        self.assertEqual(self.client.get('/proprietaire/configuration/?catalogue=1').status_code, 200)
