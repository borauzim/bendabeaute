import hashlib
import io
import json
from pathlib import Path
from PIL import Image, ImageOps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from services.models import Coiffure


class Command(BaseCommand):
    help = 'Importe le catalogue de 400 coiffures sans supprimer les prestations existantes ; associe une photo générée avec --code et --source.'

    def add_arguments(self, parser):
        parser.add_argument('--code')
        parser.add_argument('--source')

    def handle(self, *args, **options):
        manifest = Path(settings.BASE_DIR).parent / 'tools/catalogue/coiffures-400.json'
        rows = json.loads(manifest.read_text(encoding='utf-8'))
        if options['code'] or options['source']:
            if not options['code'] or not options['source']:
                raise CommandError('--code et --source doivent être fournis ensemble.')
            row = next((r for r in rows if r['code'] == options['code']), None)
            if not row:
                raise CommandError('Coiffure absente du manifeste.')
            coiffure = Coiffure.objects.get(code=row['code'])
            source = Path(options['source'])
            with Image.open(source) as original:
                if min(original.size) < 300:
                    raise CommandError('Photo trop petite (minimum 300 pixels par côté).')
                photo = ImageOps.exif_transpose(original).convert('RGB')
                photo.thumbnail((768, 768), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                photo.save(output, format='WEBP', quality=86)
            data = output.getvalue()
            # Le nom déterministe évite des fichiers supplémentaires en cas de reprise.
            relative = 'catalogue/coiffures/' + row['file']
            destination = Path(settings.MEDIA_ROOT) / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            temp = destination.with_suffix('.webp.part')
            temp.write_bytes(data)
            temp.replace(destination)
            coiffure.photo.name = relative
            coiffure.photo_generee = True
            coiffure.save(update_fields=['photo', 'photo_generee'])
            self.stdout.write(f'Photo enregistrée : {row["code"]} ({len(data)} octets, SHA256 {hashlib.sha256(data).hexdigest()[:12]})')
            return
        created = 0
        with transaction.atomic():
            for row in rows:
                _, new = Coiffure.objects.get_or_create(code=row['code'], defaults={k: row[k] for k in ['nom', 'categorie', 'public', 'description']})
                created += int(new)
        self.stdout.write(f'Catalogue : {len(rows)} entrées prévues, {created} créées. Photos : {Coiffure.objects.filter(code__in=[r["code"] for r in rows]).exclude(photo="").count()}/400.')
