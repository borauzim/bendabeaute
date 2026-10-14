'use strict';
(() => {
  const el = id => document.getElementById(id);
  if (!el('commande-catalogue')) return;
  const catalogue = JSON.parse(el('commande-catalogue').textContent);
  const available = catalogue.disponible === true, storageKey = `salonpro-client:${catalogue.slug}`;
  const serviceCards = new Map();
  const node = (tag, text = '', cls = '') => { const n = document.createElement(tag); n.textContent = text; n.className = cls; return n; };
  const labels = {EN_ATTENTE: 'Reçue', EN_COURS: 'En cours', TERMINEE: 'Terminée', REFUSEE: 'Refusée', ANNULEE: 'Annulée'};
  const audiences = {FEMME_ADULTE: 'Femmes', HOMME_ADULTE: 'Hommes', FILLE: 'Filles', GARCON: 'Garçons'};
  let people = [{id: 'me', nom: 'Moi', services: []}], active = 'me', audience = '', currency = 'CDF';
  let operation = null, sending = false, trackingId = null, receipt = null, loadingTracking = false;
  const byId = id => catalogue.services.find(row => row.id === Number(id));
  const eligible = row => row && row.prix != null && ['CDF', 'USD'].includes(row.devise);
  const person = () => people.find(row => row.id === active) || people[0];
  const normalize = text => String(text || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const format = value => new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 2}).format(value);
  const money = (cdf, usd) => `${format(currency === 'USD' ? usd : cdf)} ${currency === 'USD' ? '$' : 'FC'}`;
  function feedback(id, message = '', error = false) {
    const box = el(id); if (!box) return;
    box.textContent = message; box.hidden = !message; box.classList.toggle('error', error);
    box.setAttribute('role', error ? 'alert' : 'status');
  }
  function navigate(view) { document.querySelector(`[data-view="${view}"]`)?.click(); }
  function save() {
    try { sessionStorage.setItem(storageKey, JSON.stringify({people, active, currency, operation, trackingId})); } catch {}
  }
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) || 'null');
    if (saved) {
      currency = saved.currency === 'USD' ? 'USD' : 'CDF';
      if (typeof saved.trackingId === 'string' && /^[a-f0-9-]{36}$/i.test(saved.trackingId)) trackingId = saved.trackingId;
      if (Array.isArray(saved.people) && saved.people.length >= 1 && saved.people.length <= 10) {
        const ids = new Set();
        const restored = saved.people.filter(row => row && typeof row.id === 'string' && typeof row.nom === 'string' && row.nom.trim() && row.nom.length <= 60 && Array.isArray(row.services) && !ids.has(row.id) && ids.add(row.id)).map(row => ({id: row.id, nom: row.nom, services: [...new Set(row.services)].filter(id => Number.isInteger(id) && eligible(byId(id))).slice(0, 10)}));
        const distinct = new Set(restored.flatMap(row => row.services));
        if (restored.length && restored[0].id === 'me' && distinct.size <= 10) people = restored;
        active = people.some(row => row.id === saved.active) ? saved.active : 'me';
      }
      // Une clé de tentative est liée au contenu exact, calculé lors de l'envoi.
      operation = saved.operation && typeof saved.operation.id === 'string' && /^[a-f0-9-]{36}$/i.test(saved.operation.id) && typeof saved.operation.signature === 'string' ? saved.operation : null;
    }
  } catch {}
  if (!available) { people.forEach(row => { row.services = []; }); operation = null; }
  function lines() {
    const grouped = new Map();
    people.forEach(row => row.services.forEach(id => {
      if (!grouped.has(id)) grouped.set(id, {prestation: id, quantite: 0, beneficiaires: []});
      const line = grouped.get(id); line.quantite++; line.beneficiaires.push(row.nom);
    }));
    return [...grouped.values()];
  }
  function amounts(service, quantity = 1) {
    const base = Number(service.prix) * quantity, rate = Number(catalogue.taux);
    return {CDF: Math.round((service.devise === 'CDF' ? base : base * rate) * 100) / 100,
      USD: Math.round((service.devise === 'USD' ? base : base / rate) * 100) / 100};
  }
  function totals() {
    return lines().reduce((sum, row) => { const value = amounts(byId(row.prestation), row.quantite); sum.CDF += value.CDF; sum.USD += value.USD; return sum; }, {CDF: 0, USD: 0});
  }
  function change() { operation = null; save(); renderPeople(); renderCatalogue(); renderCart(); }
  function renderPeople() {
    const root = el('client-people'); root.replaceChildren();
    people.forEach(row => {
      const box = node('div', '', 'client-person');
      const button = node('button', '', 'client-person-select'); button.type = 'button'; button.disabled = sending;
      button.setAttribute('aria-pressed', String(row.id === active));
      button.append(node('span', row.id === 'me' ? 'Moi' : row.nom.charAt(0).toUpperCase(), 'client-person-avatar'), node('strong', row.nom), node('small', `${row.services.length} coiffure(s)`));
      button.addEventListener('click', () => { active = row.id; save(); renderPeople(); renderCatalogue(); });
      box.append(button);
      if (row.id !== 'me') {
        const remove = node('button', '×', 'client-person-remove'); remove.type = 'button'; remove.disabled = sending;
        remove.setAttribute('aria-label', `Retirer ${row.nom} et ses coiffures`);
        remove.addEventListener('click', () => {
          if (sending || row.services.length && !window.confirm(`Retirer ${row.nom} et ses coiffures de la sélection ?`)) return;
          people = people.filter(value => value.id !== row.id); if (active === row.id) active = 'me'; change();
        }); box.append(remove);
      }
      root.append(box);
    });
    el('client-active-name').textContent = person().nom;
    el('client-person-count').textContent = `${people.length} personne${people.length > 1 ? 's' : ''}`;
    if (el('client-person-add-form')) el('client-person-add-form').hidden = people.length >= 10;
  }
  function choose(id) {
    if (sending || !available || !eligible(byId(id))) return;
    const row = person(), index = row.services.indexOf(id);
    if (index >= 0) row.services.splice(index, 1);
    else {
      if (lines().length >= 10 && !lines().some(line => line.prestation === id)) {
        feedback('status', 'Vous pouvez choisir jusqu’à 10 coiffures différentes pour votre groupe.', true); return;
      }
      row.services.push(id);
    }
    feedback('status', index >= 0 ? `Coiffure retirée pour ${row.nom}.` : `Coiffure ajoutée pour ${row.nom}.`); change();
  }
  function priceLabel(row) {
    if (row.prix == null) return 'Tarif à venir';
    const converted = row.prix_convertis?.[currency];
    if (converted != null) return `${format(converted)} ${currency === 'USD' ? '$' : 'FC'}`;
    return `${format(row.prix)} ${row.devise === 'USD' ? '$' : row.devise === 'CDF' ? 'FC' : row.devise}`;
  }
  function renderCatalogue() {
    const root = el('client-catalogue');
    const search = normalize(el('client-search').value.trim()), category = el('client-category').value;
    const selected = catalogue.services.filter(row => (!audience || row.public === audience) && (!category || row.categorie === category) && normalize(`${row.nom} ${row.categorie} ${row.description}`).includes(search));
    el('client-catalogue-count').textContent = `${selected.length} coiffure(s)`; el('client-catalogue-empty').hidden = selected.length > 0;
    const cards = selected.map(service => {
      let entry = serviceCards.get(service.id);
      if (!entry) {
        const card = node('article', '', 'client-service-card'), media = node('button', '', 'client-service-media'); media.type = 'button';
        media.setAttribute('aria-label', `Voir le modèle ${service.nom} en détail`); media.addEventListener('click', () => openDetail(service));
        if (service.photo_url) {
          const image = node('img'); image.src = service.photo_url; image.alt = `Modèle ${service.nom}`; image.loading = 'lazy'; image.decoding = 'async';
          image.addEventListener('error', () => media.replaceChildren(node('span', service.symbole || '✂'))); media.append(image);
        } else media.append(node('span', service.symbole || '✂'));
        const body = node('div', '', 'client-service-body'); body.append(node('small', [service.categorie, audiences[service.public]].filter(Boolean).join(' · ')), node('h3', service.nom));
        if (service.description) body.append(node('p', service.description));
        const price = node('strong', '', 'client-service-price'), names = node('p', '', 'client-chosen-for'); body.append(price);
        if (service.photo_generee) body.append(node('small', 'Photo illustrative générée par IA', 'client-photo-note'));
        const button = node('button'); button.type = 'button'; button.dataset.orderAdd = service.id;
        button.addEventListener('click', () => choose(service.id)); body.append(names, button); card.append(media, body);
        entry = {card, price, names, button}; serviceCards.set(service.id, entry);
      }
      const checked = person().services.includes(service.id), recipients = people.filter(row => row.services.includes(service.id)).map(row => row.nom);
      entry.card.classList.toggle('is-selected', checked); entry.price.textContent = priceLabel(service);
      entry.names.hidden = !recipients.length; entry.names.textContent = recipients.length ? `Pour : ${recipients.join(', ')}` : '';
      entry.button.className = `button ${checked ? 'primary' : 'secondary'}`;
      entry.button.textContent = checked ? '✓ Choisie pour ' + person().nom : available && eligible(service) ? 'Choisir pour ' + person().nom : service.prix == null ? 'Tarif à venir' : 'Commande indisponible';
      entry.button.disabled = sending || !available || !eligible(service); entry.button.setAttribute('aria-pressed', String(checked));
      return entry.card;
    });
    const current = [...root.children];
    if (current.length !== cards.length || current.some((card, index) => card !== cards[index])) root.replaceChildren(...cards);
    document.querySelectorAll('[data-client-audience]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.clientAudience === audience)));
  }
  function openDetail(service) {
    const dialog = el('client-detail');
    el('client-detail-title').textContent = service.nom;
    el('client-detail-description').textContent = service.description || 'Découvrez ce modèle et ajoutez-le à votre sélection.';
    el('client-detail-price').textContent = priceLabel(service);
    el('client-detail-image').hidden = !service.photo_url; el('client-detail-symbol').hidden = !!service.photo_url;
    if (service.photo_url) { el('client-detail-image').src = service.photo_url; el('client-detail-image').alt = service.nom; }
    el('client-detail-symbol').textContent = service.symbole || '✂';
    el('client-detail-illustration').hidden = !service.photo_generee;
    const button = el('client-detail-choose'); button.disabled = sending || !available || !eligible(service);
    button.textContent = person().services.includes(service.id) ? `Retirer pour ${person().nom}` : `Choisir pour ${person().nom}`;
    button.onclick = () => { choose(service.id); dialog.close(); };
    dialog.showModal();
  }
  el('client-detail-close').addEventListener('click', () => el('client-detail').close());
  el('client-detail-image').addEventListener('error', () => { el('client-detail-image').hidden = true; el('client-detail-symbol').hidden = false; });
  function renderCart() {
    const root = el('client-cart-list'); root.replaceChildren();
    const selected = people.filter(row => row.services.length), count = people.reduce((sum, row) => sum + row.services.length, 0), total = totals();
    el('client-cart-empty').hidden = count > 0; el('client-checkout-summary').hidden = !count;
    if (el('client-order-form')) el('client-order-form').hidden = !count;
    document.querySelectorAll('[data-cart-count]').forEach(badge => { badge.textContent = count; });
    el('client-cart-dock').hidden = !count || !available;
    el('client-dock-total').textContent = money(total.CDF, total.USD);
    el('client-cart-total').textContent = count ? money(total.CDF, total.USD) : '';
    el('client-summary-count').textContent = `${selected.length} personne(s) · ${count} prestation(s)`;
    selected.forEach(row => {
      const card = node('section', '', 'panel client-person-cart'), heading = node('div', '', 'client-section-heading');
      heading.append(node('h2', row.nom));
      const edit = node('button', 'Modifier', 'text-button'); edit.type = 'button'; edit.disabled = sending;
      edit.addEventListener('click', () => { active = row.id; save(); renderPeople(); renderCatalogue(); navigate('services'); }); heading.append(edit); card.append(heading);
      row.services.forEach(id => {
        const service = byId(id), line = node('div', '', 'client-cart-row'), description = node('div');
        description.append(node('strong', service.nom), node('small', priceLabel(service))); line.append(description);
        const remove = node('button', 'Retirer', 'text-button'); remove.type = 'button'; remove.disabled = sending;
        remove.setAttribute('aria-label', `Retirer ${service.nom} pour ${row.nom}`);
        remove.addEventListener('click', () => { if (sending) return; row.services = row.services.filter(value => value !== id); change(); }); line.append(remove); card.append(line);
      }); root.append(card);
    });
  }
  function renderReceipt() {
    el('client-tracking-empty').hidden = !!receipt; el('client-receipt').hidden = !receipt;
    el('client-refresh-tracking').disabled = !trackingId || loadingTracking;
    if (!receipt) return;
    el('client-receipt-reference').textContent = `Commande ${receipt.id.slice(0, 8).toUpperCase()}`;
    el('client-receipt-date').textContent = new Date(receipt.date_creation).toLocaleString('fr-FR');
    el('client-receipt-status').textContent = labels[receipt.statut] || 'Reçue';
    const messages = {EN_ATTENTE: 'Le salon a reçu votre sélection. Il vous contactera pour organiser votre visite.', EN_COURS: 'Votre commande est en cours de traitement par le salon.', TERMINEE: 'Votre commande est terminée. Merci pour votre visite !', REFUSEE: 'Le salon n’a pas accepté cette demande. Contactez-le pour choisir une autre possibilité.', ANNULEE: 'Cette demande a été annulée par le salon. Contactez-le si vous souhaitez préparer une nouvelle visite.'};
    el('client-receipt-message').textContent = messages[receipt.statut] || messages.EN_ATTENTE;
    const stages = ['EN_ATTENTE', 'EN_COURS', 'TERMINEE'], index = stages.indexOf(receipt.statut);
    el('client-timeline').hidden = index < 0;
    document.querySelectorAll('[data-client-step]').forEach(step => { const current = stages.indexOf(step.dataset.clientStep); step.classList.toggle('done', current <= index); step.setAttribute('aria-current', current === index ? 'step' : 'false'); });
    const root = el('client-receipt-lines'); root.replaceChildren();
    receipt.lignes.forEach(line => { const row = node('div', '', 'client-cart-row'), description = node('div'); description.append(node('strong', `${line.quantite} × ${line.nom}`), node('small', line.beneficiaires?.length ? `Pour : ${line.beneficiaires.join(', ')}` : 'Votre sélection')); row.append(description, node('strong', money(line.montant_cdf, line.montant_usd))); root.append(row); });
    el('client-receipt-total').textContent = money(receipt.total_cdf, receipt.total_usd);
  }
  async function loadTracking() {
    if (!trackingId || loadingTracking) return;
    loadingTracking = true; renderReceipt();
    try {
      const response = await fetch(`/api/commandes/client/${trackingId}/`, {credentials: 'same-origin', headers: {Accept: 'application/json'}});
      const result = await response.json();
      if (!response.ok || !result.succes) throw new Error(response.status === 404 ? 'Le suivi n’est plus accessible dans cette session. Contactez le salon avec votre référence.' : result.message || 'Suivi indisponible. Réessayez.');
      if (result.donnees.slug !== catalogue.slug) throw new Error('Cette commande appartient à un autre salon.');
      receipt = result.donnees; feedback('client-tracking-feedback');
    } catch (error) { feedback('client-tracking-feedback', error.message, true); }
    finally { loadingTracking = false; renderReceipt(); }
  }
  el('client-person-add-form')?.addEventListener('submit', event => {
    event.preventDefault(); if (sending) return;
    const input = el('client-person-name'), name = input.value.trim();
    if (!name) { feedback('client-people-feedback', 'Indiquez le prénom ou le nom de votre proche.', true); input.focus(); return; }
    if (people.length >= 10) return;
    if (people.some(row => normalize(row.nom) === normalize(name))) { feedback('client-people-feedback', 'Ajoutez une précision pour distinguer deux personnes portant le même nom.', true); return; }
    const id = crypto.randomUUID(); people.push({id, nom: name, services: []}); active = id; input.value = '';
    feedback('client-people-feedback', `Choisissez maintenant les coiffures de ${name}.`); change();
  });
  el('client-search').addEventListener('input', renderCatalogue); el('client-category').addEventListener('change', renderCatalogue);
  document.querySelectorAll('[data-client-audience]').forEach(button => button.addEventListener('click', () => { audience = button.dataset.clientAudience; renderCatalogue(); }));
  el('client-clear-filters').addEventListener('click', () => { audience = ''; el('client-search').value = ''; el('client-category').value = ''; renderCatalogue(); });
  document.querySelectorAll('[data-client-currency]').forEach(button => button.addEventListener('click', () => { currency = button.dataset.clientCurrency; save(); renderAll(); }));
  el('client-refresh-tracking').addEventListener('click', loadTracking);
  const category = el('client-category');
  [...new Set(catalogue.services.map(row => row.categorie).filter(Boolean))].sort().forEach(value => { const option = node('option', value); option.value = value; category.append(option); });
  el('client-order-form')?.addEventListener('submit', async event => {
    event.preventDefault(); const form = event.currentTarget;
    if (sending || !lines().length || !form.reportValidity()) return;
    const data = {client_nom: el('client-order-name').value.trim(), client_telephone: el('client-order-phone').value.trim(), note: el('client-order-note').value.trim(), lignes: lines()};
    const signature = JSON.stringify(data);
    if (!operation || operation.signature !== signature) operation = {id: crypto.randomUUID(), signature};
    data.cle_operation = operation.id; save(); sending = true;
    const controls = [...document.querySelectorAll('#view-panier input, #view-panier textarea, #view-panier button, #client-person-add-form input, #client-person-add-form button')];
    controls.forEach(control => { control.disabled = true; }); renderPeople(); renderCatalogue(); renderCart();
    el('client-order-submit').textContent = 'Envoi en cours…'; feedback('client-order-feedback', 'Transmission de votre sélection au salon…');
    try {
      const response = await fetch(`/api/commandes/salon/${encodeURIComponent(catalogue.slug)}/`, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-CSRFToken': form.querySelector('[name="csrfmiddlewaretoken"]').value}, body: JSON.stringify(data)});
      const result = await response.json();
      if (!response.ok || !result.succes) { const details = result.erreur?.details; throw new Error(details ? Object.values(details).flat().join(' ') : result.message || 'Votre commande n’a pas pu être envoyée.'); }
      trackingId = result.donnees.id;
      const total = totals();
      receipt = {id: trackingId, statut: result.donnees.statut, date_creation: new Date().toISOString(), total_cdf: String(total.CDF), total_usd: String(total.USD), lignes: data.lignes.map(line => ({...line, nom: byId(line.prestation).nom, montant_cdf: String(amounts(byId(line.prestation), line.quantite).CDF), montant_usd: String(amounts(byId(line.prestation), line.quantite).USD)}))};
      people = [{id: 'me', nom: 'Moi', services: []}]; active = 'me'; operation = null; form.reset(); save();
      feedback('client-order-feedback', 'Votre sélection a été reçue par le salon.'); renderReceipt(); navigate('suivi'); await loadTracking();
    } catch (error) { feedback('client-order-feedback', `${error.message} Réessayez avec cette sélection : la même tentative ne crée pas de doublon.`, true); }
    finally { sending = false; controls.forEach(control => { control.disabled = false; }); el('client-order-submit').textContent = 'Envoyer au salon →'; renderAll(); }
  });
  function renderAll() {
    document.querySelectorAll('[data-client-currency]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.clientCurrency === currency)));
    renderPeople(); renderCatalogue(); renderCart(); renderReceipt();
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) loadTracking(); });
  setInterval(() => { if (!document.hidden && location.hash === '#suivi') loadTracking(); }, 20000);
  document.querySelectorAll('[data-view="suivi"]').forEach(button => button.addEventListener('click', loadTracking));
  renderAll(); if (!location.hash || location.hash === '#accueil') navigate('services'); loadTracking();
})();
