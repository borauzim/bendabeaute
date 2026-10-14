'use strict';
const button = document.getElementById('logout');
button.addEventListener('click', async () => {
  button.disabled = true;
  try {
    const configResponse = await fetch('/api/auth/configuration/', {credentials: 'same-origin'});
    if (!configResponse.ok) throw new Error();
    const config = await configResponse.json();
    const response = await fetch('/api/auth/deconnexion/', {
      method: 'POST', credentials: 'same-origin',
      headers: {'X-CSRFToken': config.donnees.csrf_token, 'Content-Type': 'application/json'},
      body: '{}',
    });
    if (!response.ok) throw new Error();
    window.location.replace('/');
  } catch (error) {
    document.getElementById('status').hidden = false;
    document.getElementById('status').textContent = 'Déconnexion impossible. Veuillez réessayer.';
    button.disabled = false;
  }
});
