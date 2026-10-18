'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const state = {section: 'overview', salonsPage: 1, paymentsPage: 1, expensesPage: 1, stylistsPage: 1, data: null, salons: [], expenses: []};
  const today = new Date();
  const dateValue = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  const start = new Date(today.getFullYear(), today.getMonth(), 1);
  $('global-start').value = dateValue(start); $('global-end').value = dateValue(today);
  const currency = value => Number(value || 0).toLocaleString('fr-FR', {maximumFractionDigits: 2});
  const date = value => value ? new Date(value).toLocaleDateString('fr-FR') : '—';
  const month = value => new Date(`${value}-01T12:00:00`).toLocaleDateString('fr-FR', {month: 'short', year: '2-digit'});
  const cookie = name => document.cookie.split('; ').find(row => row.startsWith(`${name}=`))?.split('=').slice(1).join('=') || '';
  function node(tag, className, text) { const item = document.createElement(tag); if (className) item.className = className; if (text !== undefined) item.textContent = text; return item; }
  function cell(row, text, className = '') { const item = node('td', className, text); row.append(item); return item; }
  function emptyRow(root, columns, text) { const row = node('tr'); const value = node('td', 'empty-cell', text); value.colSpan = columns; row.append(value); root.replaceChildren(row); }
  function alert(message, error = false) { const box = $('admin-alert'); box.hidden = !message; box.textContent = message; box.classList.toggle('is-error', error); if (message) window.scrollTo({top: 0, behavior: 'smooth'}); }
  function periodQuery(extra = {}) { return new URLSearchParams({debut: $('global-start').value, fin: $('global-end').value, ...extra}); }
  async function api(path, method = 'GET', body) {
    const headers = {'Accept': 'application/json'};
    const options = {method, credentials: 'same-origin', headers};
    if (body !== undefined) { headers['Content-Type'] = 'application/json'; headers['X-CSRFToken'] = decodeURIComponent(cookie('csrftoken')); options.body = JSON.stringify(body); }
    let response;
    try { response = await fetch(path, options); }
    catch { throw new Error('Le serveur ne répond pas. Vérifiez votre connexion.'); }
    const result = await response.json().catch(() => { throw new Error('Le serveur a renvoyé une réponse illisible.'); });
    if (!response.ok || !result.succes) {
      const detail = result.erreur?.details;
      const message = typeof detail === 'string' ? detail : detail ? Object.values(detail).flat().join(' ') : result.message;
      throw new Error(message || (response.status === 403 ? 'Accès refusé.' : 'La demande a échoué.'));
    }
    return result.donnees;
  }
  async function logoutAdmin(button) {
    if (button.disabled) return;
    button.disabled = true;
    try {
      await api('/api/auth/deconnexion/', 'POST', {});
      window.location.replace('/');
    } catch (error) {
      button.disabled = false;
      alert(error.message, true);
    }
  }
  document.querySelectorAll('#admin-logout, [data-admin-logout]').forEach(button => button.addEventListener('click', () => logoutAdmin(button)));
  function setPage(section) {
    state.section = section;
    document.querySelectorAll('.admin-section').forEach(item => item.classList.toggle('active', item.id === `section-${section}`));
    document.querySelectorAll('.admin-nav').forEach(item => item.classList.toggle('active', item.dataset.section === section));
    const names = {overview: ['Vue générale', 'Pilotez la plateforme, ses abonnements et ses finances.'], salons: ['Salons', 'Répertoire et gestion des accès aux salons.'], subscriptions: ['Abonnements', 'Paiements reçus et interventions sur les accès.'], finance: ['Revenus et dépenses', 'Comptabilité de la plateforme Benda Beauté.'], stylists: ['Coiffeurs', 'Identités professionnelles et coordonnées.'], audit: ['Journal admin', 'Historique des décisions administratives.'], profile: ['Mon profil', 'Informations du compte administrateur connecté.']};
    $('page-title').textContent = names[section][0]; $('page-subtitle').textContent = names[section][1];
    alert(''); loadSection(section).catch(error => alert(error.message, true));
  }
  async function loadSection(section) {
    if (section === 'overview' || section === 'finance') await loadDashboard();
    if (section === 'salons') await loadSalons();
    if (section === 'subscriptions') { await loadDashboard(); await loadPayments(); }
    if (section === 'finance') await loadExpenses();
    if (section === 'stylists') await loadStylists();
    if (section === 'audit') await loadAudit();
  }
  function updateSubscriptionStats(data) {
    $('nav-salon-count').textContent = data.salons.total;
    $('sub-active').textContent = data.abonnements.actifs; $('sub-trial').textContent = data.abonnements.essais;
    $('sub-expired').textContent = data.abonnements.expires; $('sub-suspended').textContent = data.abonnements.suspendus;
  }
  async function loadDashboard() {
    const data = await api(`/api/administration/tableau-de-bord/?${periodQuery()}`); state.data = data; updateSubscriptionStats(data);
    $('period-label').textContent = `${date(data.debut)} – ${date(data.fin)}`;
    $('metric-salons').textContent = data.salons.total; $('metric-new-salons').textContent = `+ ${data.salons.nouveaux_periode} sur la période · ${data.salons.actifs} salons actifs`;
    $('metric-active').textContent = data.abonnements.actifs; $('metric-paid').textContent = data.abonnements.payants; $('metric-trial').textContent = data.abonnements.essais;
    $('metric-stylists').textContent = data.comptes.coiffeurs; $('metric-revenue-cdf').textContent = `${currency(data.finance.revenus.CDF)} FC`;
    $('metric-revenue-usd').textContent = `${currency(data.finance.revenus.USD)} USD · ${data.finance.nombre_paiements} paiement(s)`;
    $('metric-salon-revenue-cdf').textContent = `${currency(data.finance.revenus_salons.CDF)} FC`;
    $('metric-salon-revenue-usd').textContent = `${currency(data.finance.revenus_salons.USD)} USD · recettes enregistrées par les salons`;
    $('metric-expense-cdf').textContent = `${currency(data.finance.depenses.CDF)} FC`; $('metric-expense-usd').textContent = `${currency(data.finance.depenses.USD)} USD · ${data.finance.nombre_depenses} charge(s)`;
    $('metric-net-cdf').textContent = `${currency(data.finance.net.CDF)} FC`; $('metric-net-usd').textContent = `${currency(data.finance.net.USD)} USD · résultat séparé par devise`;
    $('finance-income-cdf').textContent = `${currency(data.finance.revenus.CDF)} FC`; $('finance-income-usd').textContent = `${currency(data.finance.revenus.USD)} USD`;
    $('finance-cost-cdf').textContent = `${currency(data.finance.depenses.CDF)} FC`; $('finance-cost-usd').textContent = `${currency(data.finance.depenses.USD)} USD`;
    $('finance-net-cdf').textContent = `${currency(data.finance.net.CDF)} FC`; $('finance-net-usd').textContent = `${currency(data.finance.net.USD)} USD`;
    $('finance-payment-count').textContent = `${data.finance.nombre_paiements} paiements reçus`; $('finance-expense-count').textContent = `${data.finance.nombre_depenses} dépenses actives`;
    renderChart(data.evolution); renderBreakdown(data); renderRecent(data);
  }
  function renderChart(rows) {
    const root = $('finance-chart'); root.replaceChildren();
    if (!rows.length) { root.append(node('p', 'empty-note', 'Aucune activité financière sur cette période.')); return; }
    const max = Math.max(1, ...rows.flatMap(item => [Number(item.revenus.CDF), Number(item.depenses.CDF)]));
    rows.slice(-18).forEach(item => {
      const group = node('div', 'chart-month'); const bars = node('div', 'chart-bars');
      const revenue = node('i', 'bar-income'); const cost = node('i', 'bar-cost');
      revenue.style.height = `${Math.max(3, Number(item.revenus.CDF) / max * 100)}%`; cost.style.height = `${Math.max(3, Number(item.depenses.CDF) / max * 100)}%`;
      revenue.title = `${currency(item.revenus.CDF)} FC encaissés`; cost.title = `${currency(item.depenses.CDF)} FC dépensés`;
      bars.append(revenue, cost); group.append(bars, node('small', '', month(item.mois))); root.append(group);
    });
  }
  function renderBreakdown(data) {
    const root = $('subscription-breakdown'); root.replaceChildren();
    [['Payants', data.abonnements.payants, 'good'], ['Essais', data.abonnements.essais, 'trial'], ['Expirés', data.abonnements.expires, 'muted'], ['Suspendus', data.abonnements.suspendus, 'bad']].forEach(([label, value, style]) => {
      const row = node('div', 'subscription-row'); row.append(node('span', `status-dot ${style}`), node('span', '', label), node('strong', '', value)); root.append(row);
    });
    const categories = $('expense-categories'); categories.replaceChildren();
    if (!data.finance.depenses_categories.length) categories.append(node('p', 'empty-note', 'Aucune dépense sur la période.'));
    data.finance.depenses_categories.forEach(item => { const row = node('div', 'category-row'); row.append(node('span', '', item.categorie), node('strong', '', `${currency(item.montants.CDF)} FC · ${currency(item.montants.USD)} USD`)); categories.append(row); });
  }
  function renderRecent(data) {
    const payments = $('recent-payments'); payments.replaceChildren();
    if (!data.derniers_paiements.length) payments.append(node('p', 'empty-note', 'Aucun paiement reçu sur la période.'));
    data.derniers_paiements.forEach(item => { const row = node('div', 'compact-row'); const left = node('div'); left.append(node('strong', '', item.salon), node('small', '', `${item.proprietaire} · ${date(item.date)}`)); row.append(left, node('b', '', `${currency(item.montant)} ${item.devise}`)); payments.append(row); });
    const expenses = $('recent-expenses'); expenses.replaceChildren();
    if (!data.dernières_depenses.length) expenses.append(node('p', 'empty-note', 'Aucune dépense sur la période.'));
    data.dernières_depenses.forEach(item => { const row = node('div', 'compact-row'); const left = node('div'); left.append(node('strong', '', item.libelle), node('small', '', `${item.categorie} · ${date(item.date)}`)); row.append(left, node('b', '', `${currency(item.montant)} ${item.devise}`)); expenses.append(row); });
  }
  function subscriptionBadge(data) {
    if (data.suspendu_admin) return ['Suspendu', 'badge bad'];
    if (data.statut === 'ACTIF') return ['Payant', 'badge good'];
    if (data.statut === 'ESSAI') return ['Essai', 'badge trial'];
    return ['Expiré', 'badge muted'];
  }
  async function loadSalons() {
    const query = periodQuery({recherche: $('salon-search').value, statut: $('salon-status').value, page: state.salonsPage});
    const data = await api(`/api/administration/salons/?${query}`); state.salons = data.salons;
    const root = $('salons-table'); root.replaceChildren();
    if (!data.salons.length) emptyRow(root, 7, 'Aucun salon ne correspond à votre recherche.');
    data.salons.forEach(item => {
      const row = node('tr'); const identity = cell(row, ''); identity.append(node('strong', 'table-main', item.nom), node('small', 'table-sub', item.proprietaire));
      const contact = cell(row, ''); contact.append(node('span', '', item.telephone || 'Téléphone absent'), node('small', 'table-sub', item.email_proprietaire));
      cell(row, `${item.coiffeurs} coiffeur${item.coiffeurs === 1 ? '' : 's'}`);
      const badge = subscriptionBadge(item.abonnement); const statusCell = cell(row, ''); statusCell.append(node('span', badge[1], badge[0]));
      cell(row, item.abonnement.expire_le ? date(item.abonnement.expire_le) : '—');
      const revenue = cell(row, ''); revenue.append(node('strong', 'table-main', `${currency(item.revenus.CDF)} FC`), node('small', 'table-sub', `${currency(item.revenus.USD)} USD`));
      const actions = cell(row, ''); const manage = node('button', 'button-small', 'Gérer accès'); manage.type = 'button'; manage.dataset.salonAction = item.id; manage.addEventListener('click', () => openSalonAction(item)); actions.append(manage);
      root.append(row);
    });
    $('salons-page-label').textContent = `${data.total} salons · page ${data.page} / ${data.pages}`; $('salons-prev').disabled = data.page <= 1; $('salons-next').disabled = data.page >= data.pages;
  }
  function openSalonAction(item) {
    $('action-salon-id').value = item.id; $('salon-dialog-title').textContent = item.nom; $('salon-dialog-subtitle').textContent = `${item.proprietaire} · ${subscriptionBadge(item.abonnement)[0]}`;
    $('salon-action').value = item.abonnement.suspendu_admin ? 'retablir' : 'suspendre';
    $('grant-duration-row').hidden = $('salon-action').value !== 'accorder'; $('salon-action-reason').value = ''; $('salon-action-error').hidden = true;
    $('salon-action-form').dataset.active = item.abonnement.actif ? 'true' : 'false'; $('salon-dialog').showModal();
  }
  async function loadPayments() {
    const query = periodQuery({recherche: $('payment-search').value, statut: $('payment-status').value, page: state.paymentsPage});
    const data = await api(`/api/administration/paiements/?${query}`); const root = $('payments-table'); root.replaceChildren();
    if (!data.paiements.length) emptyRow(root, 6, 'Aucun paiement sur la période sélectionnée.');
    data.paiements.forEach(item => {
      const row = node('tr'); const first = cell(row, ''); first.append(node('strong', 'table-main', item.salon), node('small', 'table-sub', date(item.date)));
      const owner = cell(row, ''); owner.append(node('span', '', item.proprietaire), node('small', 'table-sub', item.telephone || 'Téléphone absent'));
      cell(row, `${item.offre === 'ANNUEL' ? 'Annuel' : 'Mensuel'} · ${item.operateur || 'Ancien transfert'}`);
      const amount = item.montant_recu ? `${currency(item.montant_recu)} ${item.devise}` : `${currency(item.montant_tarif_cdf)} FC (référence)`; cell(row, amount);
      const statusCell = cell(row, ''); const statusClass = item.statut === 'CONFIRME' ? 'good' : item.statut === 'EN_ATTENTE' ? 'trial' : item.statut === 'REFUSE' ? 'bad' : 'muted'; statusCell.append(node('span', `badge ${statusClass}`, item.statut.replace('_', ' ')));
      const proof = cell(row, ''); if (item.preuve_url) { const link = node('a', 'table-link', 'Voir capture ↗'); link.href = item.preuve_url; link.target = '_blank'; link.rel = 'noopener'; proof.append(link); } else proof.textContent = 'Sans capture';
      root.append(row);
    });
    $('payments-page-label').textContent = `${data.total} paiements · page ${data.page} / ${data.pages}`; $('payments-prev').disabled = data.page <= 1; $('payments-next').disabled = data.page >= data.pages;
  }
  async function loadExpenses() {
    const query = periodQuery({page: state.expensesPage, archivees: $('include-archived').checked ? 'true' : 'false'});
    const data = await api(`/api/administration/depenses/?${query}`); state.expenses = data.depenses; const root = $('expenses-table'); root.replaceChildren();
    if (!data.depenses.length) emptyRow(root, 6, 'Aucune dépense à afficher. Ajoutez vos frais de plateforme.');
    data.depenses.forEach(item => {
      const row = node('tr'); cell(row, date(item.date)); cell(row, item.categorie.replaceAll('_', ' '));
      const desc = cell(row, ''); desc.append(node('strong', 'table-main', item.libelle), node('small', 'table-sub', item.fournisseur || item.note || '—'));
      cell(row, `${currency(item.montant)} ${item.devise}`); cell(row, item.archivee ? 'Archivée' : item.recurrente ? 'Récurrente' : 'Ponctuelle');
      const actions = cell(row, ''); if (!item.archivee) { const edit = node('button', 'link-button', 'Modifier'); edit.type = 'button'; edit.addEventListener('click', () => editExpense(item)); const archive = node('button', 'link-button danger-link', 'Archiver'); archive.type = 'button'; archive.addEventListener('click', () => archiveExpense(item)); actions.append(edit, archive); }
      root.append(row);
    });
    $('expenses-page-label').textContent = `${data.total} dépenses · page ${data.page} / ${data.pages}`; $('expenses-prev').disabled = data.page <= 1; $('expenses-next').disabled = data.page >= data.pages;
  }
  function resetExpenseForm() {
    $('expense-id').value = ''; $('expense-dialog-title').textContent = 'Nouvelle dépense'; $('expense-date').value = dateValue(today);
    $('expense-category').value = 'HEBERGEMENT'; $('expense-label').value = ''; $('expense-vendor').value = ''; $('expense-amount').value = ''; $('expense-currency').value = 'CDF'; $('expense-recurring').checked = false; $('expense-note').value = ''; $('expense-error').hidden = true;
  }
  function editExpense(item) {
    $('expense-id').value = item.id; $('expense-dialog-title').textContent = 'Modifier une dépense'; $('expense-date').value = item.date; $('expense-category').value = item.categorie;
    $('expense-label').value = item.libelle; $('expense-vendor').value = item.fournisseur; $('expense-amount').value = item.montant; $('expense-currency').value = item.devise; $('expense-recurring').checked = item.recurrente; $('expense-note').value = item.note; $('expense-error').hidden = true; $('expense-dialog').showModal();
  }
  async function archiveExpense(item) {
    if (!window.confirm(`Archiver « ${item.libelle} » ? Cette dépense sera retirée des totaux futurs, mais restera consultable.`)) return;
    try { await api(`/api/administration/depenses/${item.id}/`, 'DELETE', {}); alert('Dépense archivée.'); await loadExpenses(); await loadDashboard(); }
    catch (error) { alert(error.message, true); }
  }
  async function loadStylists() {
    const query = new URLSearchParams({recherche: $('stylist-search').value, page: state.stylistsPage});
    const data = await api(`/api/administration/coiffeurs/?${query}`); const root = $('stylists-table'); root.replaceChildren();
    if (!data.coiffeurs.length) emptyRow(root, 6, 'Aucun coiffeur ne correspond à votre recherche.');
    data.coiffeurs.forEach(item => {
      const row = node('tr'); const identity = cell(row, ''); identity.append(node('strong', 'table-main', item.nom), node('small', 'table-sub', item.email));
      const contact = cell(row, ''); contact.append(node('strong', 'table-main', item.telephone || 'Téléphone absent'), node('small', 'table-sub', item.telephones?.join(' · ') || ''));
      cell(row, date(item.date_naissance)); cell(row, item.salon || 'Sans salon');
      const status = cell(row, ''); status.append(node('span', `badge ${item.actif ? 'good' : 'bad'}`, item.actif ? 'Compte actif' : 'Désactivé'), node('small', 'table-sub', item.profil_complet ? 'Profil complété' : 'Profil incomplet'));
      cell(row, date(item.inscrit_le)); root.append(row);
    });
    $('stylists-page-label').textContent = `${data.total} coiffeurs · page ${data.page} / ${data.pages}`; $('stylists-prev').disabled = data.page <= 1; $('stylists-next').disabled = data.page >= data.pages;
  }
  async function loadAudit() {
    const data = await api('/api/administration/journal/'); const root = $('audit-table'); root.replaceChildren();
    if (!data.length) emptyRow(root, 6, 'Aucune action administrative enregistrée.');
    data.forEach(item => { const row = node('tr'); cell(row, date(item.date)); cell(row, item.action); cell(row, item.salon); cell(row, item.administrateur); cell(row, item.motif); cell(row, `${date(item.echeance_avant)} → ${date(item.echeance_apres)}`); root.append(row); });
  }
  document.querySelectorAll('.admin-nav').forEach(button => button.addEventListener('click', () => setPage(button.dataset.section)));
  document.querySelectorAll('[data-go]').forEach(button => button.addEventListener('click', () => setPage(button.dataset.go)));
  $('global-start').addEventListener('change', () => loadSection(state.section).catch(error => alert(error.message, true)));
  $('global-end').addEventListener('change', () => loadSection(state.section).catch(error => alert(error.message, true)));
  $('refresh-all').addEventListener('click', () => loadSection(state.section).then(() => alert('Données actualisées.')).catch(error => alert(error.message, true)));
  $('salons-refresh').addEventListener('click', () => loadSalons().catch(error => alert(error.message, true)));
  $('salon-search').addEventListener('input', () => { state.salonsPage = 1; loadSalons().catch(error => alert(error.message, true)); });
  $('salon-status').addEventListener('change', () => { state.salonsPage = 1; loadSalons().catch(error => alert(error.message, true)); });
  $('salons-prev').addEventListener('click', () => { state.salonsPage--; loadSalons().catch(error => alert(error.message, true)); }); $('salons-next').addEventListener('click', () => { state.salonsPage++; loadSalons().catch(error => alert(error.message, true)); });
  $('payments-refresh').addEventListener('click', () => loadPayments().catch(error => alert(error.message, true)));
  $('payment-search').addEventListener('input', () => { state.paymentsPage = 1; loadPayments().catch(error => alert(error.message, true)); }); $('payment-status').addEventListener('change', () => { state.paymentsPage = 1; loadPayments().catch(error => alert(error.message, true)); });
  $('payments-prev').addEventListener('click', () => { state.paymentsPage--; loadPayments().catch(error => alert(error.message, true)); }); $('payments-next').addEventListener('click', () => { state.paymentsPage++; loadPayments().catch(error => alert(error.message, true)); });
  $('expenses-refresh').addEventListener('click', () => loadExpenses().catch(error => alert(error.message, true))); $('include-archived').addEventListener('change', () => { state.expensesPage = 1; loadExpenses().catch(error => alert(error.message, true)); });
  $('expenses-prev').addEventListener('click', () => { state.expensesPage--; loadExpenses().catch(error => alert(error.message, true)); }); $('expenses-next').addEventListener('click', () => { state.expensesPage++; loadExpenses().catch(error => alert(error.message, true)); });
  $('stylists-refresh').addEventListener('click', () => loadStylists().catch(error => alert(error.message, true))); $('stylist-search').addEventListener('input', () => { state.stylistsPage = 1; loadStylists().catch(error => alert(error.message, true)); });
  $('stylists-prev').addEventListener('click', () => { state.stylistsPage--; loadStylists().catch(error => alert(error.message, true)); }); $('stylists-next').addEventListener('click', () => { state.stylistsPage++; loadStylists().catch(error => alert(error.message, true)); });
  $('audit-refresh').addEventListener('click', () => loadAudit().catch(error => alert(error.message, true)));
  $('new-expense').addEventListener('click', () => { resetExpenseForm(); $('expense-dialog').showModal(); });
  document.querySelectorAll('[data-close-dialog]').forEach(button => button.addEventListener('click', () => button.closest('dialog').close()));
  $('salon-action').addEventListener('change', () => { $('grant-duration-row').hidden = $('salon-action').value !== 'accorder'; });
  $('salon-action-form').addEventListener('submit', async event => {
    event.preventDefault(); const id = $('action-salon-id').value; const errorBox = $('salon-action-error'); errorBox.hidden = true;
    try {
      await api(`/api/administration/salons/${id}/abonnement/`, 'POST', {action: $('salon-action').value, motif: $('salon-action-reason').value.trim(), mois: Number($('grant-duration').value)});
      $('salon-dialog').close(); alert('Intervention enregistrée dans le journal administrateur.'); await loadDashboard(); if (state.section === 'salons') await loadSalons(); if (state.section === 'audit') await loadAudit();
    } catch (error) { errorBox.textContent = error.message; errorBox.hidden = false; }
  });
  $('expense-form').addEventListener('submit', async event => {
    event.preventDefault(); const id = $('expense-id').value; const errorBox = $('expense-error'); errorBox.hidden = true;
    const body = {date: $('expense-date').value, categorie: $('expense-category').value, libelle: $('expense-label').value.trim(), fournisseur: $('expense-vendor').value.trim(), montant: $('expense-amount').value, devise: $('expense-currency').value, recurrente: $('expense-recurring').checked, note: $('expense-note').value.trim()};
    try {
      await api(id ? `/api/administration/depenses/${id}/` : '/api/administration/depenses/', id ? 'PATCH' : 'POST', body);
      $('expense-dialog').close(); alert(id ? 'Dépense mise à jour.' : 'Dépense enregistrée.'); await loadExpenses(); await loadDashboard();
    } catch (error) { errorBox.textContent = error.message; errorBox.hidden = false; }
  });
  (async () => { try { await loadDashboard(); } catch (error) { alert(error.message, true); } })();
})();
