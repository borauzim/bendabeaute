"""Fixture coiffeur avec données fictives, sans modification de la base réelle."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.test_settings')
import django
django.setup()
from django.template.loader import render_to_string

user = SimpleNamespace(prenom='Jean', nom='Kasongo', email='demo@example.fr')
html = render_to_string('coiffeur/index.html', {'request': SimpleNamespace(user=user)})
html = html.replace('/assets/', (ROOT / 'frontend/assets').as_uri() + '/')
mock = (ROOT / 'tools/coiffeur_browser_mock.js').read_text(encoding='utf-8')
scenario = (ROOT / 'tools/coiffeur_browser_scenario.js').read_text(encoding='utf-8')
html = html.replace('<head>', '<head><script>' + mock + '</script>', 1)
html = html.replace('</body>', '<script>' + scenario + '</script></body>', 1)
path = ROOT / 'tools/previews/coiffeur-browser.html'
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(html, encoding='utf-8')
print(path)
