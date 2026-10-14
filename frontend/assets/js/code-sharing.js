'use strict';
window.Benda BeautéCodeSharing = {
  whatsapp(code, salonName) {
    if (!code) return;
    const message = `Bonjour ! Rejoins l'\u00e9quipe du salon ${salonName} sur Benda Beauté.\n\nCode du salon : ${code}\n\nConnecte-toi \u00e0 ton espace coiffeur et saisis ce code pour demander \u00e0 rejoindre le salon. Le propri\u00e9taire confirmera ton inscription.`;
    window.open(`https://wa.me/?text=${encodeURIComponent(message)}`, '_blank', 'noopener,noreferrer');
  }
};
