"""Vérifie les interactions OTP → rôle coiffeur → profil WhatsApp, avec API fictive."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.test_settings')
import django
django.setup()
from django.template.loader import render_to_string

mock = r"""
window.ownerBrowserErrors = []; window.ownerRequests = []; window.OWNER_FIXTURE = {catalogue: []};
window.authFixture = {email: 'demo@example.fr', role: '', photo_url: null, telephones: []};
window.location.assign = path => { window.authRedirect = path; };
window.location.replace = path => { window.authRedirect = path; };
window.fetch = async (path, options = {}) => {
  const body = typeof options.body === 'string' ? JSON.parse(options.body) : options.body instanceof FormData ? Object.fromEntries(options.body) : null;
  ownerRequests.push({path, body, headers: options.headers});
  let data;
  if (path === '/api/auth/configuration/') data = {csrf_token: 'fresh-security', otp_code_length: 6, google_client_id: ''};
  else if (path === '/api/auth/moi/') return {ok: false, status: 403, json: async () => ({succes: false})};
  else if (path === '/api/auth/otp/demander/') data = {challenge_id: 'fake-challenge', renvoi_dans: 60};
  else if (path === '/api/auth/otp/verifier/') data = {utilisateur: authFixture, choix_role_requis: true, profil_requis: false};
  else if (path === '/api/auth/role/') {
    authFixture.role = body.role; data = {utilisateur: authFixture, choix_role_requis: false, profil_requis: true};
  } else if (path === '/api/auth/profil/coiffeur/') {
    Object.assign(authFixture, {nom: body.nom, prenom: body.prenom, telephones: JSON.parse(body.telephones), photo_url: '/api/auth/profil/photo/'});
    data = {utilisateur: authFixture, profil_requis: false, redirection: '/coiffeur/'};
  } else throw new Error('Unexpected auth API: ' + path);
  return {ok: true, status: 200, json: async () => ({succes: true, donnees: data})};
};
"""
scenario = r"""
window.addEventListener('load', async () => {
  const results = [], wait = () => new Promise(resolve => setTimeout(resolve, 80)), el = id => document.getElementById(id);
  const assert = (condition, name) => { if (!condition) throw new Error(name); results.push(name); };
  const submit = id => el(id).dispatchEvent(new Event('submit', {bubbles: true, cancelable: true}));
  let failure = null;
  try {
    await wait(); assert(!el('request-code').disabled, 'Authentication server initializes');
    el('email').value = 'demo@example.fr'; submit('email-form'); await wait();
    assert(!el('otp-step').hidden, 'Email starts six-digit OTP flow');
    el('otp-code').value = '123456'; el('otp-code').dispatchEvent(new Event('input')); await wait();
    assert(!el('role-step').hidden, 'Six digits automatically authenticate and show role choice');
    document.querySelector('[data-role="COIFFEUR"]').click(); await wait();
    assert(!el('profile-step').hidden && el('profile-space').textContent.includes('COIFFEUR'), 'Coiffeur role opens own identity form');
    assert(el('add-phone').hidden && el('profile-phones').children.length === 1 && el('phone-help').textContent.includes('WhatsApp'), 'Single WhatsApp field with country-code guidance');
    el('profile-nom').value = 'Kasongo'; el('profile-post-nom').value = 'Mbuyi'; el('profile-prenom').value = 'Jean'; el('profile-birth').value = '1998-05-12';
    el('profile-phones').querySelector('input').value = '0812345678';
    const photo = new File(['fixture'], 'portrait.png', {type: 'image/png'});
    if (document.__simulatedDOM) { el('profile-photo').files = [photo]; el('profile-photo').value = 'portrait.png'; }
    else { const transfer = new DataTransfer(); transfer.items.add(photo); el('profile-photo').files = transfer.files; }
    el('profile-photo').dispatchEvent(new Event('change', {bubbles: true})); submit('profile-form'); await wait();
    const request = ownerRequests.find(row => row.path === '/api/auth/profil/coiffeur/');
    assert(request?.body.photo.name === 'portrait.png' && request.body.telephones === '["0812345678"]' && request.headers['X-CSRFToken'] === 'fresh-security', 'Coiffeur profile sends photo, WhatsApp and renewed CSRF token');
    assert(window.authRedirect === '/coiffeur/', 'Completed coiffeur profile opens salon-code screen');
  } catch (error) { failure = error.message; }
  const output = document.createElement('pre'); output.id = 'owner-check-result';
  output.textContent = JSON.stringify({status: failure ? 'failed' : 'passed', checks: results, failure}); document.body.append(output);
});
"""
html = render_to_string('index.html').replace('/assets/', (ROOT / 'frontend/assets').as_uri() + '/')
html = html.replace('<head>', '<head><script>' + mock + '</script>', 1)
html = html.replace('</body>', '<script>' + scenario + '</script></body>', 1)
path = ROOT / 'tools/previews/coiffeur-auth.html'
path.write_text(html, encoding='utf-8')
print(path)
