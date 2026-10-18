'use strict';
(() => {
  const el = id => document.getElementById(id);
  if (!el('view-catalogue')) return;
  const state = {salon: null, categories: [], catalogue: [], report: null, ledger: null, currency: 'CDF', csrf: '', page: 1};
  const drafts = new Map();
  const edits = {expense: null, sale: null};
  const operations = {expense: null, sale: null};
  const pending = new WeakSet();
  let ledgerRequest = 0;
  let reportRequest = 0;
  let savingPrices = false;
  let cancelRow = null;
  const weekdays = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'];
  const audiences = {FEMME_ADULTE: 'Femmes adultes', FILLE: 'Filles', HOMME_ADULTE: 'Hommes adultes', GARCON: 'Garçons'};
  const normalize = text => String(text || '').toLocaleLowerCase('fr').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const dateValue = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  const today = () => dateValue(new Date());
  const niceDate = value => new Date(`${value}T12:00:00`).toLocaleDateString('fr-FR');
  function node(tag, className = '', text = '') {
    const result = document.createElement(tag);
    if (className) result.className = className;
    result.textContent = text;
    return result;
  }
  function announce(text, error = false) {
    const box = el('status');
    box.hidden = !text; box.textContent = text; box.classList.toggle('error', error);
    if (error) box.scrollIntoView({block: 'nearest', behavior: 'smooth'});
  }
  function errorText(details) {
    if (Array.isArray(details)) return details.map(errorText).join(' ');
    if (details && typeof details === 'object') return Object.values(details).map(errorText).join(' · ');
    return String(details);
  }
  async function api(path, method = 'GET', body) {
    const options = {method, credentials: 'same-origin', headers: {'Accept': 'application/json'}};
    if (body !== undefined) {
      options.headers['X-CSRFToken'] = state.csrf;
      if (body instanceof FormData) options.body = body;
      else { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(body); }
    }
    let response;
    try { response = await fetch(path, options); }
    catch { throw new Error('Connexion au serveur impossible. Réessayez lorsque votre connexion est rétablie.'); }
    const result = await response.json().catch(() => { throw new Error('Réponse du serveur indisponible. Réessayez.'); });
    if (!response.ok || !result.succes) throw new Error(result.erreur?.details ? errorText(result.erreur.details) : result.message || 'La demande a échoué.');
    return result.donnees;
  }
  async function action(target, work, feedback) {
    if (pending.has(target)) return;
    if (target.matches('form') && !target.reportValidity()) return;
    pending.add(target);
    const controls = target.matches('button') ? [target] : [...target.querySelectorAll('button,input,select,textarea')];
    const disabled = controls.map(control => control.disabled);
    controls.forEach(control => { control.disabled = true; });
    target.setAttribute('aria-busy', 'true');
    if (feedback) feedback.hidden = true;
    try { await work(); }
    catch (error) {
      if (feedback) { feedback.hidden = false; feedback.textContent = error.message; }
      else announce(error.message, true);
    } finally {
      controls.forEach((control, index) => { control.disabled = disabled[index]; });
      target.removeAttribute('aria-busy'); pending.delete(target); updateDirty();
    }
  }
  function money(amount, currency = state.currency) {
    if (amount === null || amount === undefined || !Number.isFinite(Number(amount))) return '—';
    return `${new Intl.NumberFormat('fr-FR', {minimumFractionDigits: currency === 'USD' ? 2 : 0, maximumFractionDigits: 2}).format(amount)} ${currency === 'CDF' ? 'FC' : currency === 'USD' ? '$' : '€'}`;
  }
  function financialMoney(row) {
    return money(state.currency === 'CDF' ? row.montant_cdf : row.montant_usd);
  }
  function rateMoney(rate) {
    return `${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(Number(rate))} FC`;
  }
  function converted(amount, source, target = state.currency, rate = state.salon?.taux_usd_cdf) {
    if (amount === null || amount === '') return null;
    if (source === target) return Number(amount);
    if (!Number(rate) || !['CDF', 'USD'].includes(source) || !['CDF', 'USD'].includes(target)) return null;
    return source === 'USD' ? Number(amount) * Number(rate) : Number(amount) / Number(rate);
  }
  function conversionText(amount, source) {
    if (amount === null || amount === '') return 'Tarif à venir';
    const value = converted(amount, source);
    return value === null ? source === 'EUR' ? `${money(amount, source)} · conversion EUR indisponible` : 'Taux USD/CDF à configurer' : `${money(value)}${source !== state.currency ? ' · aperçu converti' : ''}`;
  }
  function option(value, text) { const item = node('option', '', text); item.value = value; return item; }
  function empty(root, text) { root.replaceChildren(node('p', 'owner-empty', text)); }
  function setCurrency(currency) {
    state.currency = currency;
    document.querySelectorAll('[data-currency]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.currency === currency)));
    if (state.salon) { try { localStorage.setItem(`salonpro-devise-${state.salon.id}`, currency); } catch {} }
    ['expense', 'sale'].forEach(kind => {
      if (!edits[kind] && !el(`${kind}-amount`).value && (kind !== 'sale' || !el('sale-service').value)) el(`${kind}-currency`).value = currency;
    });
    renderReport(); renderLedger(); renderCatalogue(); updateFormPreview('expense'); updateFormPreview('sale');
  }
  document.querySelectorAll('[data-currency]').forEach(button => button.addEventListener('click', () => setCurrency(button.dataset.currency)));
  function financeTab(name) {
    document.querySelectorAll('.finance-pane').forEach(pane => { pane.hidden = pane.id !== `finance-${name}`; });
    document.querySelectorAll('[data-finance-tab]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.financeTab === name)));
  }
  document.querySelectorAll('[data-finance-tab]').forEach(button => button.addEventListener('click', () => financeTab(button.dataset.financeTab)));
  document.querySelectorAll('[data-finance-open]').forEach(button => button.addEventListener('click', () => financeTab(button.dataset.financeOpen)));
  function openFinance(name) {
    document.querySelector('[data-view="finances"]').click(); financeTab(name);
  }
  function fillSettings() {
    const salon = state.salon;
    el('settings-name').value = salon.nom; el('settings-phone').value = salon.telephone;
    el('settings-address').value = salon.adresse; el('settings-description').value = salon.description;
    el('exchange-rate').value = salon.taux_usd_cdf || '';
    el('settings-hours').replaceChildren();
    weekdays.forEach(day => {
      const group = node('div'); const label = node('label', '', day[0].toUpperCase() + day.slice(1));
      label.htmlFor = `hours-${day}`;
      const input = node('input'); input.id = `hours-${day}`; input.maxLength = 80; input.value = salon.horaires[day] || ''; input.placeholder = '08:00 – 18:00 ou Fermé';
      group.append(label, input); el('settings-hours').append(group);
    });
    renderSalon(); renderRate(); renderSaleMembers();
  }
  function renderSalon() {
    if (!state.salon) return;
    const salon = state.salon;
    ['sidebar-salon-name', 'topbar-salon-name', 'owner-salon-name'].forEach(id => { el(id).textContent = salon.nom; });
    el('owner-salon-address').textContent = salon.adresse || 'Position GPS enregistrée';
    el('owner-salon-description').textContent = salon.description || 'Ajoutez une présentation du salon dans les paramètres.';
    el('owner-salon-phone').textContent = salon.telephone || 'Non renseigné';
    el('owner-salon-services').textContent = `${state.catalogue.length} coiffures`;
    el('owner-public-link').href = salon.url_publique;
    el('owner-salon-hours').replaceChildren();
    if (!Object.keys(salon.horaires).length) el('owner-salon-hours').append(node('p', 'small-note', 'Horaires à renseigner dans les paramètres.'));
    weekdays.forEach(day => {
      if (!salon.horaires[day]) return;
      const row = node('div'); row.append(node('dt', '', day[0].toUpperCase() + day.slice(1)), node('dd', '', salon.horaires[day])); el('owner-salon-hours').append(row);
    });
    document.body.classList.toggle('subscription-read-only', salon.abonnement?.actif === false);
  }
  function renderRate() {
    const rate = state.salon?.taux_usd_cdf;
    el('rate-reminder').hidden = Boolean(rate);
    el('finance-rate-label').textContent = rate ? `1 $ = ${rateMoney(rate)}` : 'Taux à configurer';
    el('exchange-preview').textContent = rate ? `Taux enregistré : 1 USD = ${rateMoney(rate)}` : 'Configurez votre taux avant d’enregistrer une vente ou une dépense.';
    updateFormPreview('expense'); updateFormPreview('sale'); updatePricePreviews();
  }
  function renderSaleMembers() {
    const select = el('sale-member'); const previous = select.value;
    select.replaceChildren(option('', 'Propriétaire / non attribué'));
    state.salon.equipe.forEach(member => select.append(option(member.id, member.nom)));
    if ([...select.options].some(item => item.value === previous)) select.value = previous;
  }
  function renderCategories() {
    const select = el('expense-category'); const previous = select.value;
    select.replaceChildren(option('', 'Choisir une catégorie'));
    el('ledger-category').replaceChildren(option('', 'Toutes les catégories'));
    state.categories.forEach(category => {
      el('ledger-category').append(option(category.id, category.nom));
      if (category.actif) select.append(option(category.id, category.nom));
    });
    if ([...select.options].some(item => item.value === previous)) select.value = previous;
    const shortcuts = el('expense-shortcuts'); shortcuts.replaceChildren();
    ['Alcool', 'Coton', 'Peignes', 'Tondeuse', 'Lames'].forEach(prefix => {
      const category = state.categories.find(item => item.actif && item.nom.startsWith(prefix));
      if (!category) return;
      const button = node('button', '', prefix === 'Alcool' ? 'Alcool / désinfectant' : category.nom); button.type = 'button'; button.dataset.category = category.id;
      button.addEventListener('click', () => { select.value = category.id; if (!el('expense-label').value) el('expense-label').value = category.nom; operations.expense = null; updateCategoryShortcuts(); });
      shortcuts.append(button);
    });
    updateCategoryShortcuts();
    el('category-list').replaceChildren();
    state.categories.forEach(category => {
      const row = node('div', `category-item${category.actif ? '' : ' inactive'}`); const info = node('div', '', category.nom);
      info.append(node('small', '', category.personnalisee ? category.actif ? 'Catégorie de votre salon' : 'Archivée' : 'Catégorie de base'));
      row.append(info);
      if (category.personnalisee) {
        const button = node('button', 'text-button', category.actif ? 'Archiver' : 'Réactiver'); button.type = 'button';
        button.addEventListener('click', () => action(button, async () => {
          await api(`/api/finances/categories/${category.id}/`, 'PATCH', {actif: !category.actif});
          state.categories = await api('/api/finances/categories/'); renderCategories(); announce('Catégorie mise à jour.');
        })); row.append(button);
      }
      el('category-list').append(row);
    });
  }
  function updateCategoryShortcuts() {
    document.querySelectorAll('[data-category]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.category === el('expense-category').value)));
  }
  el('expense-category').addEventListener('change', updateCategoryShortcuts);
  el('category-form').addEventListener('submit', event => {
    event.preventDefault(); action(event.currentTarget, async () => {
      await api('/api/finances/categories/', 'POST', {nom: el('category-name').value.trim()});
      state.categories = await api('/api/finances/categories/'); renderCategories(); el('category-name').value = ''; announce('Catégorie ajoutée.');
    });
  });
  function updateDirty() {
    el('save-prices').disabled = savingPrices || !drafts.size;
    el('save-prices').textContent = savingPrices ? 'Enregistrement…' : drafts.size ? `Enregistrer ${drafts.size} tarif${drafts.size > 1 ? 's' : ''}` : 'Enregistrer les tarifs';
    el('revert-prices').disabled = savingPrices || !drafts.size;
  }
  function renderCatalogue() {
    const root = el('owner-catalogue-list'); root.replaceChildren();
    state.catalogue.forEach(item => {
      const card = node('article', 'owner-price-card'); card.dataset.prestation = item.id;
      if (item.coiffure.photo_url) {
        const photo = node('img'); photo.src = item.coiffure.photo_url; photo.alt = `Modèle ${item.coiffure.nom}`; photo.loading = 'lazy'; photo.decoding = 'async'; card.append(photo);
      } else card.append(node('div', 'price-placeholder', item.coiffure.symbole));
      card.append(node('h3', '', item.coiffure.nom), node('p', '', `${item.coiffure.categorie} · ${audiences[item.coiffure.public] || 'Prestation générale'}`));
      const fields = node('div', 'owner-price-fields'); const amountGroup = node('div');
      const current = drafts.get(item.id) || item;
      const displayPrice = converted(current.prix, current.devise_prix);
      card.classList.toggle('dirty', drafts.has(item.id));
      const amountLabel = node('label', '', `Prix du service (${state.currency})`); amountLabel.htmlFor = `tarif-${item.id}`;
      const amount = node('input'); amount.id = amountLabel.htmlFor; amount.type = 'number'; amount.min = '0'; amount.max = '99999999.99'; amount.step = '0.01'; amount.inputMode = 'decimal'; amount.placeholder = 'À configurer'; amount.value = displayPrice === null ? '' : String(Math.round((displayPrice + Number.EPSILON) * 100) / 100);
      if (current.prix !== null && displayPrice === null) amount.placeholder = 'Taux à configurer';
      amount.disabled = savingPrices;
      const preview = node('p', 'price-converted'); preview.dataset.pricePreview = item.id;
      function changePrice() {
        const value = {id: item.id, prix: amount.value === '' ? null : amount.value, devise_prix: state.currency};
        const unchanged = (value.prix === null ? item.prix === null : item.prix !== null && Number(value.prix) === Number(item.prix)) && value.devise_prix === item.devise_prix;
        if (unchanged) drafts.delete(item.id); else drafts.set(item.id, value);
        card.classList.toggle('dirty', !unchanged); preview.textContent = conversionText(value.prix, value.devise_prix); updateDirty(); filterCatalogue();
      }
      amount.addEventListener('input', changePrice);
      amountGroup.append(amountLabel, amount); fields.append(amountGroup); card.append(fields, preview); root.append(card);
    });
    updatePricePreviews(); filterCatalogue(); renderSaleServices(); renderSalon(); updateDirty();
  }
  function updatePricePreviews() {
    state.catalogue.forEach(item => {
      const preview = document.querySelector(`[data-price-preview="${item.id}"]`);
      if (preview) { const value = drafts.get(item.id) || item; preview.textContent = conversionText(value.prix, value.devise_prix); }
    });
  }
  function filterCatalogue() {
    const words = normalize(el('owner-catalogue-search').value).split(/\s+/).filter(Boolean);
    const gender = el('owner-catalogue-gender').value; const prices = el('owner-catalogue-price-filter').value;
    let shown = 0;
    state.catalogue.forEach(item => {
      const audience = item.coiffure.public;
      const genderMatch = !gender || (gender === 'general' ? !audience : (gender === 'femmes' ? ['FEMME_ADULTE', 'FILLE'] : ['HOMME_ADULTE', 'GARCON']).includes(audience));
      const hasPrice = (drafts.get(item.id) || item).prix !== null;
      const priceMatch = !prices || (prices === 'missing' ? !hasPrice : hasPrice);
      const visible = genderMatch && priceMatch && words.every(word => normalize(`${item.coiffure.nom} ${item.coiffure.categorie}`).includes(word));
      document.querySelector(`[data-prestation="${item.id}"]`).hidden = !visible; if (visible) shown++;
    });
    el('owner-catalogue-count').textContent = `${shown} / ${state.catalogue.length} coiffures`;
    el('owner-catalogue-empty').hidden = shown !== 0;
  }
  el('owner-catalogue-search').addEventListener('input', filterCatalogue);
  ['owner-catalogue-gender', 'owner-catalogue-price-filter'].forEach(id => el(id).addEventListener('change', filterCatalogue));
  el('revert-prices').addEventListener('click', () => { drafts.clear(); renderCatalogue(); });
  el('save-prices').addEventListener('click', async () => {
    if (savingPrices || !drafts.size) return;
    for (const value of drafts.values()) { if (!el(`tarif-${value.id}`).reportValidity()) return; }
    savingPrices = true; updateDirty();
    const controls = [...el('owner-catalogue-list').querySelectorAll('input,select')]; controls.forEach(control => { control.disabled = true; });
    try {
      state.catalogue = (await api('/api/salons/proprietaire/catalogue/', 'PATCH', {prestations: [...drafts.values()]})).prestations;
      drafts.clear(); renderCatalogue(); announce('Vos tarifs ont été enregistrés.'); await loadReport();
    } catch (error) { announce(error.message, true); }
    finally { savingPrices = false; controls.forEach(control => { control.disabled = false; }); updateDirty(); }
  });
  window.addEventListener('beforeunload', event => { if (drafts.size) { event.preventDefault(); event.returnValue = ''; } });
  function renderSaleServices() {
    const select = el('sale-service'); const previous = select.value;
    select.replaceChildren(option('', 'Autre recette / saisie libre'));
    state.catalogue.forEach(item => select.append(option(item.id, `${item.coiffure.nom}${item.prix === null ? ' · prix à renseigner' : ' · ' + money(item.prix, item.devise_prix)}`)));
    if ([...select.options].some(item => item.value === previous)) select.value = previous;
  }
  function fillSalePrice() {
    if (edits.sale) return;
    const item = state.catalogue.find(row => String(row.id) === el('sale-service').value);
    if (!item) return;
    el('sale-label').value = item.coiffure.nom;
    if (item.prix !== null && ['CDF', 'USD'].includes(item.devise_prix)) {
      el('sale-currency').value = item.devise_prix;
      el('sale-amount').value = (Number(item.prix) * Number(el('sale-quantity').value || 1)).toFixed(2);
    } else el('sale-amount').value = '';
    operations.sale = null; updateFormPreview('sale');
  }
  el('sale-service').addEventListener('change', fillSalePrice);
  el('sale-quantity').addEventListener('input', fillSalePrice);
  function updateFormPreview(kind) {
    const amount = el(`${kind}-amount`).value; const currency = el(`${kind}-currency`).value;
    const rate = edits[kind]?.taux_change || state.salon?.taux_usd_cdf;
    const preview = el(`${kind}-conversion`);
    if (!rate) { preview.textContent = 'Configurez votre taux USD/CDF dans les paramètres avant l’enregistrement.'; return; }
    if (!amount) { preview.textContent = `Taux ${edits[kind] ? 'historique' : 'utilisé'} : 1 USD = ${rateMoney(rate)}`; return; }
    const convertedAmount = converted(amount, currency, state.currency, rate);
    preview.textContent = `Montant affiché : ${money(convertedAmount)} · taux ${edits[kind] ? 'historique' : 'utilisé'} : 1 USD = ${rateMoney(rate)}`;
  }
  function resetEntry(kind) {
    el(`${kind}-form`).reset(); edits[kind] = null; operations[kind] = null;
    el(`${kind}-date`).value = today(); el(`${kind}-currency`).value = state.currency;
    el(`${kind}-error`).hidden = true; el(`cancel-${kind}-edit`).hidden = true;
    el(kind === 'expense' ? 'expense-form-title' : 'sale-form-title').textContent = kind === 'expense' ? 'Ajouter une dépense' : 'Enregistrer une vente';
    el(`save-${kind}`).textContent = kind === 'expense' ? 'Enregistrer la dépense' : 'Enregistrer la vente';
    updateFormPreview(kind); updateCategoryShortcuts();
  }
  function operationId() {
    if (crypto.randomUUID) return crypto.randomUUID();
    const bytes = crypto.getRandomValues(new Uint8Array(16)); bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128;
    const hex = [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
    return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
  }
  ['expense', 'sale'].forEach(kind => {
    const form = el(`${kind}-form`); el(`${kind}-date`).max = today(); el(`${kind}-date`).value = today();
    form.addEventListener('input', () => { operations[kind] = null; updateFormPreview(kind); });
    form.addEventListener('change', () => { operations[kind] = null; updateFormPreview(kind); });
    el(`cancel-${kind}-edit`).addEventListener('click', () => resetEntry(kind));
    form.addEventListener('submit', event => {
      event.preventDefault(); action(form, async () => {
        const original = edits[kind];
        const body = {type: kind === 'expense' ? 'DEPENSE' : 'RECETTE', libelle: el(`${kind}-label`).value.trim(), montant: el(`${kind}-amount`).value,
          devise: el(`${kind}-currency`).value, date: el(`${kind}-date`).value, mode_paiement: el(`${kind}-payment`).value, note: el(`${kind}-note`).value.trim(),
          categorie: kind === 'expense' ? Number(el('expense-category').value) : null,
          prestation: kind === 'sale' && el('sale-service').value ? Number(el('sale-service').value) : null,
          coiffeur: kind === 'sale' && el('sale-member').value ? el('sale-member').value : null, quantite: kind === 'sale' ? Number(el('sale-quantity').value) : 1};
        if (original) body.revision = original.revision;
        else { operations[kind] ||= operationId(); body.cle_operation = operations[kind]; }
        await api(original ? `/api/finances/mouvements/${original.id}/` : '/api/finances/mouvements/', original ? 'PATCH' : 'POST', body);
        resetEntry(kind); announce(original ? 'Écriture corrigée.' : kind === 'expense' ? 'Dépense enregistrée.' : 'Vente enregistrée.');
        await Promise.all([loadReport(), loadLedger()]);
      }, el(`${kind}-error`));
    });
  });
  function period() {
    const now = new Date(); const end = new Date(now); const start = new Date(now);
    const type = el('report-period').value;
    if (type === 'month') start.setDate(1);
    if (type === 'week') start.setDate(start.getDate() - 6);
    if (type === 'lastmonth') { start.setDate(1); start.setMonth(start.getMonth() - 1); end.setDate(0); }
    if (type === 'custom') return {debut: el('report-start').value, fin: el('report-end').value};
    return {debut: dateValue(start), fin: dateValue(end)};
  }
  async function loadReport() {
    const selected = period();
    if (!selected.debut || !selected.fin || selected.debut > selected.fin) throw new Error('Choisissez une période valide.');
    const request = ++reportRequest;
    const report = await api(`/api/finances/rapport/?${new URLSearchParams(selected)}`);
    if (request !== reportRequest) return;
    state.report = report; renderReport();
  }
  el('report-start').value = dateValue(new Date(new Date().getFullYear(), new Date().getMonth(), 1)); el('report-end').value = today();
  el('report-period').addEventListener('change', () => { el('report-custom').hidden = el('report-period').value !== 'custom'; if (el('report-period').value !== 'custom') loadReport().catch(error => announce(error.message, true)); });
  el('apply-report').addEventListener('click', event => action(event.currentTarget, loadReport));
  function transactionRow(row) {
    const root = node('div', 'transaction-row'); const sign = node('span', `transaction-sign${row.type === 'RECETTE' ? ' income' : ''}`, row.type === 'RECETTE' ? '↗' : '↘'); sign.setAttribute('aria-hidden', 'true');
    const info = node('div'); info.append(node('p', '', row.libelle), node('small', '', `${niceDate(row.date)} · ${row.type === 'RECETTE' ? 'Vente' : row.categorie_nom || 'Dépense'}`));
    root.append(sign, info, node('strong', '', financialMoney(row))); return root;
  }
  function renderReport() {
    if (!state.report) return;
    const report = state.report;
    el('metric-revenue').textContent = money(report.recettes[state.currency]); el('metric-expenses').textContent = money(report.depenses[state.currency]);
    el('metric-balance').textContent = money(report.solde[state.currency]); el('metric-balance').closest('.metric').classList.toggle('negative', Number(report.solde[state.currency]) < 0);
    el('metric-sales-count').textContent = `${report.nombre_ventes} prestation${report.nombre_ventes > 1 ? 's' : ''} enregistrée${report.nombre_ventes > 1 ? 's' : ''}`;
    el('metric-expense-count').textContent = `${report.nombre_depenses} dépense${report.nombre_depenses > 1 ? 's' : ''}`;
    el('metric-catalogue').textContent = report.nombre_coiffures;
    el('metric-missing-prices').textContent = report.tarifs_manquants ? `${report.tarifs_manquants} tarif${report.tarifs_manquants > 1 ? 's' : ''} à configurer` : 'Tous les tarifs sont configurés';
    el('dashboard-subtitle').textContent = `Du ${niceDate(report.debut)} au ${niceDate(report.fin)} · aujourd’hui : ${money(report.aujourdhui.recettes[state.currency])} de ventes.`;
    el('dashboard-team-count').textContent = `${report.membres} coiffeur${report.membres > 1 ? 's' : ''}`;
    const recent = el('recent-transactions'); recent.replaceChildren();
    if (!report.recents.length) empty(recent, 'Aucune écriture sur cette période. Enregistrez votre première vente ou dépense.');
    else report.recents.forEach(row => recent.append(transactionRow(row)));
    const categories = el('expense-breakdown'); categories.replaceChildren();
    if (!report.categories.length) empty(categories, 'Aucune dépense sur cette période.');
    report.categories.forEach(category => {
      const row = node('div', 'breakdown-row'); const heading = node('div'); heading.append(node('span', '', category.nom), node('strong', '', money(category.montants[state.currency])));
      const track = node('div', 'breakdown-track'); const fill = node('span'); fill.style.width = `${Number(report.depenses[state.currency]) ? Number(category.montants[state.currency]) / Number(report.depenses[state.currency]) * 100 : 0}%`;
      track.append(fill); row.append(heading, track); categories.append(row);
    });
    const team = el('team-performance'); team.replaceChildren();
    if (!report.equipe.length) empty(team, 'Les ventes attribuées à votre équipe apparaîtront ici.');
    report.equipe.forEach(member => {
      const row = node('div', 'transaction-row'); const info = node('div'); info.append(node('p', '', member.nom), node('small', '', `${member.nombre} prestation${member.nombre > 1 ? 's' : ''}`));
      row.append(info, node('strong', '', money(member.montants[state.currency]))); team.append(row);
    });
    const chart = el('activity-chart'); chart.replaceChildren(); el('chart-currency').textContent = state.currency;
    if (!report.jours.length) { empty(chart, 'Vos ventes et dépenses apparaîtront ici.'); return; }
    // Jusqu’à 31 points ; les longues périodes sont regroupées par mois.
    let days = report.jours;
    if (days.length > 31) {
      const buckets = new Map();
      days.forEach(day => { const key = day.date.slice(0, 7); const bucket = buckets.get(key) || {date: key, recettes: {[state.currency]: 0}, depenses: {[state.currency]: 0}};
        bucket.recettes[state.currency] += Number(day.recettes[state.currency]); bucket.depenses[state.currency] += Number(day.depenses[state.currency]); buckets.set(key, bucket); });
      days = [...buckets.values()];
    }
    const max = Math.max(...days.flatMap(day => [Number(day.recettes[state.currency]), Number(day.depenses[state.currency])]), 1);
    days.forEach(day => {
      const column = node('div', 'chart-day'); const bars = node('div', 'chart-bars');
      const title = `${day.date} : ventes ${money(day.recettes[state.currency])}, dépenses ${money(day.depenses[state.currency])}`;
      column.title = title; column.setAttribute('aria-label', title); column.tabIndex = 0;
      const sales = node('i'); sales.style.height = `${Number(day.recettes[state.currency]) / max * 100}%`;
      const expenses = node('i', 'expense-bar'); expenses.style.height = `${Number(day.depenses[state.currency]) / max * 100}%`;
      bars.append(sales, expenses); column.append(bars, node('small', '', day.date.length === 7 ? day.date.slice(5) + '/' + day.date.slice(0, 4) : day.date.slice(8) + '/' + day.date.slice(5, 7))); chart.append(column);
    });
  }
  function ledgerQuery() {
    const query = new URLSearchParams();
    [['debut', 'ledger-start'], ['fin', 'ledger-end'], ['type', 'ledger-type'], ['recherche', 'ledger-search'], ['categorie', 'ledger-category']].forEach(([key, id]) => { if (el(id).value) query.set(key, el(id).value); });
    query.set('annules', el('ledger-canceled').checked ? 'true' : 'false'); return query;
  }
  async function loadLedger() {
    const request = ++ledgerRequest; const query = ledgerQuery(); query.set('page', state.page);
    const ledger = await api(`/api/finances/mouvements/?${query}`);
    if (request !== ledgerRequest) return;
    state.ledger = ledger; state.page = ledger.page; renderLedger();
    const exportQuery = ledgerQuery();
    el('export-ledger').href = `/api/finances/export/?${exportQuery}`;
  }
  function editEntry(row) {
    const kind = row.type === 'DEPENSE' ? 'expense' : 'sale'; edits[kind] = row; operations[kind] = null;
    ['label', 'amount', 'currency', 'date', 'payment', 'note'].forEach((field, index) => { el(`${kind}-${field}`).value = row[['libelle', 'montant', 'devise', 'date', 'mode_paiement', 'note'][index]]; });
    if (kind === 'expense') {
      if (![...el('expense-category').options].some(item => item.value === String(row.categorie))) el('expense-category').append(option(row.categorie, `${row.categorie_nom} (archivée)`));
      el('expense-category').value = row.categorie;
    } else {
      if (row.prestation && ![...el('sale-service').options].some(item => item.value === String(row.prestation))) el('sale-service').append(option(row.prestation, `${row.libelle} (hors catalogue actif)`));
      if (row.coiffeur && ![...el('sale-member').options].some(item => item.value === String(row.coiffeur))) el('sale-member').append(option(row.coiffeur, `${row.coiffeur_nom} (ancien membre)`));
      el('sale-service').value = row.prestation || ''; el('sale-member').value = row.coiffeur || ''; el('sale-quantity').value = row.quantite;
    }
    el(kind === 'expense' ? 'expense-form-title' : 'sale-form-title').textContent = 'Corriger une écriture'; el(`save-${kind}`).textContent = 'Enregistrer la correction';
    el(`cancel-${kind}-edit`).hidden = false; el(`${kind}-error`).hidden = true; updateFormPreview(kind); updateCategoryShortcuts(); openFinance(kind === 'expense' ? 'depenses' : 'recettes');
  }
  function renderLedger() {
    if (!state.ledger) return;
    const ledger = state.ledger; const root = el('ledger-list'); root.replaceChildren();
    el('ledger-page').textContent = `${ledger.total} écritures · page ${ledger.page} / ${ledger.pages}`; el('ledger-prev').disabled = ledger.page <= 1; el('ledger-next').disabled = ledger.page >= ledger.pages;
    if (!ledger.resultats.length) { empty(root, 'Aucune écriture ne correspond aux filtres.'); return; }
    const wrapper = node('div', 'ledger-table-wrap'); const table = node('table', 'ledger-table'); const head = node('thead'); const headings = node('tr');
    ['Date', 'Écriture', 'Montant', 'Paiement', 'Actions'].forEach(title => { const th = node('th', '', title); th.scope = 'col'; headings.append(th); }); head.append(headings); table.append(head);
    const body = node('tbody');
    ledger.resultats.forEach(row => {
      const line = node('tr', row.annule ? 'canceled' : ''); line.append(node('td', '', niceDate(row.date)));
      const name = node('td', '', row.libelle); name.append(node('small', '', `${row.type === 'DEPENSE' ? row.categorie_nom || 'Dépense' : 'Vente'}${row.coiffeur_nom ? ' · ' + row.coiffeur_nom : ''}`));
      if (row.note) name.append(node('small', '', row.note));
      if (row.annule) name.append(node('small', '', `Annulée : ${row.motif_annulation}`));
      const amount = node('td', 'ledger-amount', financialMoney(row)); amount.append(node('small', '', `Original : ${money(row.montant, row.devise)}`), node('small', '', `1 USD = ${rateMoney(row.taux_change)}`));
      line.append(name, amount, node('td', '', {ESPECES: 'Espèces', MOBILE_MONEY: 'Mobile money', BANQUE: 'Banque'}[row.mode_paiement]));
      const actions = node('td');
      if (!row.annule) {
        const group = node('div', 'ledger-row-actions'); const edit = node('button', '', 'Corriger'); edit.type = 'button'; edit.addEventListener('click', () => editEntry(row));
        const cancel = node('button', 'cancel-action', 'Annuler'); cancel.type = 'button'; cancel.addEventListener('click', () => { cancelRow = row; el('cancel-movement-reason').value = ''; el('cancel-movement-error').hidden = true; el('cancel-movement-dialog').showModal(); });
        group.append(edit, cancel); actions.append(group);
      } else actions.append(node('span', 'badge neutral', 'Annulée'));
      line.append(actions); body.append(line);
    });
    table.append(body); wrapper.append(table); root.append(wrapper);
  }
  el('ledger-filter-form').addEventListener('submit', event => { event.preventDefault(); state.page = 1; action(event.currentTarget, loadLedger); });
  el('ledger-prev').addEventListener('click', () => { state.page--; loadLedger().catch(error => announce(error.message, true)); });
  el('ledger-next').addEventListener('click', () => { state.page++; loadLedger().catch(error => announce(error.message, true)); });
  el('close-cancel-dialog').addEventListener('click', () => el('cancel-movement-dialog').close());
  el('cancel-movement-form').addEventListener('submit', event => { event.preventDefault(); action(event.currentTarget, async () => {
    await api(`/api/finances/mouvements/${cancelRow.id}/`, 'DELETE', {motif: el('cancel-movement-reason').value.trim(), revision: cancelRow.revision});
    el('cancel-movement-dialog').close(); announce('Écriture annulée. Les totaux ont été actualisés.'); await Promise.all([loadLedger(), loadReport()]);
  }, el('cancel-movement-error')); });
  el('exchange-rate').addEventListener('input', () => { const value = el('exchange-rate').value; el('exchange-preview').textContent = Number(value) > 0 ? `Nouveau taux proposé : 1 USD = ${rateMoney(value)}` : 'Saisissez un taux supérieur à zéro.'; });
  el('exchange-form').addEventListener('submit', event => { event.preventDefault(); action(event.currentTarget, async () => {
    state.salon = await api('/api/salons/proprietaire/', 'PATCH', {taux_usd_cdf: el('exchange-rate').value});
    renderRate(); renderCatalogue(); announce('Taux enregistré. Les écritures précédentes conservent leur taux historique.');
  }); });
  el('salon-settings-form').addEventListener('submit', event => { event.preventDefault(); action(event.currentTarget, async () => {
    const hours = {}; weekdays.forEach(day => { const value = el(`hours-${day}`).value.trim(); if (value) hours[day] = value; });
    state.salon = await api('/api/salons/proprietaire/', 'PATCH', {nom: el('settings-name').value.trim(), telephone: el('settings-phone').value.trim(), adresse: el('settings-address').value.trim(), description: el('settings-description').value.trim(), horaires: hours});
    renderSalon(); document.dispatchEvent(new CustomEvent('salonpro:salon-updated', {detail: state.salon})); announce('Informations du salon enregistrées.');
  }); });
  el('salon-logo-form').addEventListener('submit', event => { event.preventDefault(); action(event.currentTarget, async () => {
    const body = new FormData(); body.append('logo', el('settings-logo').files[0]);
    await api('/api/salons/proprietaire/logo/', 'POST', body);
    el('owner-salon-logo').src = `/api/salons/configuration/logo/?v=${Date.now()}`;
    const qr = document.querySelector('.qr-share-card>img'); if (qr) qr.src = `/api/salons/configuration/qr/?affiche=1&v=${Date.now()}`;
    el('salon-logo-form').reset(); announce('Logo du salon mis à jour. Téléchargez à nouveau vos affiches PDF.');
  }); });
  el('profile-birthday').max = today();
  el('owner-profile-form').addEventListener('submit', event => { event.preventDefault(); action(event.currentTarget, async () => {
    const body = new FormData(); body.append('prenom', el('profile-firstname').value.trim()); body.append('nom', el('profile-lastname').value.trim()); body.append('post_nom', el('profile-postname').value.trim()); body.append('date_naissance', el('profile-birthday').value);
    body.append('telephones', JSON.stringify(el('profile-phones').value.split(/\n/).map(value => value.trim()).filter(Boolean)));
    if (el('profile-picture').files[0]) body.append('photo', el('profile-picture').files[0]);
    await api('/api/auth/profil/', 'POST', body); el('owner-profile-photo').src = `/api/auth/profil/photo/?v=${Date.now()}`;
    el('title-accueil').textContent = `Bonjour, ${el('profile-firstname').value.trim()} 👋`;
    document.querySelector('.owner-profile-heading h2').textContent = `${el('profile-firstname').value.trim()} ${el('profile-lastname').value.trim()}`;
    announce('Votre profil a été enregistré.');
  }); });
  async function refreshAll() {
    if (!state.csrf) state.csrf = (await api('/api/auth/configuration/')).csrf_token;
    const results = await Promise.all([api('/api/salons/proprietaire/'), api('/api/salons/proprietaire/catalogue/'), api('/api/finances/categories/')]);
    state.salon = results[0]; state.categories = results[2];
    document.body.classList.toggle('subscription-read-only', state.salon.abonnement?.actif === false);
    if (!drafts.size) { state.catalogue = results[1].prestations; renderCatalogue(); }
    fillSettings(); renderCategories(); await Promise.all([loadReport(), loadLedger()]);
    el('owner-loading').hidden = true;
  }
  async function loadSalonSelector() {
    const data = await api('/api/salons/proprietaire/salons/');
    const select = el('owner-salon-select');
    select.replaceChildren(...data.salons.map(salon => {
      const item = option(salon.id, salon.nom);
      if (!salon.abonnement_actif) item.textContent += ' · Lecture seule';
      return item;
    }));
    select.value = data.salon_actif;
    select.hidden = data.salons.length < 2;
  }
  el('owner-salon-select').addEventListener('change', async event => {
    event.currentTarget.disabled = true;
    try {
      await api('/api/salons/proprietaire/selection/', 'POST', {salon_id: event.currentTarget.value});
      window.location.reload();
    } catch (error) { event.currentTarget.disabled = false; announce(error.message, true); }
  });
  el('owner-create-salon').addEventListener('click', async event => {
    const button = event.currentTarget; button.disabled = true;
    try {
      const result = await api('/api/salons/proprietaire/creer/', 'POST', {});
      window.location.assign(result.configuration_url);
    } catch (error) { button.disabled = false; announce(error.message, true); }
  });
  const writeOnlySelectors = '#expense-form, #sale-form, #category-form, #exchange-form, #salon-settings-form, #salon-logo-form, #owner-catalogue-list, #save-prices, #revert-prices, .ledger-row-actions, #view-equipe .team-decisions, #team-requests, #team-members, #orders-toggle, #view-catalogue .page-heading a';
  document.addEventListener('click', event => {
    if (!document.body.classList.contains('subscription-read-only') || !event.target.closest('button, a, [role="button"]')?.closest(writeOnlySelectors)) return;
    event.preventDefault();
    announce('Votre salon est en lecture seule. Renouvelez l’abonnement pour reprendre les opérations.');
  }, true);
  document.addEventListener('submit', event => {
    if (!document.body.classList.contains('subscription-read-only') || !event.target.matches('#expense-form, #sale-form, #category-form, #exchange-form, #salon-settings-form, #salon-logo-form, #cancel-movement-form')) return;
    event.preventDefault();
    announce('Votre salon est en lecture seule. Renouvelez l’abonnement pour reprendre les opérations.');
  }, true);
  el('refresh-owner').addEventListener('click', event => action(event.currentTarget, refreshAll));
  document.addEventListener('salonpro:team-updated', () => { if (state.salon) api('/api/salons/proprietaire/').then(salon => { state.salon = salon; renderSaleMembers(); return loadReport(); }).catch(error => announce(error.message, true)); });
  (async () => {
    try {
      state.csrf = (await api('/api/auth/configuration/')).csrf_token;
      await loadSalonSelector();
      await refreshAll();
      try { const currency = localStorage.getItem(`salonpro-devise-${state.salon.id}`); if (['CDF', 'USD'].includes(currency)) setCurrency(currency); } catch {}
      resetEntry('expense'); resetEntry('sale'); el('owner-loading').hidden = true;
    } catch (error) { el('owner-loading').textContent = 'Chargement impossible. Utilisez « Actualiser » pour réessayer.'; announce(error.message, true); }
  })();
})();
