'use strict';
window.ownerBrowserErrors = []; window.ownerRequests = []; window.confirm = () => true;
window.addEventListener('load', async () => {
  const el = id => document.getElementById(id), results = [];
  const assert = (condition, name) => { if (!condition) throw new Error(name); results.push(name); };
  let failure = null;
  try {
    assert(el('client-active-name').textContent === 'Amina' && el('client-person-count').textContent === '2 personnes', 'Persons restored only for this salon and tab');
    if (CLIENT_MODE === 'restored') {
      assert(el('client-cart-total').textContent === '22 $' && el('client-cart-list').children.length === 2, 'Family draft and display currency restored after reload');
      document.querySelector('.client-person-remove').click();
      assert(el('client-person-count').textContent === '1 personne' && el('client-cart-total').textContent === '6 $', 'Removing relative removes their own selections');
      const saved = JSON.parse(sessionStorage.getItem('salonpro-client:demo'));
      assert(saved.people.length === 1 && saved.people[0].services.join() === '1', 'Updated selection persisted in session storage');
    } else {
      assert(!el('client-order-form') && !el('client-person-add-form'), 'Closed salon keeps catalogue visible and has no order submission form');
      assert(document.querySelector('[data-order-add="1"]').disabled && el('client-cart-dock').hidden, 'Closed salon clears old selection and disables ordering');
      assert(el('client-catalogue').textContent.includes('15') && el('client-catalogue').textContent.includes('FC') && !el('client-catalogue').textContent.includes('Infinity'), 'Missing rate retains original prices without fabricated conversions');
      el('client-search').value = 'coupe'; el('client-search').dispatchEvent(new Event('input'));
      assert(el('client-catalogue').children.length === 1, 'Browsing and search work even when reception is off');
    }
  } catch (error) { failure = error.message; }
  const output = document.createElement('pre'); output.id = 'owner-check-result'; output.textContent = JSON.stringify({status: failure ? 'failed' : 'passed', results, failure}); document.body.append(output);
});
