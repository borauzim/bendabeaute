"""Aperçu et interactions navigateur sur données fictives, sans compte ni base réelle."""
import json
import os
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.test_settings')
import django
django.setup()
from django.template.loader import render_to_string

today = date.today().isoformat()
data = {
    'salon': {'id': 'demo-browser', 'nom': 'Salon Prestige', 'description': 'Votre salon de coiffure et de beauté.',
              'adresse': 'Avenue de la Paix, Kinshasa', 'telephone': '+243812345678', 'horaires': {'lundi': '08:00 – 18:00', 'dimanche': 'Fermé'},
              'taux_usd_cdf': '2500', 'devise': 'CDF', 'url_publique': '/salon/demo',
              'equipe': [{'id': '11111111-1111-4111-8111-111111111111', 'membre_id': 1, 'nom': 'Amina Test'}]},
    'catalogue': [{'id': index, 'coiffure': {'id': index, 'nom': name, 'categorie': category, 'public': audience,
                 'photo_url': (ROOT / 'frontend/assets/images/salon-mockup.jpg').as_uri(), 'symbole': '✂'},
                  'prix': price, 'devise_prix': currency} for index, name, category, audience, price, currency in [
                      (1, 'Tresses collées', 'Tresses', 'FEMME_ADULTE', '15000.00', 'CDF'),
                      (2, 'Coupe homme', 'Coupes', 'HOMME_ADULTE', '10.00', 'USD'),
                      (3, 'Locks', 'Locks', 'FEMME_ADULTE', None, 'CDF'),
                      (4, 'Brushing', 'Coiffage', '', '12500.00', 'CDF')]],
    'categories': [{'id': index, 'nom': name, 'actif': True, 'personnalisee': False} for index, name in enumerate(
        ['Alcool / désinfectant', 'Coton', 'Peignes', 'Tondeuse', 'Lames à raser', 'Loyer', 'Électricité'], 1)],
    'rows': [{'id': '22222222-2222-4222-8222-222222222222', 'type': 'RECETTE', 'libelle': 'Coupe homme',
              'montant': '10.00', 'devise': 'USD', 'montant_cdf': '25000.00', 'montant_usd': '10.00', 'taux_change': '2500',
              'date': today, 'categorie': None, 'categorie_nom': '', 'prestation': 2, 'coiffeur': None,
              'coiffeur_nom': '', 'quantite': 1, 'mode_paiement': 'ESPECES', 'note': '', 'annule': False, 'revision': 1}],
    'today': today,
}
user = SimpleNamespace(prenom='Charlie', nom='Test', post_nom='Demo', email='demo@example.fr', date_naissance=date(1995, 5, 10), telephones=['+243812345678'])
html = render_to_string('proprietaire/index.html', {'request': SimpleNamespace(user=user), 'salon': SimpleNamespace(nom='Salon Prestige', adresse='Avenue de la Paix', get_absolute_url='/salon/demo')})
html = html.replace('/assets/', (ROOT / 'frontend/assets').as_uri() + '/')
html = html.replace('src="/api/auth/profil/photo/"', f'src="{(ROOT / "frontend/assets/images/icon-192.png").as_uri()}"')
html = html.replace('src="/api/salons/configuration/logo/"', f'src="{(ROOT / "frontend/assets/images/icon-192.png").as_uri()}"')
html = html.replace('src="/api/salons/configuration/qr/?affiche=1"', f'src="{(ROOT / "tools/previews/qr-affiche-a4.png").as_uri()}"')
bootstrap = '<script>window.OWNER_FIXTURE=' + json.dumps(data, ensure_ascii=True) + ';</script>'
bootstrap += '<script>' + (ROOT / 'tools/owner_browser_mock.js').read_text(encoding='utf-8') + '</script>'
html = html.replace('<head>', '<head>' + bootstrap, 1)
html = html.replace('</body>', '<script>' + (ROOT / 'tools/owner_browser_scenario.js').read_text(encoding='utf-8') + '</script></body>')
path = ROOT / 'tools/previews/owner-browser.html'
path.write_text(html, encoding='utf-8')
print(path)
