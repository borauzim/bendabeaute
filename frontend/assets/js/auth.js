'use strict';
const element = (id) => document.getElementById(id);
let csrfToken = '';
let challengeId = '';
let currentEmail = '';
let resendAt = 0;
let busy = false;
let profileRole = 'PROPRIETAIRE';
let sendingOTP = false;
let codeLength = 6;
let resendDelay = 60;
const codeInput = element('otp-code');

function configureCodeInput(length) {
  codeLength = length;
  codeInput.minLength = length;
  codeInput.maxLength = length;
  codeInput.pattern = `[0-9]{${length}}`;
  codeInput.placeholder = '0'.repeat(length);
}
configureCodeInput(codeLength);

function showStatus(message, error = false) {
  element('status').textContent = message;
  element('status').classList.toggle('error', error);
  element('status').hidden = !message;
  if (message && error) element('status').scrollIntoView({block: 'nearest'});
}
function showStep(step) {
  ['email', 'otp', 'role', 'profile'].forEach((name) => { element(`${name}-step`).hidden = name !== step; });
  element('auth-intro').hidden = step !== 'email';
  document.querySelector('.auth-card').classList.toggle('profile-open', step === 'profile');
}
async function api(path, data) {
  const options = {credentials: 'same-origin', headers: {'Accept': 'application/json'}};
  if (data !== undefined) {
    options.method = 'POST';
    options.headers['X-CSRFToken'] = csrfToken;
    if (data instanceof FormData) {
      options.body = data;
    } else {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(data);
    }
  }
  const response = await fetch(`/api/auth/${path}/`, options);
  const result = await response.json().catch(() => { throw new Error('Réponse indisponible. Veuillez réessayer.'); });
  if (!response.ok || !result.succes) {
    const error = new Error(result.message || 'La demande a échoué.');
    error.code = result.erreur?.code;
    const details = result.erreur?.details;
    if (details && typeof details === 'object') {
      const labels = {nom: 'Nom', post_nom: 'Post-nom', prenom: 'Prénom', date_naissance: 'Date de naissance', telephones: 'Téléphones', photo: 'Photo'};
      error.message = Object.entries(details).map(([field, messages]) =>
        `${labels[field] || field} : ${Array.isArray(messages) ? messages.join(' ') : messages}`).join(' · ');
    }
    throw error;
  }
  return result.donnees;
}
async function action(callback) {
  if (busy) return;
  busy = true;
  const buttons = [...document.querySelectorAll('button')];
  const disabled = buttons.map((button) => button.disabled);
  buttons.forEach((button) => { button.disabled = true; });
  showStatus('');
  try { await callback(); }
  catch (error) { showStatus(error instanceof TypeError ? 'Connexion au serveur impossible. Vérifiez votre réseau.' : error.message, true); }
  finally {
    busy = false;
    buttons.forEach((button, index) => { button.disabled = disabled[index]; });
    updateResend();
    updatePhoneButtons();
  }
}
async function refreshSecurity() {
  const config = await api('configuration');
  csrfToken = config.csrf_token;
  configureCodeInput(config.otp_code_length || 6);
  resendDelay = config.otp_resend_delay || 60;
  return config;
}
async function routeSession(data) {
  // Django renouvelle le jeton CSRF après login().
  await refreshSecurity();
  if (data.choix_role_requis) { showStep('role'); element('role-title').scrollIntoView({block: 'nearest'}); }
  else if (data.profil_requis) { fillProfile(data.utilisateur); showStep('profile'); element('profile-title').scrollIntoView({block: 'nearest'}); }
  else if (['/proprietaire/', '/proprietaire/configuration/', '/coiffeur/', '/administration/'].includes(data.redirection)) window.location.assign(data.redirection);
}
function updateResend() {
  const seconds = Math.max(0, Math.ceil((resendAt - Date.now()) / 1000));
  element('resend-code').disabled = busy || !currentEmail || seconds > 0;
  element('resend-code').textContent = sendingOTP ? 'Envoi en cours…' : seconds ? `Renvoyer un code dans ${seconds} s` : 'Renvoyer un code';
}
async function requestOTP(isResend = false) {
  const button = element(isResend ? 'resend-code' : 'request-code');
  const label = button.textContent;
  sendingOTP = true;
  button.textContent = 'Envoi en cours…';
  try {
    const result = await api('otp/demander', {email: currentEmail});
    challengeId = result.challenge_id;
    const validity = result.expire_dans || 900;
    element('otp-validity').textContent = validity % 60 === 0 ? `${validity / 60} minutes` : `${validity} secondes`;
    resendAt = Date.now() + (result.renvoi_dans || resendDelay) * 1000;
    element('otp-email').textContent = currentEmail;
    codeInput.value = '';
    codeInput.setCustomValidity('');
    showStep('otp');
    showStatus(isResend
      ? 'Un nouveau code est envoyé. Utilisez le dernier email reçu : le code précédent ne fonctionne plus.'
      : 'Votre code est envoyé. Pensez à vérifier les courriers indésirables.');
    codeInput.focus();
  } catch (error) {
    if (error.code === 'email_indisponible') {
      challengeId = '';
      codeInput.value = '';
      resendAt = Date.now() + resendDelay * 1000;
    }
    if (error.code === 'limite_demandes') resendAt = Date.now() + resendDelay * 1000;
    throw error;
  } finally {
    sendingOTP = false;
    button.textContent = label;
  }
}

element('email-form').addEventListener('submit', (event) => {
  event.preventDefault();
  currentEmail = element('email').value.trim().toLowerCase();
  action(requestOTP);
});
async function verifyOTP() {
  if (busy || !challengeId || element('otp-step').hidden || codeInput.value.length !== codeLength) return;
  const code = codeInput.value;
  codeInput.readOnly = true;
  element('otp-form').setAttribute('aria-busy', 'true');
  try {
    await action(async () => {
      showStatus('V\u00e9rification du code\u2026');
      const session = await api('otp/verifier', {challenge_id: challengeId, code});
      showStatus('');
      await routeSession(session);
    });
  } finally {
    codeInput.readOnly = false;
    element('otp-form').removeAttribute('aria-busy');
    if (!element('otp-step').hidden) {
      codeInput.focus();
      codeInput.select();
    }
  }
}
codeInput.addEventListener('input', () => {
  codeInput.value = codeInput.value.replace(/[^0-9]/g, '').slice(0, codeLength);
  codeInput.setCustomValidity('');
  if (codeInput.value.length === codeLength) verifyOTP();
});
element('otp-form').addEventListener('submit', (event) => {
  event.preventDefault();
  if (codeInput.value.length !== codeLength) {
    codeInput.setCustomValidity(`Saisissez les ${codeLength} chiffres du code re\u00e7u.`);
    codeInput.reportValidity();
    return;
  }
  verifyOTP();
});

element('resend-code').addEventListener('click', () => {
  if (busy || Date.now() < resendAt || !currentEmail) return;
  action(() => requestOTP(true));
});
element('change-email').addEventListener('click', () => { challengeId = ''; showStep('email'); showStatus(''); element('email').focus(); });
document.querySelectorAll('[data-role]').forEach((button) => {
  button.addEventListener('click', () => action(async () => routeSession(await api('role', {role: button.dataset.role}))));
});
setInterval(updateResend, 1000);

let phoneCounter = 0;
let previewURL = null;
const phoneList = element('profile-phones');
const photoInput = element('profile-photo');
const birthInput = element('profile-birth');
const today = new Date();
birthInput.max = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;

function updatePhoneButtons() {
  const rows = [...phoneList.querySelectorAll('.phone-row')];
  rows.forEach((row, index) => {
    row.querySelector('label').textContent = profileRole === 'COIFFEUR' ? 'Votre numéro WhatsApp' : index === 0 ? 'Numéro principal' : `Autre numéro ${index}`;
    const remove = row.querySelector('button');
    remove.hidden = rows.length === 1;
    remove.disabled = busy;
    remove.setAttribute('aria-label', `Supprimer le numéro ${index + 1}`);
  });
  element('add-phone').hidden = profileRole === 'COIFFEUR';
  element('add-phone').disabled = busy || rows.length >= (profileRole === 'COIFFEUR' ? 1 : 10);
}
function addPhone(value = '') {
  if (phoneList.children.length >= (profileRole === 'COIFFEUR' ? 1 : 10)) return;
  const row = document.createElement('div');
  row.className = 'phone-row';
  const field = document.createElement('div');
  const label = document.createElement('label');
  const input = document.createElement('input');
  input.id = `profile-phone-${++phoneCounter}`;
  input.name = 'telephone';
  input.type = 'tel';
  input.autocomplete = 'tel';
  input.maxLength = 30;
  input.placeholder = '+243 812 345 678';
  input.required = true;
  input.value = value;
  input.setAttribute('aria-describedby', 'phone-help');
  label.htmlFor = input.id;
  field.append(label, input);
  const remove = document.createElement('button');
  remove.type = 'button';
  remove.className = 'remove-phone';
  remove.textContent = '×';
  remove.addEventListener('click', () => {
    if (busy) return;
    row.remove();
    updatePhoneButtons();
    phoneList.querySelector('input').focus();
  });
  row.append(field, remove);
  phoneList.append(row);
  updatePhoneButtons();
  return input;
}
function fillProfile(user) {
  profileRole = user.role;
  element('profile-space').textContent = profileRole === 'COIFFEUR' ? 'ESPACE COIFFEUR · VOTRE PROFIL' : 'ESPACE PROPRIÉTAIRE · VOTRE PROFIL';
  document.querySelector('.phone-fieldset legend').textContent = profileRole === 'COIFFEUR' ? 'Votre contact WhatsApp' : 'Numéros de téléphone';
  element('phone-help').textContent = profileRole === 'COIFFEUR' ? 'Utilisez le numéro sur lequel vous recevez vos messages WhatsApp, avec son indicatif (ex. +243812345678), ou votre numéro congolais commençant par 0. Votre salon pourra vous contacter sur ce numéro.' : 'Indiquez au moins un numéro, avec l’indicatif si nécessaire. Le premier sera votre numéro principal.';
  element('profile-email').textContent = user.email;
  element('profile-nom').value = user.nom || '';
  element('profile-post-nom').value = user.post_nom || '';
  element('profile-prenom').value = user.prenom || '';
  birthInput.value = user.date_naissance || '';
  phoneList.replaceChildren();
  const numbers = user.telephones?.length ? user.telephones : [user.telephone || ''];
  (profileRole === 'COIFFEUR' ? numbers.slice(0, 1) : numbers).forEach(number => addPhone(number));
  photoInput.required = !user.photo_url;
  const preview = element('profile-photo-preview');
  if (user.photo_url) {
    preview.src = user.photo_url;
    preview.hidden = false;
    element('profile-photo-placeholder').hidden = true;
  }
}
element('add-phone').addEventListener('click', () => { if (!busy) addPhone()?.focus(); });
photoInput.addEventListener('change', () => {
  const photo = photoInput.files[0];
  photoInput.setCustomValidity('');
  if (photo && (photo.size > 5 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(photo.type))) {
    photoInput.setCustomValidity('Choisissez une photo JPEG, PNG ou WebP de 5 Mo maximum.');
    photoInput.reportValidity();
    return;
  }
  if (previewURL) { URL.revokeObjectURL(previewURL); previewURL = null; }
  const preview = element('profile-photo-preview');
  if (photo) {
    previewURL = URL.createObjectURL(photo);
    preview.src = previewURL;
    preview.hidden = false;
    element('profile-photo-placeholder').hidden = true;
  } else {
    preview.removeAttribute('src');
    preview.hidden = true;
    element('profile-photo-placeholder').hidden = false;
  }
});
element('profile-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const inputs = [...phoneList.querySelectorAll('input')];
  const numbers = inputs.map(input => input.value.trim());
  for (const input of inputs) {
    const normalized = input.value.replace(/[\s().-]/g, '');
    if (!/^\+?[0-9]{7,15}$/.test(normalized)) {
      showStatus('Téléphone : utilisez de 7 à 15 chiffres, avec un indicatif + si nécessaire.', true);
      input.focus();
      return;
    }
  }
  const data = new FormData(form);
  data.delete('telephone');
  data.set('telephones', JSON.stringify(numbers));
  if (!photoInput.files.length) data.delete('photo');
  action(async () => {
    const button = element('save-profile');
    const label = button.textContent;
    button.textContent = 'Enregistrement en cours…';
    try { await routeSession(await api(profileRole === 'COIFFEUR' ? 'profil/coiffeur' : 'profil', data)); }
    finally { button.textContent = label; }
  });
});
element('profile-logout').addEventListener('click', () => action(async () => {
  await api('deconnexion', {});
  window.location.replace('/');
}));

function setupGoogle(config) {
  if (!config.google_client_id) {
    element('google-info').textContent = 'La connexion Google sera bientôt disponible.';
    return;
  }
  const script = document.createElement('script');
  script.src = 'https://accounts.google.com/gsi/client';
  script.async = true;
  script.onload = () => {
    google.accounts.id.initialize({
      client_id: config.google_client_id, nonce: config.google_nonce,
      callback: (response) => action(async () => routeSession(await api('google', {credential: response.credential}))),
      auto_select: false,
    });
    google.accounts.id.renderButton(element('google-button'), {theme: 'outline', size: 'large', text: 'continue_with', locale: 'fr', shape: 'pill'});
    element('google-placeholder').hidden = true;
    element('google-info').hidden = true;
  };
  script.onerror = () => { element('google-info').textContent = 'Google est indisponible. Connectez-vous avec votre email.'; };
  document.head.appendChild(script);
}
(async () => {
  try {
    const config = await refreshSecurity();
    const response = await fetch('/api/auth/moi/', {credentials: 'same-origin'});
    if (response.ok) {
      const result = await response.json();
      await routeSession(result.donnees);
    } else if (response.status !== 403 && response.status !== 401) {
      throw new Error('Le serveur est temporairement indisponible.');
    }
    element('request-code').disabled = false;
    setupGoogle(config);
  } catch (error) {
    showStatus('Le serveur est indisponible. Rechargez la page pour réessayer.', true);
    element('google-info').textContent = 'Connexion au serveur nécessaire.';
  }
})();
