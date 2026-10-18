'use strict';
(() => {
  const el = id => document.getElementById(id);
  if (!el('view-commandes')) return;
  let csrf = '', orders = null, subscription = null, loading = false, page = 1, switching = false;
  let selectedOffer = 'MENSUEL', previewURL = null;
  const labels = {EN_ATTENTE: 'Reçue', EN_COURS: 'En cours', TERMINEE: 'Terminée', REFUSEE: 'Refusée', ANNULEE: 'Annulée'};
  const node = (tag, text = '', cls = '') => { const n = document.createElement(tag); n.textContent = text; n.className = cls; return n; };
  function message(text, error = false) { const box = el('orders-feedback'); box.textContent = text; box.hidden = !text; box.classList.toggle('error', error); }
  async function api(url, method = 'GET', data) {
    if (method !== 'GET' && !csrf) csrf = (await api('/api/auth/configuration/')).csrf_token;
    const multipart = data instanceof FormData;
    const response = await fetch(url, {method, credentials: 'same-origin', headers: {
      Accept: 'application/json', ...(method !== 'GET' ? {...(!multipart ? {'Content-Type': 'application/json'} : {}), 'X-CSRFToken': csrf} : {})},
      ...(data ? {body: multipart ? data : JSON.stringify(data)} : {})});
    const result = await response.json();
    if (!response.ok || !result.succes) {
      const details = result.erreur?.details;
      throw new Error(details ? Object.values(details).flat().join(' ') : result.message || 'La demande a échoué.');
    }
    return result.donnees;
  }
  const currency = () => document.querySelector('[data-currency][aria-pressed="true"]')?.dataset.currency || 'CDF';
  const money = row => `${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 2}).format(row[currency() === 'USD' ? 'total_usd' : 'total_cdf'])} ${currency() === 'USD' ? '$' : 'FC'}`;
  function renderOrders() {
    if (!orders) return;
    const active = orders.commandes_activees && orders.reception_disponible;
    document.querySelectorAll('[data-orders-active]').forEach(button => {
      button.setAttribute('aria-pressed', String((button.dataset.ordersActive === 'true') === active));
      button.disabled = switching || !orders.reception_disponible;
    });
    el('dashboard-orders-state').textContent = active ? 'Les commandes de vos clients arrivent automatiquement.' : 'La réception des commandes clients est désactivée.';
    el('orders-reception-state').textContent = active ? 'Vos clients peuvent commander depuis le QR ou le lien du salon. Les nouvelles commandes apparaissent automatiquement ici.' : 'La réception est suspendue. Activez-la pour permettre aux clients de commander.';
    el('orders-pending-count').textContent = String(orders.en_attente);
    el('orders-page').textContent = `Page ${orders.page} / ${orders.pages} · ${orders.total} commande(s)`;
    el('orders-prev').disabled = orders.page <= 1; el('orders-next').disabled = orders.page >= orders.pages;
    const root = el('orders-list'); root.replaceChildren();
    if (!orders.commandes.length) root.append(node('p', 'Aucune commande pour le moment.', 'owner-empty'));
    orders.commandes.forEach(order => {
      const card = node('article', '', 'order-card');
      const heading = node('div', '', 'panel-heading');
      heading.append(node('h3', order.client_nom), node('span', labels[order.statut], `badge order-${order.statut.toLowerCase()}`));
      const telephone = node('a', order.client_telephone); telephone.href = `tel:${order.client_telephone.replace(/[^+0-9]/g, '')}`;
      card.append(heading, node('p', `N° ${order.id.slice(0, 8).toUpperCase()} · ${new Date(order.date_creation).toLocaleString('fr-FR')}`, 'small-note'), telephone);
      const lines = node('ul', '', 'order-lines');
      order.lignes.forEach(line => lines.append(node('li', `${line.quantite} × ${line.nom} · ${line.prix} ${line.devise}${line.beneficiaires?.length ? ' · Pour : ' + line.beneficiaires.join(', ') : ''}`)));
      card.append(lines, node('strong', money(order), 'order-total'));
      if (order.note) card.append(node('p', order.note, 'public-detail'));
      if (order.coiffeur_nom) card.append(node('p', `Coiffeur : ${order.coiffeur_nom}`, 'small-note'));
      if (['EN_ATTENTE', 'EN_COURS'].includes(order.statut)) {
        const assignment = node('div', '', 'order-assignment');
        const label = node('label', 'Attribuer à un coiffeur');
        const select = node('select'); select.id = `order-assignment-${order.id}`; label.htmlFor = select.id;
        const unassigned = node('option', 'Sans coiffeur'); unassigned.value = ''; select.append(unassigned);
        (orders.equipe || []).forEach(member => { const option = node('option', member.nom); option.value = member.id; select.append(option); });
        if (order.coiffeur && !(orders.equipe || []).some(member => member.id === order.coiffeur)) {
          const former = node('option', `${order.coiffeur_nom || 'Coiffeur'} (ancien membre)`); former.value = order.coiffeur; former.disabled = true; select.append(former);
        }
        select.value = order.coiffeur || ''; select.disabled = !orders.reception_disponible;
        const assign = node('button', 'Attribuer', 'button secondary compact'); assign.type = 'button'; assign.disabled = !orders.reception_disponible;
        assign.addEventListener('click', async () => {
          if (assign.disabled) return;
          assign.disabled = true; select.disabled = true;
          try { await api(`/api/commandes/proprietaire/${order.id}/affectation/`, 'PATCH', {coiffeur: select.value || null, revision: order.revision}); message('Coiffeur attribué à la commande.'); }
          catch (error) { message(error.message, true); }
          finally { await loadOrders(); }
        });
        assignment.append(label, select, assign); card.append(assignment);
      }
      const actions = node('div', '', 'order-actions');
      const options = order.statut === 'EN_ATTENTE' ? [['EN_COURS', 'Prendre en charge'], ['REFUSEE', 'Refuser']] : order.statut === 'EN_COURS' ? [['TERMINEE', 'Terminer'], ['ANNULEE', 'Annuler']] : [];
      options.forEach(([status, label]) => {
        const button = node('button', label, `button ${status === 'EN_COURS' || status === 'TERMINEE' ? 'primary' : 'secondary'} compact`); button.type = 'button'; button.disabled = !orders.reception_disponible;
        button.addEventListener('click', async () => {
          if (button.disabled) return;
          if (['REFUSEE', 'ANNULEE'].includes(status) && !window.confirm(`${label} cette commande ?`)) return;
          actions.querySelectorAll('button').forEach(b => { b.disabled = true; });
          try { await api(`/api/commandes/proprietaire/${order.id}/`, 'PATCH', {statut: status, revision: order.revision}); message('Commande mise à jour.'); }
          catch (error) { message(error.message, true); }
          finally { await loadOrders(); }
        });
        actions.append(button);
      });
      card.append(actions); root.append(card);
    });
  }
  async function loadOrders() {
    if (loading) return;
    loading = true;
    try {
      const params = new URLSearchParams({page, statut: el('orders-filter').value});
      orders = await api(`/api/commandes/proprietaire/?${params}`); page = orders.page; renderOrders();
      el('orders-sync-state').textContent = `Actualisé à ${new Date().toLocaleTimeString('fr-FR')} · actualisation automatique toutes les 30 secondes.`;
    } catch (error) { message(error.message, true); el('orders-sync-state').textContent = 'Actualisation indisponible. Utilisez Actualiser pour réessayer.'; }
    finally { loading = false; }
  }
  function renderSubscription() {
    if (!subscription) return;
    const suspended = Boolean(subscription.suspendu_admin), active = Boolean(subscription.actif), expired = subscription.statut === 'EXPIRE';
    el('subscription-banner').classList.toggle('expired', expired || suspended);
    el('subscription-banner-title').textContent = suspended ? 'Abonnement suspendu' : active && subscription.statut === 'ACTIF' ? 'Abonnement actif' : expired ? 'Votre essai ou abonnement est termine' : 'Votre semaine d?essai gratuit est en cours';
    const date = new Date(subscription.expire_le).toLocaleString('fr-FR');
    el('subscription-banner-text').textContent = suspended ? `Votre acces est suspendu par l?administration.${subscription.motif_suspension_admin ? ` Motif : ${subscription.motif_suspension_admin}` : ''} Votre espace est en lecture seule. Contactez Benda Beaute pour en savoir plus.` : active && subscription.statut === 'ACTIF' ? `Valable jusqu?au ${date}. Renouvellement : 10 000 FC par mois (5 $) ou 100 000 FC par an (50 $).` : expired ? 'Votre espace est en lecture seule : vos donnees restent consultables, mais les ventes, depenses, commandes et modifications sont suspendues. Renouvelez a 10 000 FC par mois (5 $) ou 100 000 FC par an (50 $) pour reprendre.' : `${subscription.jours_restants} jour(s) restant(s), jusqu?au ${date}. Ensuite, votre espace passera en lecture seule. Abonnement : 10 000 FC par mois (5 $) ou 100 000 FC par an (50 $).`;
    el('subscription-status').textContent = suspended ? 'Suspendu' : active && subscription.statut === 'ACTIF' ? 'Actif' : expired ? 'A renouveler' : 'Essai gratuit';
    el('subscription-end').textContent = date;
    el('subscription-payment-instructions').textContent = subscription.instructions_paiement || 'Effectuez le transfert avec l’opérateur choisi, puis ajoutez une capture lisible du reçu de paiement.';
    const creditSummary = el('subscription-credit-summary');
    const balances = ['CDF', 'USD'].filter(code => Number(subscription[`credit_${code.toLowerCase()}`] || 0) > 0);
    creditSummary.hidden = balances.length === 0;
    creditSummary.textContent = balances.map(code => {
      const credit = subscription[`credit_${code.toLowerCase()}`], remaining = subscription[`reste_mensuel_${code.toLowerCase()}`];
      const unit = code === 'USD' ? '$' : 'FC', format = value => new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(value);
      return `Vous avez déjà envoyé ${format(credit)} ${unit}. Complétez ${format(remaining)} ${unit} pour activer un mois, puis envoyez la capture du nouveau transfert.`;
    }).join(' ') + ' Les cumuls USD et FC sont séparés. Chaque reçu compte une seule fois.';
    const pending = subscription.paiements.some(row => row.statut === 'EN_ATTENTE');
    el('subscription-payment-form').hidden = pending;
    el('subscription-payment-pending').hidden = !pending;
    const history = el('subscription-payment-history'); history.replaceChildren();
    subscription.paiements.forEach(row => {
      const card = node('article', '', 'payment-history-card');
      const analysis = row.analyse || {};
      const unit = (row.devise || analysis.devise) === 'USD' ? '$' : 'FC';
      const partial = row.statut === 'A_COMPLETER', contribution = analysis.activation === 'CONTRIBUTION';
      const status = partial ? 'Versement validé · À compléter' : contribution ? 'Versement utilisé pour votre abonnement' : row.statut === 'EN_ATTENTE' ? 'Transfert à vérifier' : row.statut === 'CONFIRME' ? 'Abonnement activé' : 'Paiement refusé';
      card.append(node('strong', partial || contribution ? `${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(row.montant_recu ?? row.montant_recu_cdf)} ${unit} · ${status}` : `${row.offre === 'ANNUEL' ? 'Un an' : 'Un mois'} · ${new Intl.NumberFormat('fr-FR').format(row.montant_tarif ?? row.montant_cdf)} ${unit} · ${status}`));
      const reference = row.statut === 'CONFIRME' ? row.reference : analysis.reference || row.reference;
      if (reference) card.append(node('p', `ID du transfert ${row.statut === 'CONFIRME' ? 'confirmé' : 'détecté'} : ${reference}`, 'small-note'));
      if (analysis.beneficiaire) card.append(node('p', `Bénéficiaire détecté : ${analysis.beneficiaire}`, 'small-note'));
      if (analysis.date_transfert) { const parts = analysis.date_transfert.split('-'); card.append(node('p', `Date du transfert détectée : ${parts[2]}/${parts[1]}/${parts[0]}`, 'small-note')); }
      if (analysis.heure_transfert) card.append(node('p', `Heure du transfert détectée : ${analysis.heure_transfert} (heure du reçu)`, 'small-note'));
      const detectedAmount = analysis.montant ?? analysis.montant_usd ?? analysis.montant_cdf;
      if (detectedAmount) card.append(node('p', `Montant envoyé détecté : ${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(detectedAmount)} ${unit}${analysis.mois_detectes ? ' · ' + analysis.mois_detectes + ' mois' : ''}`, 'small-note'));
      if (row.statut === 'REFUSE') {
        const reasons = analysis.raisons_refus?.length ? analysis.raisons_refus : [analysis.annulation || 'Le dépôt a été refusé ou annulé. Envoyez une capture conforme et lisible du transfert.'];
        const list = node('ul', '', 'small-note'); reasons.forEach(reason => list.append(node('li', reason)));
        card.append(node('strong', 'Cause du refus :'), list);
      }
      if (analysis.activation === 'AUTOMATIQUE_OCR') card.append(node('p', 'Activation automatique après contrôle de votre reçu.', 'small-note'));
      if (partial) card.append(node('p', 'Ce versement est conservé pour compléter votre abonnement. Ajoutez la capture du prochain transfert.', 'small-note'));
      if (analysis.activation === 'AUTOMATIQUE_OCR' && (analysis.cumul ?? analysis.cumul_cdf)) card.append(node('p', `Total des transferts utilisés : ${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(analysis.cumul ?? analysis.cumul_cdf)} ${unit}.`, 'small-note'));
      const explanation = {CONFORME: 'Les informations lues correspondent à l’offre. Confirmation du transfert en attente.', INCOMPLETE: 'Certaines informations sont illisibles ou manquantes. La capture sera vérifiée par l’administration.', INCOHERENTE: 'La lecture révèle une différence avec l’offre ou l’opérateur choisi. Vérification nécessaire.', INDISPONIBLE: 'Lecture automatique indisponible. La capture reste en attente de vérification.'};
      if (row.statut === 'EN_ATTENTE') card.append(node('p', explanation[row.analyse_statut] || 'Vérification en cours.', 'small-note'));
      if (row.preuve_url) { const link = node('a', 'Voir ma capture'); link.href = row.preuve_url; link.target = '_blank'; link.rel = 'noopener'; card.append(link); }
      history.append(card);
    });
    renderPaymentChoice();
  }
  async function loadSubscription() {
    try { subscription = await api('/api/abonnements/'); renderSubscription(); }
    catch (error) { el('subscription-feedback').textContent = error.message; }
  }
  function renderPaymentChoice() {
    document.querySelectorAll('[data-subscription-offer]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.subscriptionOffer === selectedOffer)));
    const operator = (subscription?.operateurs || []).find(row => row.code === el('subscription-operator').value);
    const offer = (subscription?.offres || []).find(row => row.code === selectedOffer);
    const code = currency(), suffix = code.toLowerCase(), unit = code === 'USD' ? '$' : 'FC';
    document.querySelectorAll('[data-subscription-offer]').forEach(button => {
      const price = button.dataset.subscriptionOffer === 'ANNUEL' ? (code === 'USD' ? 50 : 100000) : (code === 'USD' ? 5 : 10000);
      button.querySelector('span').textContent = `${new Intl.NumberFormat('fr-FR').format(price)} ${unit}`;
      if (button.dataset.subscriptionOffer === 'ANNUEL') button.querySelector('small').textContent = `12 mois · économisez ${code === 'USD' ? '10 $' : '20 000 FC'}`;
    });
    el('subscription-number').value = operator?.numero || '';
    el('subscription-beneficiary').textContent = subscription?.beneficiaire || 'MAPENDO FRANCIS';
    const credited = Number(subscription?.[`credit_${suffix}`] || 0);
    const requested = Math.max(0, Number(offer?.[`montant_${suffix}`] || (selectedOffer === 'ANNUEL' ? (code === 'USD' ? 50 : 100000) : (code === 'USD' ? 5 : 10000))) - credited);
    el('subscription-transfer-amount').textContent = `${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(requested)} ${unit}`;
    el('subscription-transfer-period').textContent = `${credited > 0 ? 'Complément' : 'Paiement'} pour ${selectedOffer === 'ANNUEL' ? '12 mois' : 'un mois'} d’abonnement`;
  }
  document.querySelectorAll('[data-subscription-offer]').forEach(button => button.addEventListener('click', () => { selectedOffer = button.dataset.subscriptionOffer; renderPaymentChoice(); }));
  el('subscription-operator').addEventListener('change', renderPaymentChoice);
  el('subscription-copy-number').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(el('subscription-number').value); el('subscription-feedback').textContent = 'Numéro copié.'; }
    catch { el('subscription-number').select(); el('subscription-feedback').textContent = 'Sélectionnez et copiez le numéro affiché.'; }
  });
  el('subscription-proof').addEventListener('change', () => {
    if (previewURL) { URL.revokeObjectURL(previewURL); previewURL = null; }
    const file = el('subscription-proof').files[0]; const image = el('subscription-proof-preview'); image.hidden = true; image.removeAttribute('src');
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 8 * 1024 * 1024) {
      el('subscription-proof').value = ''; el('subscription-feedback').textContent = 'Choisissez une capture PNG, JPEG ou WebP de 8 Mo maximum.'; return;
    }
    previewURL = URL.createObjectURL(file); image.src = previewURL; image.hidden = false;
    el('subscription-feedback').textContent = '';
  });
  document.querySelectorAll('[data-orders-active]').forEach(button => button.addEventListener('click', async () => {
    if (switching || !orders || button.getAttribute('aria-pressed') === 'true') return;
    switching = true; renderOrders(); el('orders-toggle').setAttribute('aria-busy', 'true');
    try {
      const result = await api('/api/commandes/proprietaire/', 'PATCH', {active: button.dataset.ordersActive === 'true'});
      orders.commandes_activees = result.commandes_activees;
      el('dashboard-orders-feedback').textContent = result.commandes_activees ? 'Réception activée.' : 'Réception désactivée.';
      message('Réglage enregistré.');
    } catch (error) { el('dashboard-orders-feedback').textContent = error.message; message(error.message, true); }
    finally { switching = false; el('orders-toggle').removeAttribute('aria-busy'); renderOrders(); }
  }));
  el('orders-filter').addEventListener('change', () => { page = 1; loadOrders(); });
  el('orders-refresh').addEventListener('click', () => { loadOrders(); loadSubscription(); });
  el('orders-prev').addEventListener('click', () => { page--; loadOrders(); });
  el('orders-next').addEventListener('click', () => { page++; loadOrders(); });
  document.querySelectorAll('[data-currency]').forEach(button => button.addEventListener('click', () => { renderOrders(); renderSubscription(); }));
  el('subscription-payment-form').addEventListener('submit', async event => {
    event.preventDefault(); const form = event.currentTarget, button = el('subscription-proof-submit');
    if (button.disabled || !form.reportValidity()) return;
    const file = el('subscription-proof').files[0]; if (!file) return;
    const payload = new FormData(); payload.append('offre', selectedOffer); payload.append('operateur', el('subscription-operator').value); payload.append('preuve', file);
    const controls = [...form.querySelectorAll('input,select,button')]; controls.forEach(control => { control.disabled = true; });
    el('subscription-feedback').textContent = 'Vérification du format et des informations de votre reçu…';
    el('subscription-feedback').setAttribute('role', 'status');
    el('subscription-feedback').setAttribute('aria-live', 'polite');
    el('subscription-feedback').classList.remove('error');
    button.textContent = 'Envoi et analyse de la capture…';
    try {
      subscription = await api('/api/abonnements/', 'POST', payload); renderSubscription();
      form.reset(); if (previewURL) { URL.revokeObjectURL(previewURL); previewURL = null; } el('subscription-proof-preview').hidden = true;
      const paidCurrency = subscription.paiements[0]?.devise || 'CDF', suffix = paidCurrency.toLowerCase(), unit = paidCurrency === 'USD' ? '$' : 'FC';
      el('subscription-feedback').textContent = subscription.paiements[0]?.statut === 'A_COMPLETER'
        ? `Votre versement est validé. Total reçu : ${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(subscription[`credit_${suffix}`])} ${unit}. Complétez ${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 4}).format(subscription[`reste_mensuel_${suffix}`])} ${unit} et ajoutez la capture du nouveau transfert pour activer un mois.`
        : subscription.paiements[0]?.analyse?.activation === 'AUTOMATIQUE_OCR' && subscription.paiements[0]?.statut === 'CONFIRME'
        ? `Votre reçu est conforme : votre abonnement est activé pour ${subscription.paiements[0].offre === 'ANNUEL' ? '12 mois' : 'un mois'}. Consultez sa date de fin ci-dessus.`
        : 'Votre capture est en attente de vérification, sans activation automatique.';
    }
    catch (error) {
      el('subscription-feedback').setAttribute('role', 'alert');
      el('subscription-feedback').setAttribute('aria-live', 'assertive');
      el('subscription-feedback').classList.add('error');
      el('subscription-feedback').textContent = error.message;
    }
    finally { controls.forEach(control => { control.disabled = false; }); button.textContent = 'Envoyer ma capture de paiement'; renderPaymentChoice(); }
  });
  document.addEventListener('salonpro:team-updated', () => { loadOrders(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { loadOrders(); loadSubscription(); } });
  setInterval(() => { if (!document.hidden) { loadOrders(); loadSubscription(); } }, 30000);
  loadOrders(); loadSubscription();
})();
