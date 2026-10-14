"""Import an image batch from JSON stdin; record completed sources for recovery."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.core.management import call_command

rows = json.load(sys.stdin)
journal_path = ROOT / 'tools/catalogue/generation-journal.json'
journal = json.loads(journal_path.read_text(encoding='utf-8')) if journal_path.exists() else []
for row in rows:
    call_command('importer_catalogue', code=row['code'], source=row['source'])
    journal = [entry for entry in journal if entry['code'] != row['code']] + [row]
    journal_path.write_text(json.dumps(journal, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'imported': len(rows)}))
