'use strict';
(() => {
  const views = [...document.querySelectorAll('.view')];
  const navigation = [...document.querySelectorAll('[data-view]')];
  function openView(name, focus = false) {
    const target = document.getElementById(`view-${name}`);
    if (!target) return false;
    views.forEach(view => { view.hidden = view !== target; });
    navigation.forEach(button => {
      const active = button.dataset.view === name;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    });
    if (focus) {
      const heading = target.querySelector('h1');
      if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); }
      window.scrollTo({top: 0, behavior: 'instant'});
    }
    return true;
  }
  document.querySelectorAll('[data-view], [data-open]').forEach(button => {
    button.addEventListener('click', () => {
      const name = button.dataset.view || button.dataset.open;
      if (openView(name, true)) history.pushState(null, '', `#${name}`);
    });
  });
  function sync() {
    if (!openView(location.hash.slice(1) || 'accueil')) openView('accueil');
  }
  window.addEventListener('popstate', sync);
  window.addEventListener('hashchange', sync);
  sync();
})();
