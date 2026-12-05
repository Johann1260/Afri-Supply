// PWA : enregistrement du service worker (/sw.js, généré au build).
// Quand une nouvelle version prend la main, on prévient la page (événement « afs:update »)
// sans la recharger de force : l'utilisateur choisit quand mettre à jour.

export function register() {
  if (!('serviceWorker' in navigator) || !import.meta.env.PROD) return;
  window.addEventListener('load', async () => {
    try {
      // ancien service worker d'une version précédente du site : on le retire
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.filter((r) => !r.active?.scriptURL.endsWith('/sw.js')).map((r) => r.unregister()));

      const hadController = !!navigator.serviceWorker.controller;
      const reg = await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' });
      navigator.serviceWorker.addEventListener('controllerchange', () => {
        if (hadController) window.dispatchEvent(new Event('afs:update'));
      });
      const check = () => reg.update().catch(() => {});
      setInterval(check, 30 * 60 * 1000);
      document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') check(); });
    } catch (e) {
      console.warn('[PWA] service worker non enregistré', e);
    }
  });
}

export function unregister() {
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.getRegistrations().then((regs) => regs.forEach((r) => r.unregister())).catch(() => {});
  }
}
