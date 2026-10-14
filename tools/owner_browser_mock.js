'use strict';
window.ownerBrowserErrors = [];
window.addEventListener('error', event => ownerBrowserErrors.push(event.message));
window.addEventListener('unhandledrejection', event => ownerBrowserErrors.push(String(event.reason)));
window.ownerRequests = [];
window.open = () => null;
window.confirm = () => true;
const fixture = window.OWNER_FIXTURE;
fixture.ordersActive = false;
fixture.orders = [{id: '11111111-1111-4111-8111-111111111111', client_nom: 'Client test', client_telephone: '+243812345678',
  note: 'Demain matin', lignes: [{prestation: 1, quantite: 1, nom: 'Tresses collées', prix: '15000', devise: 'CDF', beneficiaires: ['Amina']}],
  total_cdf: '15000', total_usd: '6', statut: 'EN_ATTENTE', revision: 1, date_creation: new Date().toISOString()}];
fixture.subscription = {statut: 'ESSAI', actif: true, jours_restants: 7, prix_mensuel_cdf: 10000,
  expire_le: new Date(Date.now() + 7 * 86400000).toISOString(), instructions_paiement: '', paiements: [], beneficiaire: 'MAPENDO FRANCIS',
  offres: [{code: 'MENSUEL', montant_cdf: 10000, mois: 1}, {code: 'ANNUEL', montant_cdf: 100000, mois: 12}],
  operateurs: [{code: 'AIRTEL', numero: '0980519886'}, {code: 'ORANGE', numero: '0893569641'}, {code: 'MPESA', numero: '0819863993'}]};
const clone = value => JSON.parse(JSON.stringify(value));
function reportFixture() {
  const active = fixture.rows.filter(row => !row.annule);
  const revenues = active.filter(row => row.type === 'RECETTE');
  const expenses = active.filter(row => row.type === 'DEPENSE');
  const sum = rows => ({CDF: String(rows.reduce((total, row) => total + Number(row.montant_cdf), 0)), USD: String(rows.reduce((total, row) => total + Number(row.montant_usd), 0))});
  const rec = sum(revenues); const dep = sum(expenses);
  return {debut: fixture.today.slice(0, 8) + '01', fin: fixture.today, recettes: rec, depenses: dep,
    solde: {CDF: String(Number(rec.CDF) - Number(dep.CDF)), USD: String(Number(rec.USD) - Number(dep.USD))},
    nombre_ventes: revenues.reduce((total, row) => total + row.quantite, 0), nombre_depenses: expenses.length,
    nombre_coiffures: fixture.catalogue.length, tarifs_manquants: fixture.catalogue.filter(row => row.prix === null).length, membres: 1,
    aujourdhui: {recettes: rec, depenses: dep}, categories: expenses.map(row => ({nom: row.categorie_nom, nombre: 1, montants: {CDF: row.montant_cdf, USD: row.montant_usd}})),
    equipe: revenues.length ? [{nom: 'Amina Test', nombre: 1, montants: rec}] : [], recents: active,
    jours: active.length ? [{date: fixture.today, recettes: rec, depenses: dep}] : []};
}
window.fetch = async (raw, options = {}) => {
  const url = new URL(raw, 'https://demo.example');
  const method = options.method || 'GET';
  const body = typeof options.body === 'string' ? JSON.parse(options.body) : options.body instanceof FormData ? Object.fromEntries(options.body) : null;
  ownerRequests.push({path: url.pathname, method, body});
  let data;
  if (url.pathname === '/api/auth/configuration/') data = {csrf_token: 'fixture-csrf'};
  else if (url.pathname === '/api/abonnements/') {
    if (body) fixture.subscription.paiements.push({id: 'payment-test', reference: 'TX20261005', statut: 'EN_ATTENTE', montant_cdf: body.offre === 'ANNUEL' ? 100000 : 10000,
      offre: body.offre, operateur: body.operateur, analyse_statut: 'CONFORME', analyse: {reference: 'TX20261005', beneficiaire: 'MAPENDO FRANCIS', montant_cdf: '100000', mois_detectes: 12, date_transfert: '2026-10-05', heure_transfert: '14:32:09'}});
    data = fixture.subscription;
  } else if (url.pathname === '/api/commandes/proprietaire/') {
    if (body) { fixture.ordersActive = body.active; data = {commandes_activees: body.active}; }
    else { const rows = fixture.orders.filter(row => !url.searchParams.get('statut') || row.statut === url.searchParams.get('statut'));
      data = {commandes_activees: fixture.ordersActive, reception_disponible: fixture.subscription.actif,
        equipe: fixture.salon.equipe, commandes: rows, en_attente: fixture.orders.filter(row => row.statut === 'EN_ATTENTE').length, total: rows.length, page: 1, pages: 1}; }
  } else if (url.pathname.startsWith('/api/commandes/proprietaire/')) {
    const row = fixture.orders.find(row => row.id === url.pathname.split('/')[4]);
    if (url.pathname.endsWith('/affectation/')) { row.coiffeur = body.coiffeur; row.coiffeur_nom = fixture.salon.equipe.find(member => member.id === body.coiffeur)?.nom || ''; }
    else row.statut = body.statut;
    row.revision++; data = row;
  }
  else if (url.pathname === '/api/salons/proprietaire/') { if (body) Object.assign(fixture.salon, body); data = fixture.salon; }
  else if (url.pathname === '/api/salons/configuration/') data = {salon: {...fixture.salon, code_coiffeurs: 'SP-ABCD-EF12-3456'}};
  else if (url.pathname === '/api/salons/equipe/') data = {equipe: [{id: 1, nom: 'Amina Test', email: 'amina@example.fr', whatsapp: '+243812345678'}], demandes: []};
  else if (url.pathname === '/api/salons/proprietaire/catalogue/') {
    if (body) body.prestations.forEach(value => Object.assign(fixture.catalogue.find(item => item.id === value.id), value));
    data = {prestations: fixture.catalogue};
  } else if (url.pathname === '/api/finances/categories/') {
    if (body) fixture.categories.push({id: 100, ...body, actif: true, personnalisee: true}); data = fixture.categories;
  } else if (url.pathname.startsWith('/api/finances/categories/')) {
    const category = fixture.categories.find(row => String(row.id) === url.pathname.split('/')[4]); Object.assign(category, body); data = category;
  } else if (url.pathname === '/api/finances/rapport/') data = reportFixture();
  else if (url.pathname === '/api/finances/mouvements/') {
    if (method === 'POST') {
      const rate = Number(fixture.salon.taux_usd_cdf);
      const row = {...body, id: '33333333-3333-4333-8333-' + String(fixture.rows.length).padStart(12, '0'), taux_change: String(rate),
        montant_cdf: String(body.devise === 'USD' ? Number(body.montant) * rate : body.montant),
        montant_usd: String(body.devise === 'CDF' ? Number(body.montant) / rate : body.montant),
        categorie_nom: fixture.categories.find(category => category.id === body.categorie)?.nom || '', coiffeur_nom: '', annule: false, revision: 1};
      fixture.rows.push(row); data = row;
    } else {
      const rows = fixture.rows.filter(row => url.searchParams.get('annules') === 'true' || !row.annule);
      data = {resultats: rows, total: rows.length, page: 1, pages: 1};
    }
  } else if (url.pathname.startsWith('/api/finances/mouvements/')) {
    const row = fixture.rows.find(item => item.id === url.pathname.split('/')[4]);
    if (method === 'DELETE') { row.annule = true; row.motif_annulation = body.motif; } else Object.assign(row, body);
    row.revision++; data = row;
  } else throw new Error('Mock endpoint missing: ' + url.pathname);
  return {ok: true, status: 200, json: async () => ({succes: true, donnees: clone(data)})};
};
