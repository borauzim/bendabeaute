"""Fixture client et interactions sur DOM simulé, sans base ni compte réel."""
import json
import argparse
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser()
parser.add_argument('--mode', choices=['normal', 'restored', 'closed'], default='normal')
mode = parser.parse_args().mode
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.test_settings')
import django
django.setup()
from django.template.loader import render_to_string

catalogue = {'slug': 'demo', 'taux': '2500', 'disponible': True, 'services': [
    {'id': 1, 'nom': 'Tresses <test>', 'categorie': 'Tresses', 'public': 'FEMME_ADULTE', 'prix': '15000', 'devise': 'CDF', 'prix_convertis': {'CDF': '15000', 'USD': '6'}},
    {'id': 2, 'nom': 'Coupe homme', 'categorie': 'Coupes', 'public': 'HOMME_ADULTE', 'prix': '10', 'devise': 'USD', 'prix_convertis': {'CDF': '25000', 'USD': '10'}},
    {'id': 3, 'nom': 'Locks', 'categorie': 'Locks', 'public': 'FILLE', 'prix': None, 'devise': 'CDF', 'prix_convertis': {'CDF': None, 'USD': None}}]}
salon = SimpleNamespace(nom='Salon de test', slug='demo', description='Données fictives', adresse='Kinshasa',
                        telephone='+243812345678', logo=None, latitude=None, longitude=None, horaires={})
services = [SimpleNamespace(pk=row['id'], prix=row['prix'], devise_prix=row['devise'],
            coiffure=SimpleNamespace(nom=row['nom'], symbole='✂', categorie='Coiffure', public='', photo=None, photo_generee=False))
            for row in catalogue['services']]
if mode == 'closed':
    catalogue['disponible'] = False
    catalogue['taux'] = None
    for row in catalogue['services']:
        row['prix_convertis'] = {'CDF': row['prix'] if row['devise'] == 'CDF' else None, 'USD': row['prix'] if row['devise'] == 'USD' else None}
html = render_to_string('client/index.html', {'salon': salon, 'prestations': services, 'commandes_disponibles': mode != 'closed',
                        'commande_catalogue': catalogue, 'csrf_token': 'fixture-csrf'})
html = html.replace('/assets/', (ROOT / 'frontend/assets').as_uri() + '/')
bootstrap = '<script>window.OWNER_FIXTURE={catalogue:[]};</script>'
if mode != 'normal':
    bootstrap += '<script>window.CLIENT_MODE=' + json.dumps(mode) + ';try{sessionStorage.setItem("salonpro-client:demo", JSON.stringify({people:[{id:"me",nom:"Moi",services:[1]},{id:"relative",nom:"Amina",services:[1,2]}],active:"relative",currency:"USD"}));}catch{}</script>'
bootstrap += '<script>' + (ROOT / ('tools/client_order_scenario.js' if mode == 'normal' else 'tools/client_draft_scenario.js')).read_text(encoding='utf-8') + '</script>'
html = html.replace('<head>', '<head>' + bootstrap, 1)
path = ROOT / ('tools/previews/owner-browser-client.html' if mode == 'normal' else f'tools/previews/client-{mode}.html')
path.write_text(html, encoding='utf-8')
print(path)
