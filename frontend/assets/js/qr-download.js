'use strict';
(() => {
  document.querySelectorAll('[data-qr-size]').forEach(select => {
    const link = document.getElementById(select.getAttribute('aria-controls'));
    function updateDownload() {
      const size = select.value;
      link.href = `/api/salons/configuration/qr/?telechargement=pdf&taille=${encodeURIComponent(size)}`;
      link.download = `affiche-salon-${size}.pdf`;
      link.textContent = `T\u00e9l\u00e9charger le PDF ${size}`;
    }
    select.addEventListener('change', updateDownload);
    updateDownload();
  });
})();
