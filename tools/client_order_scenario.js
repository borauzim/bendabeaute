'use strict';
window.ownerBrowserErrors = []; window.ownerRequests = []; window.confirm = () => true;
window.addEventListener('error', event => ownerBrowserErrors.push(event.message));
window.addEventListener('unhandledrejection', event => ownerBrowserErrors.push(String(event.reason)));
let failNext = true, clientReceipt = null;
window.fetch = async (url, options = {}) => {
  const body = options.body ? JSON.parse(options.body) : null; ownerRequests.push({url, body, headers: options.headers});
  if (!body) return {ok: true, status: 200, json: async () => ({succes: true, donnees: clientReceipt})};
  if (failNext) { failNext = false; throw new Error('Connexion interrompue'); }
  clientReceipt = {id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa', slug: 'demo', statut: 'EN_ATTENTE', date_creation: new Date().toISOString(), total_cdf: '55000', total_usd: '22', lignes: body.lignes.map(line => ({...line, nom: line.prestation === 1 ? 'Tresses <test>' : 'Coupe homme', montant_cdf: line.prestation === 1 ? '30000' : '25000', montant_usd: line.prestation === 1 ? '12' : '10'}))};
  return {ok: true, status: 201, json: async () => ({succes: true, donnees: {id: clientReceipt.id, statut: 'EN_ATTENTE'}})};
};
window.addEventListener('load', async () => {
  const results = [], el = id => document.getElementById(id), wait = () => new Promise(resolve => setTimeout(resolve, 65));
  const assert = (condition, name) => { if (!condition) throw new Error(name); results.push(name); };
  const click = selector => document.querySelector(selector).click();
  const submit = id => el(id).dispatchEvent(new Event('submit', {cancelable: true}));
  try {
    await wait();
    assert(!el('view-services').hidden && el('client-catalogue').children.length === 3, 'QR landing directly shows salon hairstyle catalogue');
    assert(document.querySelector('[data-order-add="3"]').disabled, 'Unpriced hairstyles cannot be ordered');
    click('.client-service-media'); assert(el('client-detail').open && el('client-detail-title').textContent === 'Tresses <test>', 'Client can inspect hairstyle in detail');
    el('client-detail-choose').click(); assert(!el('client-detail').open && !el('client-cart-dock').hidden, 'Detail selection adds hairstyle for self');
    assert(el('client-cart-list').textContent.includes('Tresses <test>') && !el('client-cart-list').querySelector('test'), 'Names safely rendered as text');
    click('[data-order-add="2"]');
    assert(el('client-cart-total').textContent.replace(/\s/g, '').includes('40000'), 'Mixed currency basket converted to FC');
    el('client-person-name').value = 'Amina'; submit('client-person-add-form');
    assert(el('client-active-name').textContent === 'Amina', 'Add close relative and select their own hairstyles');
    click('[data-order-add="1"]');
    assert(el('client-cart-list').children.length === 2 && el('client-cart-total').textContent.replace(/\s/g, '').includes('55000'), 'Basket groups self and relatives with shared hairstyle');
    click('[data-client-currency="USD"]');
    assert(el('client-cart-total').textContent === '22 $' && el('client-catalogue').textContent.includes('6 $'), 'FC USD toggle updates catalogue and family basket');
    el('client-person-name').value = 'Amina'; submit('client-person-add-form');
    assert(el('client-person-count').textContent === '2 personnes' && el('client-people-feedback').textContent.includes('distinguer'), 'Duplicate relative names require a distinguishing label');
    el('client-search').value = 'coupe'; el('client-search').dispatchEvent(new Event('input'));
    assert(el('client-catalogue').children.length === 1, 'Automatic hairstyle search');
    el('client-clear-filters').click(); click('[data-client-audience="FILLE"]');
    assert(el('client-catalogue').children.length === 1 && el('client-catalogue').textContent.includes('Locks'), 'Age audience filters');
    el('client-clear-filters').click(); click('[data-view="panier"]');
    el('client-order-name').value = 'Client test'; el('client-order-phone').value = '+243812345678';
    submit('client-order-form'); submit('client-order-form'); await wait();
    const attempts = () => ownerRequests.filter(row => row.body);
    assert(attempts().length === 1 && !el('client-order-submit').disabled, 'Double click guarded; interrupted network allows retry');
    submit('client-order-form'); await wait(); await wait();
    assert(attempts().length === 2 && attempts()[0].body.cle_operation === attempts()[1].body.cle_operation, 'Network retry retains same idempotency key');
    assert(attempts()[1].headers['X-CSRFToken'] === 'fixture-csrf', 'Anonymous guest order includes CSRF protection');
    assert(attempts()[1].body.lignes[0].quantite === 2 && attempts()[1].body.lignes[0].beneficiaires.join(',') === 'Moi,Amina' && !('total_cdf' in attempts()[1].body), 'Payload supplies persons and quantities; server computes prices');
    assert(el('client-order-form').hidden && !el('client-cart-empty').hidden && !el('view-suivi').hidden, 'Successful family order clears selection and opens tracking');
    assert(el('client-receipt-reference').textContent.includes('AAAAAAAA') && el('client-receipt-lines').textContent.includes('Moi, Amina'), 'Receipt includes reference and each recipient');
    clientReceipt.statut = 'EN_COURS'; el('client-refresh-tracking').click(); await wait();
    assert(el('client-receipt-status').textContent === 'En cours', 'Guest follows salon command status');
    clientReceipt.statut = 'REFUSEE'; el('client-refresh-tracking').click(); await wait();
    assert(el('client-timeline').hidden && el('client-receipt-message').textContent.includes('pas accepté'), 'Refused command has clear status and salon contact guidance');
    assert(ownerBrowserErrors.length === 0, 'No client JavaScript errors'); document.body.dataset.browserCheck = 'passed';
  } catch (error) { results.push('FAIL: ' + error.message); document.body.dataset.browserCheck = 'failed'; }
  const output = document.createElement('pre'); output.id = 'owner-check-result'; output.textContent = JSON.stringify({status: document.body.dataset.browserCheck, results, errors: ownerBrowserErrors}); document.body.append(output);
});
