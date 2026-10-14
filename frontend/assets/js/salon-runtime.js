'use strict';
(() => {
  const el = id => document.getElementById(id);
  const owner = Boolean(el('owner-join-code'));
  const hairdresser = Boolean(el('join-salon-form'));
  if (!owner && !hairdresser) return;
  let csrf = '';
  let busy = false;
  let joinCode = '';
  let salonName = '';
  function updateCodeActions() {
    el('owner-copy-code').disabled = !joinCode;
    el('owner-share-code').disabled = !joinCode;
  }
  function status(message, error = false) {
    const box = el('status'); box.hidden = !message; box.textContent = message; box.classList.toggle('error', error);
    if (message) box.scrollIntoView({block: 'nearest'});
  }
  async function api(path, body) {
    const options = {credentials: 'same-origin', headers: {'Accept': 'application/json'}};
    if (body !== undefined) {
      options.method = 'POST'; options.headers['Content-Type'] = 'application/json'; options.headers['X-CSRFToken'] = csrf; options.body = JSON.stringify(body);
    }
    const response = await fetch(path, options); const result = await response.json();
    if (!response.ok || !result.succes) throw new Error(result.message || 'La demande a échoué.');
    return result.donnees;
  }
  function person(item) {
    const row = document.createElement('div'); row.className = 'team-person';
    const text = document.createElement('div'); const name = document.createElement('p'); name.textContent = item.nom;
    const email = document.createElement('small'); email.textContent = item.email;
    text.append(name, email);
    if (item.whatsapp) {
      const link = document.createElement('a'); link.className = 'team-whatsapp';
      link.href = `https://wa.me/${item.whatsapp.replace(/\D/g, '')}`; link.target = '_blank'; link.rel = 'noopener';
      const icon = document.createElement('img'); icon.src = '/assets/images/whatsapp.svg'; icon.alt = ''; icon.width = 18; icon.height = 18;
      const label = document.createElement('span'); label.textContent = `WhatsApp · ${item.whatsapp}`;
      link.append(icon, label); text.append(link);
    }
    row.append(text); return row;
  }
  async function equipe() {
    const data = await api('/api/salons/equipe/');
    const pending = el('team-requests'); const members = el('team-members'); pending.replaceChildren(); members.replaceChildren();
    data.demandes.forEach(item => {
      const row = person(item); const decisions = document.createElement('div'); decisions.className = 'team-decisions';
      [['accepter', 'Confirmer', 'primary'], ['refuser', 'Refuser', 'secondary']].forEach(([decision, label, style]) => {
        const button = document.createElement('button'); button.type = 'button'; button.className = `button ${style}`; button.textContent = label;
        button.addEventListener('click', async () => {
          if (busy) return; busy = true;
          decisions.querySelectorAll('button').forEach(control => { control.disabled = true; });
          try {
            await api(`/api/salons/equipe/demandes/${item.id}/`, {decision});
            await equipe(); status(decision === 'accepter' ? 'Le coiffeur a rejoint votre salon.' : 'La demande a été refusée.');
          } catch (error) { status(error.message, true); decisions.querySelectorAll('button').forEach(control => { control.disabled = false; }); }
          finally { busy = false; }
        }); decisions.append(button);
      }); row.append(decisions); pending.append(row);
    });
    data.equipe.forEach(item => {
      const row = person(item);
      const details = document.createElement('div'); details.className = 'team-readonly-details'; details.hidden = true;
      details.id = `team-readonly-${item.id}`;
      const inspect = document.createElement('button'); inspect.type = 'button'; inspect.className = 'button secondary compact'; inspect.textContent = 'Voir les données';
      inspect.setAttribute('aria-controls', details.id); inspect.setAttribute('aria-expanded', 'false');
      let detailPage = 1;
      async function loadMemberDetails(page = 1) {
        details.replaceChildren(); details.hidden = false;
        const loading = document.createElement('p'); loading.className = 'section-note'; loading.textContent = 'Chargement des données…'; details.append(loading);
        try {
          const response = await fetch(`/api/salons/proprietaire/equipe/${item.id}/activite/?page=${page}`, {credentials: 'same-origin', headers: {'Accept': 'application/json'}});
          const result = await response.json();
          if (!response.ok || !result.succes) throw new Error(result.message || 'Impossible de charger ces données.');
          const data = result.donnees; detailPage = data.page; details.replaceChildren();
          const title = document.createElement('h3'); title.textContent = 'Données du coiffeur · lecture seule'; details.append(title);
          const contact = document.createElement('p'); contact.className = 'section-note';
          contact.textContent = `${data.coiffeur.email} · ${data.coiffeur.telephones?.join(' / ') || data.coiffeur.telephone || 'Téléphone non renseigné'}`; details.append(contact);
          const stats = document.createElement('p'); stats.className = 'section-note';
          stats.textContent = `Ventes : ${data.encaissements.prestations} prestation(s) · ${Number(data.encaissements.CDF).toLocaleString('fr-FR')} CDF · ${Number(data.encaissements.USD).toFixed(2)} USD. Commandes attribuées : ${data.commandes.en_attente} reçue(s), ${data.commandes.en_cours} en cours, ${data.commandes.terminees} terminée(s).`;
          details.append(stats);
          if (!data.mouvements.length) { const empty = document.createElement('p'); empty.className = 'section-note'; empty.textContent = 'Aucune vente attribuée sur cette période.'; details.append(empty); }
          data.mouvements.forEach(movement => {
            const entry = document.createElement('p'); entry.className = 'section-note';
            entry.textContent = `${movement.date} · ${movement.libelle} · ${movement.quantite} prestation(s) · ${Number(movement.montant_cdf).toLocaleString('fr-FR')} CDF / ${Number(movement.montant_usd).toFixed(2)} USD · ${movement.mode_paiement || 'Paiement non précisé'}`;
            details.append(entry);
          });
          if (data.pages > 1) {
            const pages = document.createElement('div'); pages.className = 'team-decisions';
            const previous = document.createElement('button'); previous.type = 'button'; previous.className = 'button secondary compact'; previous.textContent = 'Précédent'; previous.disabled = data.page <= 1; previous.addEventListener('click', () => loadMemberDetails(data.page - 1));
            const label = document.createElement('span'); label.className = 'section-note'; label.textContent = `Page ${data.page} / ${data.pages}`;
            const next = document.createElement('button'); next.type = 'button'; next.className = 'button secondary compact'; next.textContent = 'Suivante'; next.disabled = data.page >= data.pages; next.addEventListener('click', () => loadMemberDetails(data.page + 1));
            pages.append(previous, label, next); details.append(pages);
          }
        } catch (error) { details.replaceChildren(); const message = document.createElement('p'); message.className = 'section-note'; message.textContent = error.message; details.append(message); }
      }
      inspect.addEventListener('click', () => {
        if (details.hidden) { inspect.textContent = 'Masquer les données'; inspect.setAttribute('aria-expanded', 'true'); loadMemberDetails(detailPage); }
        else { details.hidden = true; inspect.textContent = 'Voir les données'; inspect.setAttribute('aria-expanded', 'false'); }
      });
      row.append(inspect);
      const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'button secondary compact'; remove.textContent = 'Retirer';
      remove.addEventListener('click', async () => {
        if (busy || !window.confirm(`Retirer ${item.nom} de votre équipe ? Les ventes déjà enregistrées seront conservées.`)) return;
        busy = true; remove.disabled = true;
        try {
          const response = await fetch(`/api/salons/proprietaire/equipe/${item.id}/`, {method: 'DELETE', credentials: 'same-origin', headers: {'X-CSRFToken': csrf}});
          if (!response.ok) throw new Error('Le coiffeur ne peut pas être retiré. Actualisez la liste et réessayez.');
          await equipe(); status('Coiffeur retiré du salon.');
        } catch (error) { status(error.message, true); }
        finally { busy = false; remove.disabled = false; }
      });
      row.append(remove); members.append(row, details);
    });
    if (!data.demandes.length) { const note = document.createElement('p'); note.className = 'section-note'; note.textContent = 'Aucune demande en attente. Partagez le code avec vos coiffeurs.'; pending.append(note); }
    if (!data.equipe.length) { const note = document.createElement('p'); note.className = 'section-note'; note.textContent = 'Votre premier coiffeur apparaîtra ici après votre confirmation.'; members.append(note); }
    document.dispatchEvent(new CustomEvent('salonpro:team-updated'));
  }
  async function adhesion() {
    const data = await api('/api/salons/adhesion/');
    const form = el('join-salon-form');
    if (data.salon) {
      el('join-salon-state').textContent = `Vous faites partie de l’équipe de ${data.salon.nom}.`; form.hidden = true;
    } else if (data.demande?.statut === 'EN_ATTENTE') {
      el('join-salon-state').textContent = `Votre demande pour ${data.demande.salon} attend la confirmation du propriétaire.`; form.hidden = true;
    } else {
      form.hidden = false;
      el('join-salon-state').textContent = data.demande?.statut === 'REFUSEE' ? 'Votre demande a été refusée. Contactez le propriétaire ou saisissez un nouveau code.' : 'Saisissez le code communiqué par votre employeur. Il devra confirmer votre inscription.';
    }
  }
  if (owner) {
    document.addEventListener('salonpro:salon-updated', event => { salonName = event.detail.nom; });
    el('owner-share-code').addEventListener('click', () => {
      window.SalonProCodeSharing.whatsapp(joinCode, salonName);
    });
    el('owner-copy-code').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(joinCode); status('Code copié. Transmettez-le uniquement à vos coiffeurs.'); }
      catch { status('Sélectionnez le code pour le copier manuellement.'); }
    });
    el('owner-renew-code').addEventListener('click', async event => {
      if (busy) return; busy = true; event.currentTarget.disabled = true;
      try { joinCode = (await api('/api/salons/configuration/code/renouveler/', {})).code_coiffeurs; el('owner-join-code').textContent = joinCode; updateCodeActions(); status('Nouveau code créé. Le précédent ne permet plus de demander à rejoindre le salon.'); }
      catch (error) { status(error.message, true); }
      finally { busy = false; el('owner-renew-code').disabled = false; }
    });
    el('refresh-team').addEventListener('click', () => equipe().catch(error => status(error.message, true)));
  }
  if (hairdresser) {
    el('join-salon-code').addEventListener('input', event => { event.target.value = event.target.value.toUpperCase(); });
    el('join-salon-form').addEventListener('submit', async event => {
      event.preventDefault(); if (busy) return; busy = true;
      const button = event.currentTarget.querySelector('button'); button.disabled = true;
      try { await api('/api/salons/adhesion/', {code: el('join-salon-code').value.trim().toUpperCase()}); await adhesion(); status('Demande envoyée au propriétaire du salon.'); }
      catch (error) { status(error.message, true); }
      finally { busy = false; button.disabled = false; }
    });
    el('refresh-join').addEventListener('click', () => adhesion().catch(error => status(error.message, true)));
  }
  (async () => {
    try {
      csrf = (await api('/api/auth/configuration/')).csrf_token;
      if (owner) {
        const salon = (await api('/api/salons/configuration/')).salon;
        joinCode = salon.code_coiffeurs;
        salonName = salon.nom;
        updateCodeActions();
        el('owner-join-code').textContent = joinCode || 'Renouvelez le code pour inviter vos coiffeurs.';
        await equipe();
      } else await adhesion();
    } catch (error) { status(error.message || 'Connexion au serveur impossible.', true); }
  })();
})();
