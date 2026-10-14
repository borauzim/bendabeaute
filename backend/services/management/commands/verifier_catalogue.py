import hashlib
import json
from pathlib import Path
from PIL import Image
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from services.models import Coiffure


class Command(BaseCommand):
    help = 'Vérifie les 400 fiches, les photos enregistrées, leur format et les doublons exacts.'

    def add_arguments(self, parser):
        parser.add_argument('--complet', action='store_true')

    def handle(self, *args, **options):
        manifest = json.loads((Path(settings.BASE_DIR).parent / 'tools/catalogue/coiffures-400.json').read_text(encoding='utf-8'))
        rows = {row.code: row for row in Coiffure.objects.filter(code__in=[r['code'] for r in manifest])}
        hashes, issues, groups, available = {}, [], {}, 0
        for expected in manifest:
            row = rows.get(expected['code'])
            group = groups.setdefault(expected['public'], {'fiches': 0, 'photos': 0})
            if row is None:
                issues.append('Fiche manquante : ' + expected['code'])
                continue
            group['fiches'] += 1
            if not row.photo:
                continue
            try:
                with row.photo.open('rb') as source:
                    data = source.read()
                with Image.open(row.photo.path) as photo:
                    if photo.format != 'WEBP' or min(photo.size) < 300 or max(photo.size) > 768:
                        issues.append('Format ou dimensions incorrects : ' + row.code)
                    photo.verify()
                digest = hashlib.sha256(data).hexdigest()
                if digest in hashes:
                    issues.append('Photo identique : ' + hashes[digest] + ' / ' + row.code)
                hashes[digest] = row.code
                available += 1
                group['photos'] += 1
            except (OSError, ValueError) as error:
                issues.append('Photo invalide : ' + row.code + ' : ' + str(error))
        report = {'fiches': len(rows), 'photos': available, 'attendues': 400, 'groupes': groups, 'problemes': issues}
        self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2))
        if issues or (options['complet'] and (available != 400 or len(rows) != 400)):
            raise CommandError('Catalogue incomplet ou fichiers à corriger.')
