import io
import json
import tempfile
from pathlib import Path
from PIL import Image
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from salons.serializers import CoiffureSerializer
from .models import Coiffure


class CataloguePhotosTests(TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.media = override_settings(MEDIA_ROOT=self.folder.name)
        self.media.enable()
        self.addCleanup(self.media.disable)
        self.client = APIClient()
        self.out = io.StringIO()

    def test_manifest_400_unique_and_four_equal_groups(self):
        path = Path(settings.BASE_DIR).parent / 'tools/catalogue/coiffures-400.json'
        rows = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(len(rows), 400)
        self.assertEqual(len({r['code'] for r in rows}), 400)
        self.assertEqual(len({r['prompt'] for r in rows}), 400)
        for public in ['FEMME_ADULTE', 'FILLE', 'HOMME_ADULTE', 'GARCON']:
            self.assertEqual(sum(r['public'] == public for r in rows), 100)

    def test_import_is_idempotent_and_preserves_existing_entries(self):
        legacy = Coiffure.objects.first()
        initial = Coiffure.objects.count()
        call_command('importer_catalogue', stdout=self.out)
        call_command('importer_catalogue', stdout=self.out)
        self.assertEqual(Coiffure.objects.count(), initial + 400)
        legacy.refresh_from_db()
        self.assertEqual(legacy.public, '')
        for public in ['FEMME_ADULTE', 'FILLE', 'HOMME_ADULTE', 'GARCON']:
            self.assertEqual(Coiffure.objects.filter(public=public).count(), 100)
        self.assertEqual(Coiffure.objects.filter(photo_generee=True).count(), 0)
        # Les codes descriptifs doivent rester éditables via les formulaires Django.
        longest = max(Coiffure.objects.exclude(public=''), key=lambda row: len(row.code))
        longest.full_clean()

    def test_photo_import_and_public_access_excludes_inactive(self):
        call_command('importer_catalogue', stdout=self.out)
        coiffure = Coiffure.objects.filter(public='FILLE').first()
        source = Path(self.folder.name) / 'fixture.png'
        Image.new('RGB', (512, 512), 'orange').save(source)
        call_command('importer_catalogue', code=coiffure.code, source=str(source), stdout=self.out)
        coiffure.refresh_from_db()
        self.assertTrue(coiffure.photo_generee)
        url = CoiffureSerializer(coiffure).data['photo_url']
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/webp')
        image_bytes = b''.join(response.streaming_content)
        with Image.open(io.BytesIO(image_bytes)) as image:
            self.assertEqual(image.format, 'WEBP')
            self.assertEqual(image.size, (512, 512))
        call_command('importer_catalogue', code=coiffure.code, source=str(source), stdout=self.out)
        self.assertEqual(len(list((Path(self.folder.name) / 'catalogue/coiffures').glob('*.webp'))), 1)
        coiffure.actif = False
        coiffure.save(update_fields=['actif'])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_photo_missing_is_404_and_serializer_has_no_fake_url(self):
        coiffure = Coiffure.objects.first()
        self.assertIsNone(CoiffureSerializer(coiffure).data['photo_url'])
        self.assertEqual(self.client.get(f'/api/services/coiffures/{coiffure.pk}/photo/').status_code, 404)
