'use strict';
window.ownerBrowserErrors = [];
window.ownerRequests = [];
window.OWNER_FIXTURE = {catalogue: []};
window.confirm = () => true;
window.location.replace = path => { window.redirectedTo = path; };
window.location.assign = path => { window.redirectedTo = path; };
window.addEventListener('error', event => window.ownerBrowserErrors.push(event.message));
window.addEventListener('unhandledrejection', event => window.ownerBrowserErrors.push(String(event.reason)));
window.HAIR_FIXTURE = {
  etat: 'A_REJOINDRE', demande: null,
  utilisateur: {id: '11111111-1111-4111-8111-111111111111', nom: 'Kasongo', post_nom: 'Mbuyi', prenom: 'Jean',
    email: 'demo@example.fr', date_naissance: '1998-05-12', telephone: '+243812345678', telephones: ['+243812345678'],
    photo_url: '/api/auth/profil/photo/', role: 'COIFFEUR', profil_complet: true},
  salon: {id: 'demo-salon', nom: 'Salon Prestige', adresse: 'Kinshasa', telephone: '+243812345679',
    horaires: {lundi: '08:00 – 18:00'}, url_publique: '/salon/demo', logo_url: null, taux_usd_cdf: '2500', abonnement_actif: true},
  catalogue: [{id: 1, coiffure: {nom: 'Tresses collées', categorie: 'Tresses', symbole: '✂', description: 'Un classique élégant'},
    prix: '15000', devise: 'CDF', prix_convertis: {CDF: '15000', USD: '6'}},
    {id: 2, coiffure: {nom: 'Coupe homme', categorie: 'Coupes', symbole: '✂'}, prix: '10000', devise: 'CDF', prix_convertis: {CDF: '10000', USD: '4'}}],
  orders: [{id: '22222222-2222-4222-8222-222222222222', client_nom: 'Client Test', client_telephone: '+243812345680',
    statut: 'EN_ATTENTE', revision: 1, date_creation: new Date().toISOString(), note: 'Coupe courte',
    lignes: [{quantite: 1, nom: 'Coupe homme', montant_cdf: '10000', montant_usd: '4', beneficiaires: ['Amina']}], total_cdf: '10000', total_usd: '4'}],
  sales: [{id: 'sale', date: new Date().toISOString().slice(0, 10), libelle: 'Coupe homme', quantite: 1,
    montant_cdf: '10000', montant_usd: '4', mode_paiement: 'ESPECES'}]
};
const hairFixture = window.HAIR_FIXTURE;
const hairClone = value => JSON.parse(JSON.stringify(value));
window.fetch = async (raw, options = {}) => {
  const url = new URL(raw, 'https://demo.example'), method = options.method || 'GET';
  const body = typeof options.body === 'string' ? JSON.parse(options.body) : options.body instanceof FormData ? Object.fromEntries(options.body) : null;
  window.ownerRequests.push({path: url.pathname, method, body});
  let data;
  if (url.pathname === '/api/auth/configuration/') data = {csrf_token: 'fixture-csrf'};
  else if (url.pathname === '/api/salons/coiffeur/espace/') data = {etat: hairFixture.etat, demande: hairFixture.demande,
    utilisateur: hairFixture.utilisateur, salon: hairFixture.etat === 'MEMBRE' ? hairFixture.salon : null};
  else if (url.pathname === '/api/salons/adhesion/') {
    hairFixture.etat = method === 'DELETE' ? 'A_REJOINDRE' : 'EN_ATTENTE';
    hairFixture.demande = {id: 'demande-test', salon: 'Salon Prestige', statut: method === 'DELETE' ? 'ANNULEE' : 'EN_ATTENTE'};
    data = {statut: hairFixture.demande.statut};
  } else if (url.pathname === '/api/salons/coiffeur/catalogue/') data = {prestations: hairFixture.catalogue};
  else if (url.pathname === '/api/salons/coiffeur/activite/') {
    const counts = {CDF: '10000', USD: '4', prestations: 1};
    data = {encaissements: counts, aujourdhui: counts, commandes_en_attente: hairFixture.orders.filter(row => row.statut === 'EN_ATTENTE').length,
      commandes_en_cours: hairFixture.orders.filter(row => row.statut === 'EN_COURS').length,
      commandes_terminees: hairFixture.orders.filter(row => row.statut === 'TERMINEE').length,
      mouvements: hairFixture.sales, total: hairFixture.sales.length, page: 1, pages: 1};
  } else if (url.pathname.startsWith('/api/commandes/coiffeur/')) {
    if (method === 'PATCH') {
      const row = hairFixture.orders.find(order => url.pathname.includes(order.id));
      row.statut = body.statut; row.revision++; data = row;
    } else {
      const selected = hairFixture.orders.filter(row => (!url.searchParams.get('statut') || row.statut === url.searchParams.get('statut')) &&
        (url.searchParams.get('actives') !== 'true' || ['EN_ATTENTE', 'EN_COURS'].includes(row.statut)));
      data = {commandes: selected, total: selected.length, page: 1, pages: 1, traitement_disponible: hairFixture.salon.abonnement_actif};
    }
  } else if (url.pathname === '/api/auth/profil/coiffeur/') {
    Object.assign(hairFixture.utilisateur, {nom: body.nom, post_nom: body.post_nom, prenom: body.prenom,
      date_naissance: body.date_naissance, telephone: JSON.parse(body.telephones)[0], telephones: JSON.parse(body.telephones)});
    data = {utilisateur: hairFixture.utilisateur};
  } else throw new Error('Unexpected coiffeur API: ' + method + ' ' + url.pathname);
  return {ok: true, status: 200, json: async () => ({succes: true, donnees: hairClone(data)})};
};
