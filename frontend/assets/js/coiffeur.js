'use strict';
(() => {
  const el = id => document.getElementById(id);
  if (!el('hair-workspace')) return;
  let state = null, catalogue = [], orders = null, activity = null, next = [], csrf = '';
  let loadingState = false, loadingOrders = false, loadingActivity = false, joinBusy = false, profileFilled = false;
  let orderPage = 1, revenuePage = 1, currentSalon = null, currency = 'CDF';
  try { currency = localStorage.getItem('salonpro-coiffeur-currency') === 'USD' ? 'USD' : 'CDF'; } catch {}
  const labels = {EN_ATTENTE: 'À commencer', EN_COURS: 'En cours', TERMINEE: 'Terminée', ANNULEE: 'Annulée', REFUSEE: 'Refusée'};
  const unit = () => currency === 'USD' ? '$' : 'FC';
  const format = value => new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 2}).format(value);
  const money = (cdf, usd) => `${format(currency === 'USD' ? usd : cdf)} ${unit()}`;
  const node = (tag, text = '', cls = '') => { const n = document.createElement(tag); n.textContent = text; n.className = cls; return n; };
  function feedback(id, text = '', error = false) {
    const box = el(id); box.textContent = text; box.classList.toggle('error', error);
    box.setAttribute('role', error ? 'alert' : 'status'); box.setAttribute('aria-live', error ? 'assertive' : 'polite');
    if (id === 'status') box.hidden = !text;
  }
  async function api(path, method = 'GET', data) {
    if (method !== 'GET' && !csrf) csrf = (await api('/api/auth/configuration/')).csrf_token;
    const multipart = data instanceof FormData;
    const response = await fetch(path, {method, credentials: 'same-origin', headers: {Accept: 'application/json',
      ...(method !== 'GET' ? {'X-CSRFToken': csrf, ...(!multipart ? {'Content-Type': 'application/json'} : {})} : {})},
      ...(data !== undefined ? {body: multipart ? data : JSON.stringify(data)} : {})});
    const result = await response.json();
    if (!response.ok || !result.succes) {
      const details = result.erreur?.details;
      const message = details ? Object.entries(details).map(([key, value]) => `${({telephones: 'WhatsApp', photo: 'Photo', date_naissance: 'Date de naissance'})[key] || key} : ${Array.isArray(value) ? value.join(' ') : value}`).join(' · ') : result.message;
      const error = new Error(message || 'La demande a échoué.'); error.status = response.status; throw error;
    }
    return result.donnees;
  }
  function empty(root, title, description, symbol = '✂') {
    const box = node('div', '', 'hair-empty'); box.append(node('span', symbol), node('h3', title), node('p', description)); root.append(box);
  }
  function workspaceVisibility() {
    if (!state) return;
    const member = state.etat === 'MEMBRE', profile = location.hash === '#profil';
    el('hair-onboarding').hidden = member || profile;
    el('hair-workspace').hidden = !member && !profile;
    document.querySelectorAll('[data-view], [data-open]').forEach(button => {
      const name = button.dataset.view || button.dataset.open;
      if (!['accueil', 'profil'].includes(name)) button.disabled = !member;
    });
  }
  function fillProfile(user) {
    el('hair-profile-email').textContent = user.email;
    for (const key of ['nom', 'post_nom', 'prenom']) el(`hair-profile-${key.replace('_', '-')}`).value = user[key] || '';
    el('hair-profile-birth').value = user.date_naissance || '';
    el('hair-profile-whatsapp').value = user.telephone || '';
    el('hair-profile-photo').required = !user.photo_url;
    el('hair-profile-preview').hidden = !user.photo_url;
    if (user.photo_url) el('hair-profile-preview').src = user.photo_url;
    profileFilled = true;
  }
  function renderState() {
    const user = state.utilisateur, salon = state.salon;
    el('hair-greeting').textContent = user.prenom || 'bonjour';
    el('hair-identity-name').textContent = [user.prenom, user.nom, user.post_nom].filter(Boolean).join(' ');
    el('hair-identity-whatsapp').textContent = `WhatsApp · ${user.telephone}`;
    el('hair-initials').textContent = `${(user.prenom || 'C')[0]}${(user.nom || '')[0] || ''}`.toUpperCase();
    el('hair-avatar').hidden = !user.photo_url; el('hair-initials').hidden = !!user.photo_url;
    if (user.photo_url) el('hair-avatar').src = user.photo_url;
    el('hair-profile-phone').textContent = user.telephone;
    el('hair-profile-salon').textContent = salon?.nom || (state.demande?.statut === 'EN_ATTENTE' ? `${state.demande.salon} · en attente` : 'À rejoindre');
    el('hair-sidebar-salon').textContent = salon?.nom || 'Votre équipe vous attend';
    el('hair-sidebar-state').textContent = salon ? 'Membre de l’équipe' : state.etat === 'EN_ATTENTE' ? 'Confirmation en attente' : 'Rejoignez votre salon';
    el('hair-topbar-salon').textContent = salon?.nom || 'Bienvenue dans votre espace';
    if (!profileFilled) fillProfile(user);
    const pending = state.etat === 'EN_ATTENTE';
    el('hair-join-form').hidden = pending; el('hair-pending-card').hidden = !pending; el('hair-cancel-join').hidden = !pending;
    el('hair-join-title').textContent = pending ? 'Votre équipe vous attend' : state.etat === 'REFUSEE' ? 'Votre demande a été refusée' : 'Rejoindre mon salon';
    el('hair-join-symbol').textContent = pending ? '◷' : '⌘';
    el('hair-join-description').textContent = pending ? 'Un dernier geste du propriétaire et votre espace sera prêt.' : state.etat === 'REFUSEE' ? `Le propriétaire de ${state.demande.salon} n’a pas confirmé votre inscription. Contactez-le ou saisissez le code du bon salon.` : 'Demandez le code du salon à votre propriétaire, puis saisissez-le ici.';
    el('hair-pending-description').textContent = pending ? `Votre demande pour ${state.demande.salon} est en attente de confirmation.` : '';
    if (salon) {
      el('hair-salon-name').textContent = salon.nom; el('hair-salon-address').textContent = salon.adresse || 'Bienvenue dans votre salon';
      el('hair-public-salon').href = salon.url_publique;
      el('hair-salon-logo').hidden = !salon.logo_url; el('hair-salon-symbol').hidden = !!salon.logo_url;
      if (salon.logo_url) el('hair-salon-logo').src = salon.logo_url;
      el('hair-subscription-note').hidden = salon.abonnement_actif;
      el('hair-salon-phone').hidden = !salon.telephone;
      if (salon.telephone) el('hair-salon-phone').href = `tel:${salon.telephone.replace(/[^+0-9]/g, '')}`;
      el('hair-salon-hours').replaceChildren();
      Object.entries(salon.horaires || {}).forEach(([day, hours]) => {
        const line = node('p'); line.append(node('strong', day[0].toUpperCase() + day.slice(1)), node('span', hours || 'Non renseigné')); el('hair-salon-hours').append(line);
      });
    }
    workspaceVisibility();
  }
  async function loadState(force = false) {
    if (loadingState) return;
    loadingState = true;
    try {
      const prior = state?.etat;
      state = await api('/api/salons/coiffeur/espace/');
      if (state.etat === 'PROFIL') { window.location.replace('/'); return; }
      renderState(); el('hair-loading').hidden = true; el('hair-retry').hidden = true;
      if (state.etat === 'MEMBRE') {
        if (prior === 'EN_ATTENTE') feedback('status', 'Votre inscription est confirmée. Bienvenue dans votre salon !');
        const changed = currentSalon !== state.salon.id; currentSalon = state.salon.id;
        if (changed) { orderPage = 1; revenuePage = 1; catalogue = []; orders = null; activity = null; }
        if (changed || force) await Promise.allSettled([loadCatalogue(), loadActivity(), loadOrders()]);
      } else {
        currentSalon = null; catalogue = []; orders = null; activity = null; next = [];
        el('hair-catalogue').replaceChildren(); el('hair-orders-list').replaceChildren(); el('hair-revenue-rows').replaceChildren();
        el('hair-next-orders').replaceChildren();
      }
    } catch (error) {
      el('hair-loading').hidden = true; el('hair-retry').hidden = false;
      feedback('status', error.message || 'Connexion au serveur impossible. Actualisez pour réessayer.', true);
    } finally { loadingState = false; }
  }
  function renderCatalogue() {
    const root = el('hair-catalogue'); root.replaceChildren();
    const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const search = normalize(el('hair-catalogue-search').value.trim()), category = el('hair-catalogue-category').value;
    const selected = catalogue.filter(row => (!category || row.coiffure.categorie === category) && normalize(`${row.coiffure.nom} ${row.coiffure.categorie}`).includes(search));
    el('hair-catalogue-count').textContent = `${selected.length} coiffure${selected.length > 1 ? 's' : ''}`;
    el('hair-catalogue-empty').hidden = selected.length > 0;
    selected.forEach(row => {
      const info = row.coiffure, card = node('article', '', 'hair-service-card'), media = node('div', '', 'hair-service-media');
      if (info.photo_url) {
        const image = node('img'); image.src = info.photo_url; image.alt = info.nom; image.loading = 'lazy';
        image.addEventListener('error', () => media.replaceChildren(node('span', info.symbole || '✂'))); media.append(image);
      } else media.append(node('span', info.symbole || '✂'));
      const body = node('div', '', 'hair-service-body'); body.append(node('small', info.categorie), node('h2', info.nom));
      if (info.description) body.append(node('p', info.description));
      const price = row.prix_convertis?.[currency];
      body.append(node('strong', price != null ? `${format(price)} ${unit()}` : row.prix != null ? `${format(row.prix)} ${row.devise === 'USD' ? '$' : 'FC'}` : 'Tarif à configurer', price == null && row.prix == null ? 'hair-unpriced' : ''));
      card.append(media, body); root.append(card);
    });
  }
  async function loadCatalogue() {
    if (state?.etat !== 'MEMBRE') return;
    const salonId = currentSalon;
    try {
      const data = await api('/api/salons/coiffeur/catalogue/');
      if (currentSalon !== salonId || state?.etat !== 'MEMBRE') return;
      catalogue = data.prestations;
      const select = el('hair-catalogue-category'), previous = select.value;
      select.replaceChildren(); const all = node('option', 'Toutes les catégories'); all.value = ''; select.append(all);
      [...new Set(catalogue.map(row => row.coiffure.categorie))].sort().forEach(value => { const option = node('option', value); option.value = value; select.append(option); });
      select.value = [...select.options].some(option => option.value === previous) ? previous : '';
      renderCatalogue();
    } catch (error) { feedback('status', error.message, true); }
  }
  function renderNext() {
    const root = el('hair-next-orders'); root.replaceChildren();
    if (!next.length) empty(root, 'Votre agenda est libre', 'Les nouvelles commandes attribuées par le propriétaire apparaîtront ici.', '◷');
    next.slice(0, 4).forEach(order => {
      const row = node('div', '', 'hair-next-row'), info = node('div');
      info.append(node('strong', order.client_nom), node('small', order.lignes.map(line => `${line.quantite} × ${line.nom}`).join(' · ')));
      row.append(info, node('span', labels[order.statut], 'badge')); root.append(row);
    });
  }
  function renderOrders() {
    if (!orders) return;
    const root = el('hair-orders-list'); root.replaceChildren();
    if (!orders.commandes.length) empty(root, 'Aucune commande à afficher', 'Les commandes apparaissent lorsque le propriétaire vous les attribue.', '▤');
    orders.commandes.forEach(order => {
      const card = node('article', '', 'hair-order-card'), heading = node('div', '', 'hair-order-heading');
      heading.append(node('h2', order.client_nom), node('span', labels[order.statut], `badge hair-order-status-${order.statut.toLowerCase()}`));
      const phone = node('a', order.client_telephone, 'hair-order-phone'); phone.href = `tel:${order.client_telephone.replace(/[^+0-9]/g, '')}`;
      card.append(heading, node('p', `N° ${order.id.slice(0, 8).toUpperCase()} · ${new Date(order.date_creation).toLocaleString('fr-FR')}`, 'hair-order-reference'), phone);
      const lines = node('ul', '', 'hair-order-lines');
      order.lignes.forEach(line => { const item = node('li'); item.append(node('span', `${line.quantite} × ${line.nom}${line.beneficiaires?.length ? ' · Pour : ' + line.beneficiaires.join(', ') : ''}`), node('span', money(line.montant_cdf, line.montant_usd))); lines.append(item); });
      card.append(lines, node('strong', money(order.total_cdf, order.total_usd), 'hair-order-total'));
      if (order.note) card.append(node('p', order.note, 'hair-order-note'));
      const target = order.statut === 'EN_ATTENTE' ? 'EN_COURS' : order.statut === 'EN_COURS' ? 'TERMINEE' : null;
      if (target) {
        const button = node('button', target === 'EN_COURS' ? 'Commencer la prestation →' : 'Marquer comme terminée ✓', 'button primary'); button.type = 'button'; button.disabled = !orders.traitement_disponible;
        button.addEventListener('click', async () => {
          if (button.disabled) return;
          button.disabled = true;
          try { await api(`/api/commandes/coiffeur/${order.id}/`, 'PATCH', {statut: target, revision: order.revision}); feedback('hair-orders-feedback', target === 'TERMINEE' ? 'Commande terminée. L’encaissement reste à enregistrer par le salon.' : 'Prestation commencée.'); }
          catch (error) { feedback('hair-orders-feedback', error.message, true); }
          finally { await Promise.allSettled([loadOrders(), loadActivity()]); }
        }); card.append(button);
      }
      root.append(card);
    });
    el('hair-orders-page').textContent = `Page ${orders.page} / ${orders.pages} · ${orders.total} commande(s)`;
    el('hair-orders-prev').disabled = orders.page <= 1; el('hair-orders-next').disabled = orders.page >= orders.pages;
    renderNext();
  }
  async function loadOrders() {
    if (loadingOrders || state?.etat !== 'MEMBRE') return;
    loadingOrders = true;
    const salonId = currentSalon, requestedPage = orderPage, requestedFilter = el('hair-orders-filter').value;
    try {
      const params = new URLSearchParams({page: requestedPage, statut: requestedFilter});
      const values = await Promise.all([api(`/api/commandes/coiffeur/?${params}`), api('/api/commandes/coiffeur/?actives=true')]);
      if (currentSalon !== salonId || state?.etat !== 'MEMBRE' || requestedPage !== orderPage || requestedFilter !== el('hair-orders-filter').value) return;
      orders = values[0]; next = values[1].commandes; orderPage = orders.page; renderOrders();
      el('hair-sync').textContent = `Actualisé à ${new Date().toLocaleTimeString('fr-FR')} · mise à jour automatique toutes les 20 secondes.`;
    } catch (error) { feedback('hair-orders-feedback', error.message, true); }
    finally {
      loadingOrders = false;
      if (state?.etat === 'MEMBRE' && (currentSalon !== salonId || requestedPage !== orderPage || requestedFilter !== el('hair-orders-filter').value)) loadOrders();
    }
  }
  function renderActivity() {
    if (!activity) return;
    el('hair-metric-pending').textContent = activity.commandes_en_attente;
    el('hair-metric-progress').textContent = activity.commandes_en_cours;
    el('hair-metric-services').textContent = activity.aujourdhui.prestations;
    el('hair-metric-money').textContent = money(activity.aujourdhui.CDF, activity.aujourdhui.USD);
    el('hair-revenue-total').textContent = money(activity.encaissements.CDF, activity.encaissements.USD);
    el('hair-revenue-quantity').textContent = activity.encaissements.prestations;
    el('hair-revenue-orders').textContent = activity.commandes_terminees;
    const root = el('hair-revenue-rows'); root.replaceChildren();
    activity.mouvements.forEach(row => {
      const parts = row.date.split('-'), tr = node('tr');
      for (const value of [`${parts[2]}/${parts[1]}/${parts[0]}`, row.libelle, String(row.quantite), ({ESPECES: 'Espèces', MOBILE_MONEY: 'Mobile money', BANQUE: 'Banque'})[row.mode_paiement], money(row.montant_cdf, row.montant_usd)]) tr.append(node('td', value));
      root.append(tr);
    });
    el('hair-revenue-empty').hidden = activity.mouvements.length > 0;
    el('hair-revenue-page').textContent = `Page ${activity.page} / ${activity.pages} · ${activity.total} encaissement(s)`;
    el('hair-revenue-prev').disabled = activity.page <= 1; el('hair-revenue-next').disabled = activity.page >= activity.pages;
  }
  async function loadActivity() {
    if (loadingActivity || state?.etat !== 'MEMBRE') return;
    loadingActivity = true;
    const salonId = currentSalon, requestedPage = revenuePage, start = el('hair-period-start').value, end = el('hair-period-end').value;
    try {
      const params = new URLSearchParams({debut: start, fin: end, page: requestedPage});
      const data = await api(`/api/salons/coiffeur/activite/?${params}`);
      if (currentSalon !== salonId || state?.etat !== 'MEMBRE' || requestedPage !== revenuePage || start !== el('hair-period-start').value || end !== el('hair-period-end').value) return;
      activity = data; revenuePage = activity.page; renderActivity();
      feedback('hair-activity-feedback');
    } catch (error) { feedback('hair-activity-feedback', error.message, true); }
    finally {
      loadingActivity = false;
      if (state?.etat === 'MEMBRE' && (currentSalon !== salonId || requestedPage !== revenuePage || start !== el('hair-period-start').value || end !== el('hair-period-end').value)) loadActivity();
    }
  }
  function currencyButtons() { document.querySelectorAll('[data-hair-currency]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.hairCurrency === currency))); }
  document.querySelectorAll('[data-hair-currency]').forEach(button => button.addEventListener('click', () => {
    currency = button.dataset.hairCurrency; try { localStorage.setItem('salonpro-coiffeur-currency', currency); } catch {}
    currencyButtons(); renderCatalogue(); renderOrders(); renderActivity();
  }));
  document.querySelectorAll('[data-view], [data-open]').forEach(button => button.addEventListener('click', workspaceVisibility));
  window.addEventListener('hashchange', workspaceVisibility); window.addEventListener('popstate', workspaceVisibility);
  el('hair-catalogue-search').addEventListener('input', renderCatalogue); el('hair-catalogue-category').addEventListener('change', renderCatalogue);
  el('hair-join-code').addEventListener('input', event => {
    let code = event.target.value.toUpperCase().replace(/\s/g, '');
    if (/^SP[A-Z0-9]{12}$/.test(code)) code = code.replace(/^(SP)(.{4})(.{4})(.{4})$/, '$1-$2-$3-$4');
    event.target.value = code;
  });
  el('hair-join-form').addEventListener('submit', async event => {
    event.preventDefault(); if (joinBusy || !event.currentTarget.reportValidity()) return;
    joinBusy = true; el('hair-join-submit').disabled = true; feedback('hair-join-feedback', 'Vérification du code…');
    try { await api('/api/salons/adhesion/', 'POST', {code: el('hair-join-code').value.trim().toUpperCase()}); await loadState(); feedback('hair-join-feedback', 'Demande envoyée. Votre propriétaire doit confirmer votre inscription.'); }
    catch (error) { feedback('hair-join-feedback', error.message, true); }
    finally { joinBusy = false; el('hair-join-submit').disabled = false; }
  });
  el('hair-cancel-join').addEventListener('click', async event => {
    if (joinBusy || !window.confirm('Annuler votre demande de rattachement au salon ?')) return;
    joinBusy = true; event.currentTarget.disabled = true;
    try { await api('/api/salons/adhesion/', 'DELETE'); await loadState(); feedback('hair-join-feedback', 'Demande annulée. Vous pouvez saisir le code du bon salon.'); }
    catch (error) { feedback('hair-join-feedback', error.message, true); }
    finally { joinBusy = false; el('hair-cancel-join').disabled = false; }
  });
  el('hair-refresh-state').addEventListener('click', () => loadState(true)); el('hair-refresh-all').addEventListener('click', () => loadState(true));
  el('hair-retry').addEventListener('click', () => loadState(true));
  el('hair-refresh-orders').addEventListener('click', loadOrders);
  el('hair-orders-filter').addEventListener('change', () => { orderPage = 1; loadOrders(); });
  el('hair-orders-prev').addEventListener('click', () => { orderPage = Math.max(1, orderPage - 1); loadOrders(); });
  el('hair-orders-next').addEventListener('click', () => { orderPage++; loadOrders(); });
  el('hair-revenue-prev').addEventListener('click', () => { revenuePage = Math.max(1, revenuePage - 1); loadActivity(); });
  el('hair-revenue-next').addEventListener('click', () => { revenuePage++; loadActivity(); });
  el('hair-period-form').addEventListener('submit', event => { event.preventDefault(); if (!event.currentTarget.reportValidity()) return; revenuePage = 1; loadActivity(); });
  const today = new Date(), localISO = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  el('hair-period-start').value = localISO(new Date(today.getFullYear(), today.getMonth(), 1)); el('hair-period-end').value = localISO(today); el('hair-profile-birth').max = localISO(today);
  el('hair-profile-form').addEventListener('submit', async event => {
    event.preventDefault(); const form = event.currentTarget, button = el('hair-profile-save');
    if (button.disabled || !form.reportValidity()) return;
    const payload = new FormData(form); payload.set('telephones', JSON.stringify([el('hair-profile-whatsapp').value.trim()]));
    if (!el('hair-profile-photo').files.length) payload.delete('photo');
    const controls = [...form.querySelectorAll('input,button')]; controls.forEach(control => { control.disabled = true; });
    feedback('hair-profile-feedback', 'Enregistrement de votre profil…');
    try { const data = await api('/api/auth/profil/coiffeur/', 'POST', payload); state.utilisateur = data.utilisateur; form.reset(); fillProfile(data.utilisateur); renderState(); feedback('hair-profile-feedback', 'Votre profil et votre numéro WhatsApp sont à jour.'); }
    catch (error) { feedback('hair-profile-feedback', error.message, true); }
    finally { controls.forEach(control => { control.disabled = false; }); }
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden && !joinBusy) loadState(true); });
  setInterval(() => { if (!document.hidden && !joinBusy) loadState(true); }, 20000);
  currencyButtons(); loadState(true);
})();
