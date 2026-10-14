'use strict';
(() => {
  const settings = {
    'profile-photo': {kind: 'profile', noun: 'photo', title: 'Ajoutez votre photo', saved: 'profile-photo-preview'},
    'profile-picture': {kind: 'profile', noun: 'photo', title: 'Votre photo de profil', saved: 'owner-profile-photo'},
    'hair-profile-photo': {kind: 'profile', noun: 'photo', title: 'Votre photo de profil', saved: 'hair-profile-preview'},
    'salon-logo': {kind: 'logo', noun: 'logo', title: 'Ajoutez le logo de votre salon', saved: 'salon-logo-preview'},
    'settings-logo': {kind: 'logo', noun: 'logo', title: 'Le logo de votre salon', saved: 'owner-salon-logo'},
    'subscription-proof': {kind: 'proof', noun: 'capture', title: 'Votre capture de paiement', max: 8}
  };
  const node = (tag, cls, text = '') => { const n = document.createElement(tag); n.className = cls; n.textContent = text; return n; };
  document.querySelectorAll('input[type="file"]').forEach(input => {
    if (input.multiple || input.closest('.image-upload')) return;
    const config = settings[input.id] || {kind: 'logo', noun: 'image', title: 'Ajoutez une image'};
    const max = config.max || 5;
    const box = node('div', `image-upload image-upload-${config.kind}`);
    const media = node('div', 'image-upload-media');
    const icon = node('img', 'image-upload-icon'); icon.src = '/assets/images/upload-image.svg'; icon.alt = ''; icon.setAttribute('aria-hidden', 'true');
    const preview = node('img', 'image-upload-preview'); preview.alt = `Aperçu de votre ${config.noun}`; preview.hidden = true;
    media.append(icon, preview);
    const content = node('div', 'image-upload-content');
    const title = node('strong', 'image-upload-title', config.title);
    const meta = node('p', 'image-upload-meta', `PNG, JPEG ou WebP · ${max} Mo maximum`);
    const actions = node('div', 'image-upload-actions');
    const choose = node('button', 'image-upload-pick', `Choisir ${config.noun === 'logo' ? 'un logo' : config.noun === 'capture' ? 'une capture' : 'une photo'}`); choose.type = 'button';
    const clear = node('button', 'image-upload-clear', 'Annuler le choix'); clear.type = 'button'; clear.hidden = true;
    const status = node('p', 'image-upload-status'); status.id = `${input.id}-upload-status`; status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
    actions.append(choose, clear); content.append(title, meta, actions, status);
    input.parentNode.insertBefore(box, input); box.append(input, media, content);
    input.classList.add('image-upload-native'); input.setAttribute('aria-describedby', `${input.getAttribute('aria-describedby') || ''} ${status.id}`.trim());
    let objectURL = null, savedSource = '';
    const saved = config.saved ? document.getElementById(config.saved) : null;
    const disabled = () => input.disabled || Boolean(input.closest('fieldset')?.disabled);
    function update() {
      if (saved?.src && !saved.src.startsWith('blob:')) savedSource = saved.src;
      if (objectURL) { URL.revokeObjectURL(objectURL); objectURL = null; }
      const file = input.files[0]; const valid = !file || (['image/jpeg', 'image/png', 'image/webp'].includes(file.type) && file.size <= max * 1024 * 1024);
      const error = valid ? '' : `Choisissez une image PNG, JPEG ou WebP de ${max} Mo maximum.`;
      input.setCustomValidity(error); status.textContent = error; box.classList.toggle('has-error', !valid);
      if (file && valid) objectURL = URL.createObjectURL(file);
      const source = objectURL || savedSource;
      preview.hidden = !source; icon.hidden = Boolean(source);
      if (source) preview.src = source; else preview.removeAttribute('src');
      box.classList.toggle('has-image', Boolean(source));
      title.textContent = file ? file.name : config.title;
      meta.textContent = file ? `${new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 1}).format(file.size / 1024 / 1024)} Mo · ${valid ? 'Image sélectionnée' : 'Image non acceptée'}` : `PNG, JPEG ou WebP · ${max} Mo maximum`;
      choose.textContent = file ? `Changer ${config.noun === 'logo' ? 'le logo' : config.noun === 'capture' ? 'la capture' : 'la photo'}` : `Choisir ${config.noun === 'logo' ? 'un logo' : config.noun === 'capture' ? 'une capture' : 'une photo'}`;
      clear.hidden = !file;
    }
    choose.addEventListener('click', () => { if (!disabled()) input.click(); });
    clear.addEventListener('click', () => { if (disabled()) return; input.value = ''; input.dispatchEvent(new Event('change', {bubbles: true})); });
    input.addEventListener('change', update);
    input.addEventListener('invalid', () => { box.classList.add('has-error'); status.textContent = input.validationMessage; });
    preview.addEventListener('error', () => { preview.hidden = true; icon.hidden = false; });
    box.addEventListener('dragover', event => { event.preventDefault(); if (!disabled()) box.classList.add('dragging'); });
    box.addEventListener('dragleave', event => { if (!box.contains(event.relatedTarget)) box.classList.remove('dragging'); });
    box.addEventListener('drop', event => {
      event.preventDefault(); box.classList.remove('dragging'); if (disabled()) return;
      const files = event.dataTransfer?.files;
      if (!files?.length) return;
      if (files.length !== 1) { status.textContent = 'Choisissez une seule image à la fois.'; return; }
      try { const transfer = new DataTransfer(); transfer.items.add(files[0]); input.files = transfer.files; input.dispatchEvent(new Event('change', {bubbles: true})); }
      catch { status.textContent = 'Utilisez le bouton Choisir pour ajouter votre image.'; }
    });
    input.closest('form')?.addEventListener('reset', () => setTimeout(update, 0));
    if (typeof MutationObserver !== 'undefined') {
      if (saved) new MutationObserver(() => { if (!input.files.length) update(); }).observe(saved, {attributes: true, attributeFilter: ['src']});
      new MutationObserver(() => { choose.disabled = disabled(); clear.disabled = disabled(); box.classList.toggle('image-upload-disabled', disabled()); }).observe(input, {attributes: true, attributeFilter: ['disabled']});
    }
    window.addEventListener('pagehide', () => { if (objectURL) URL.revokeObjectURL(objectURL); });
    update();
  });
  document.body.classList.add('uploads-ready');
})();
