'use strict';
(() => {
  const el = id => document.getElementById(id);
  const stages = [...document.querySelectorAll('[data-wizard-step]')];
  const form = el('salon-form');
  const requestedCatalogueEdit = new URLSearchParams(window.location.search).get('catalogue') === '1';
  const editingCatalogue = () => requestedCatalogueEdit && Boolean(state.salon?.configuration_terminee);
  let csrf = '';
  let state = {salon: null, catalogue: []};
  let step = 1;
  let busy = true;
  let coordinates = null;
  let objectURL = null;
  const catalogueChoices = new Map();
  let catalogueGender = 'femmes';
  function status(message, error = false) {
    el('wizard-status').hidden = !message;
    el('wizard-status').textContent = message;
    el('wizard-status').classList.toggle('error', error);
    if (message && error) el('wizard-status').scrollIntoView({block: 'nearest'});
  }
  function flatten(value) {
    if (Array.isArray(value)) return value.map(flatten).join(' ');
    if (value && typeof value === 'object') return Object.entries(value).map(([key, item]) => `${key}: ${flatten(item)}`).join(' · ');
    return String(value);
  }
  async function api(path, body) {
    const options = {credentials: 'same-origin', headers: {'Accept': 'application/json'}};
    if (body !== undefined) {
      options.method = 'POST';
      options.headers['X-CSRFToken'] = csrf;
      if (body instanceof FormData) options.body = body;
      else { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(body); }
    }
    const response = await fetch(path, options);
    const result = await response.json();
    if (!response.ok || !result.succes) throw new Error(result.erreur?.details ? flatten(result.erreur.details) : result.message || 'La demande a échoué.');
    return result.donnees;
  }
  function progress(done = false) {
    document.querySelector('.wizard-milestones').style.display = editingCatalogue() ? 'none' : '';
    if (editingCatalogue() && !done) { el('wizard-step-label').textContent = 'Modifier mes coiffures'; el('wizard-progress').value = 5; return; }
    el('wizard-step-label').textContent = done ? '5 étapes terminées' : `Étape ${step} sur 5`;
    el('wizard-progress').value = done ? 5 : step - 1;
    document.querySelectorAll('.wizard-milestones li').forEach((item, index) => {
      item.classList.toggle('done', done || index + 1 < step);
      item.classList.toggle('current', !done && index + 1 === step);
      if (!done && index + 1 === step) item.setAttribute('aria-current', 'step'); else item.removeAttribute('aria-current');
    });
  }
  function showStep(focus = false) {
    document.body.classList.toggle('catalogue-active', step === 4 && !form.hidden);
    stages.forEach(stage => {
      stage.hidden = Number(stage.dataset.wizardStep) !== step;
      stage.disabled = busy || stage.hidden;
    });
    el('wizard-back').hidden = step === 1 || editingCatalogue();
    el('catalogue-back-link').hidden = !editingCatalogue();
    el('wizard-back').disabled = busy;
    el('wizard-next').disabled = busy;
    el('wizard-next').textContent = busy ? 'Enregistrement…' : editingCatalogue() ? 'Enregistrer mon catalogue →' : step === 5 ? 'Créer mon salon →' : step === 4 ? 'Vérifier mon salon →' : 'Continuer →';
    if (step === 5) review();
    progress();
    if (focus) {
      const title = stages[step - 1].querySelector('h1');
      title.tabIndex = -1;
      title.focus({preventScroll: true});
      window.scrollTo({top: 0, behavior: 'instant'});
    }
  }
  function updateSelectAll() {
    const visible = [...catalogueChoices.values()].filter(({row}) => !row.hidden);
    el('catalogue-select-all').disabled = !visible.some(({checkbox}) => !checkbox.checked);
  }
  el('catalogue-select-all').addEventListener('click', () => {
    if (busy) return;
    catalogueChoices.forEach(({checkbox, row}) => {
      if (!row.hidden) checkbox.checked = true;
    });
    updateSelection();
  });
  function updateSelection() {
    let count = 0;
    catalogueChoices.forEach(({checkbox, row}) => {
      row.classList.toggle('selected', checkbox.checked);
      if (checkbox.checked) count++;
    });
    el('selection-count').textContent = `${count} coiffure${count > 1 ? 's' : ''} sélectionnée${count > 1 ? 's' : ''}`;
    updateSelectAll();
  }
  function catalogue() {
    const root = el('master-catalogue');
    const selected = new Set((state.salon?.prestations || []).map(item => item.coiffure.id));
    root.replaceChildren();
    catalogueChoices.clear();
    state.catalogue.forEach(item => {
      const row = document.createElement('article');
      row.className = 'catalogue-choice';
      row.dataset.public = item.public || '';
      row.dataset.search = `${item.nom} ${item.categorie}`.toLocaleLowerCase('fr').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
      if (item.photo_url) {
        const photo = document.createElement('img'); photo.className = 'coiffure-photo'; photo.src = item.photo_url; photo.alt = `Modèle ${item.nom}`; photo.loading = 'lazy'; photo.decoding = 'async'; row.append(photo);
      }
      const label = document.createElement('label');
      label.className = 'catalogue-select';
      const icon = document.createElement('span');
      icon.className = 'catalogue-symbol'; icon.textContent = item.symbole; icon.setAttribute('aria-hidden', 'true');
      const text = document.createElement('span');
      const name = document.createElement('strong'); name.textContent = item.nom;
      const category = document.createElement('small'); category.textContent = `${item.categorie}${item.public ? ' · ' + ({FEMME_ADULTE: 'Femmes adultes', FILLE: 'Filles', HOMME_ADULTE: 'Hommes adultes', GARCON: 'Garçons'}[item.public] || '') : ''}`;
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox'; checkbox.checked = selected.has(item.id); checkbox.setAttribute('aria-label', `Sélectionner ${item.nom}`);
      text.append(name, category); label.append(icon, text, checkbox);
      const description = document.createElement('p'); description.textContent = item.description;
      row.append(label, description); root.append(row);
      catalogueChoices.set(item.id, {checkbox, row});
      checkbox.addEventListener('change', updateSelection);
    });
    updateSelection(); filterCatalogue();
  }
  function filterCatalogue() {
    const publicValue = el('catalogue-public').value;
    const words = el('catalogue-search').value.trim().toLocaleLowerCase('fr').normalize('NFD').replace(/[\u0300-\u036f]/g, '').split(/\s+/).filter(Boolean);
    let shown = 0;
    catalogueChoices.forEach(({row}) => {
      const audience = row.dataset.public;
      // Les prestations générales restent disponibles dans les deux catégories.
      const genderMatches = !audience || (catalogueGender === 'femmes' ? ['FEMME_ADULTE', 'FILLE'] : ['HOMME_ADULTE', 'GARCON']).includes(audience);
      const ageMatches = !publicValue || !audience || (publicValue === 'adultes' ? ['FEMME_ADULTE', 'HOMME_ADULTE'] : ['FILLE', 'GARCON']).includes(audience);
      row.hidden = !(genderMatches && ageMatches && words.every(word => row.dataset.search.includes(word)));
      if (!row.hidden) shown++;
    });
    updateSelectAll();
    el('catalogue-empty').hidden = shown !== 0;
    document.querySelector('.catalogue-scroll').scrollTop = 0;
    el('catalogue-results').textContent = `${shown} coiffure${shown > 1 ? 's' : ''} affichée${shown > 1 ? 's' : ''}`;
  }
  document.querySelectorAll('[data-catalogue-gender]').forEach(button => {
    button.addEventListener('click', () => {
      catalogueGender = button.dataset.catalogueGender;
      document.querySelectorAll('[data-catalogue-gender]').forEach(choice => {
        choice.setAttribute('aria-pressed', String(choice.dataset.catalogueGender === catalogueGender));
      });
      filterCatalogue();
    });
  });
  el('catalogue-public').addEventListener('change', filterCatalogue);
  el('catalogue-search').addEventListener('input', filterCatalogue);
  function locationMode() {
    const gps = form.querySelector('[name="location-mode"]:checked').value === 'gps';
    el('gps-controls').hidden = !gps;
    el('salon-address').required = !gps;
    el('address-label').textContent = gps ? 'Préciser l’adresse (facultatif)' : 'Adresse complète';
  }
  function loadFields() {
    const salon = state.salon;
    const trialNote = el('wizard-trial-note');
    if (trialNote) {
      trialNote.replaceChildren();
      if (!salon || salon.essai_eligible) {
        const strong = document.createElement('strong');
        strong.textContent = '7 jours d’essai gratuit';
        trialNote.append(strong, document.createTextNode(', puis 10 000 FC par mois ou 100 000 FC par an pour continuer à utiliser Benda Beauté. Aucun prélèvement automatique.'));
      } else {
        trialNote.textContent = 'Ce salon ne bénéficie pas d’essai gratuit : après sa création, un abonnement payant sera nécessaire pour utiliser les outils de gestion.';
      }
    }
    if (salon) {
      el('salon-name').value = salon.etape_configuration >= 2 ? salon.nom : '';
      el('salon-address').value = salon.adresse || '';
      if (salon.logo_url) {
        el('salon-logo').required = false;
        el('salon-logo-preview').src = salon.logo_url;
        el('salon-logo-preview').hidden = false;
        el('salon-logo-placeholder').hidden = true;
      }
      if (salon.latitude !== null && salon.longitude !== null) {
        coordinates = {latitude: salon.latitude, longitude: salon.longitude};
        form.querySelector('[name="location-mode"][value="gps"]').checked = true;
        el('gps-status').textContent = `Position enregistrée : ${salon.latitude}, ${salon.longitude}`;
      }
    }
    locationMode(); catalogue();
  }
  function review() {
    const salon = state.salon;
    const root = el('salon-review'); root.replaceChildren();
    if (!salon) return;
    const identity = document.createElement('div'); identity.className = 'review-identity';
    const image = document.createElement('img'); image.src = salon.logo_url; image.alt = 'Logo de votre salon'; image.width = 64; image.height = 64;
    const text = document.createElement('div'); const title = document.createElement('h2'); title.textContent = salon.nom;
    const address = document.createElement('p'); address.textContent = salon.adresse || `Position GPS : ${salon.latitude}, ${salon.longitude}`;
    text.append(title, address); identity.append(image, text); root.append(identity);
    const counts = {hommes: 0, femmes: 0, generales: 0};
    salon.prestations.forEach(({coiffure}) => {
      if (['HOMME_ADULTE', 'GARCON'].includes(coiffure.public)) counts.hommes++;
      else if (['FEMME_ADULTE', 'FILLE'].includes(coiffure.public)) counts.femmes++;
      else counts.generales++;
    });
    const parts = [
      `${counts.hommes} coiffure${counts.hommes > 1 ? 's' : ''} hommes`,
      `${counts.femmes} coiffure${counts.femmes > 1 ? 's' : ''} femmes`,
    ];
    if (counts.generales) parts.push(`${counts.generales} prestation${counts.generales > 1 ? 's' : ''} g\u00e9n\u00e9rale${counts.generales > 1 ? 's' : ''}`);
    const summary = document.createElement('p');
    summary.className = 'wizard-tip';
    summary.textContent = `Vous avez s\u00e9lectionn\u00e9 ${parts.length === 2 ? parts.join(' et ') : parts.slice(0, -1).join(', ') + ' et ' + parts.at(-1)}.`;
    root.append(summary);
  }
  function ready() {
    document.body.classList.remove('catalogue-active');
    form.hidden = true; el('salon-ready').hidden = false; status('');
    el('ready-name').textContent = state.salon.nom;
    el('salon-join-code').textContent = state.salon.code_coiffeurs;
    el('ready-public-link').href = state.salon.url_publique;
    el('salon-qr').src = '/api/salons/configuration/qr/?affiche=1';
    const subscriptionNote = el('ready-subscription-note');
    if (subscriptionNote) {
      subscriptionNote.hidden = Boolean(state.salon.essai_eligible);
      subscriptionNote.textContent = 'Ce salon est créé sans période d’essai. Son espace restera en lecture seule jusqu’à l’activation de son abonnement.';
    }
    el('wizard-progress-note').textContent = 'Votre salon est créé';
    progress(true);
  }
  el('salon-logo').addEventListener('change', () => {
    const file = el('salon-logo').files[0]; el('salon-logo').setCustomValidity('');
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
      el('salon-logo').setCustomValidity('Choisissez un logo JPEG, PNG ou WebP de 5 Mo maximum.'); el('salon-logo').reportValidity(); return;
    }
    if (objectURL) URL.revokeObjectURL(objectURL);
    objectURL = URL.createObjectURL(file); el('salon-logo-preview').src = objectURL;
    el('salon-logo-preview').hidden = false; el('salon-logo-placeholder').hidden = true;
  });
  form.querySelectorAll('[name="location-mode"]').forEach(input => input.addEventListener('change', locationMode));
  el('locate-salon').addEventListener('click', () => {
    if (!navigator.geolocation) { el('gps-status').textContent = 'La localisation est indisponible. Vous pouvez saisir votre adresse.'; return; }
    el('locate-salon').disabled = true; el('wizard-next').disabled = true;
    el('gps-status').textContent = 'Recherche de votre position…';
    navigator.geolocation.getCurrentPosition(position => {
      coordinates = {latitude: position.coords.latitude.toFixed(7), longitude: position.coords.longitude.toFixed(7)};
      el('gps-status').textContent = `Position récupérée. Précision estimée : ±${Math.round(position.coords.accuracy)} m.`;
      el('gps-map').href = `https://www.openstreetmap.org/?mlat=${coordinates.latitude}&mlon=${coordinates.longitude}#map=17/${coordinates.latitude}/${coordinates.longitude}`;
      el('gps-map').hidden = false; el('locate-salon').disabled = false; el('wizard-next').disabled = busy;
    }, error => {
      el('gps-status').textContent = error.code === 1 ? 'Autorisation refusée. Saisissez votre adresse ou autorisez la localisation dans votre navigateur.' : 'Position indisponible. Réessayez ou saisissez votre adresse.';
      el('locate-salon').disabled = false; el('wizard-next').disabled = busy;
    }, {enableHighAccuracy: true, timeout: 10000, maximumAge: 30000});
  });
  el('wizard-back').addEventListener('click', () => { if (!busy && step > 1) { step--; status(''); showStep(true); } });
  form.addEventListener('submit', async event => {
    event.preventDefault(); if (busy || !form.reportValidity()) return;
    status(''); let body;
    if (step === 1) {
      if (!el('salon-logo').files.length && state.salon?.logo_url) { step++; showStep(true); return; }
      body = new FormData(); body.append('etape', 'logo'); body.append('logo', el('salon-logo').files[0]);
    } else if (step === 2) body = {etape: 'nom', nom: el('salon-name').value.trim()};
    else if (step === 3) {
      const mode = form.querySelector('[name="location-mode"]:checked').value;
      if (mode === 'gps' && !coordinates) { status('Récupérez votre position ou choisissez la saisie d’adresse.', true); return; }
      body = {etape: 'localisation', mode, adresse: el('salon-address').value.trim(), ...(mode === 'gps' ? coordinates : {})};
    } else if (step === 4) {
      const prestations = [...catalogueChoices].filter(([, item]) => item.checkbox.checked).map(([id, item]) => ({coiffure_id: id}));
      if (!prestations.length) { status('Choisissez au moins une coiffure.', true); return; }
      body = {etape: 'catalogue', prestations};
    } else body = {etape: 'finaliser'};
    busy = true; showStep();
    try {
      state = await api('/api/salons/configuration/', body);
      if (state.salon.configuration_terminee) { if (editingCatalogue()) el('ready-title').textContent = 'Votre catalogue est mis à jour !'; ready(); } else { step++; }
    } catch (error) { status(error.message, true); }
    finally { busy = false; if (!form.hidden && (editingCatalogue() || !state.salon?.configuration_terminee)) showStep(true); }
  });
  el('share-join-code').addEventListener('click', () => {
    window.SalonProCodeSharing.whatsapp(state.salon?.code_coiffeurs, state.salon?.nom);
  });
  el('copy-join-code').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(state.salon.code_coiffeurs); status('Code copié. Transmettez-le uniquement à vos coiffeurs.'); }
    catch { status('Sélectionnez le code affiché pour le copier manuellement.'); }
  });
  el('wizard-logout').addEventListener('click', async () => {
    try { await api('/api/auth/deconnexion/', {}); window.location.replace('/'); } catch (error) { status(error.message, true); }
  });
  (async () => {
    try {
      csrf = (await api('/api/auth/configuration/')).csrf_token;
      state = await api('/api/salons/configuration/');
      loadFields(); busy = false; status('');
      if (editingCatalogue()) { step = 4; showStep(); }
      else if (state.salon?.configuration_terminee) ready();
      else { step = Math.min((state.salon?.etape_configuration || 0) + 1, 5); showStep(); }
    } catch (error) { status(error.message || 'Chargement impossible. Rechargez la page.', true); }
  })();
})();
