// Nouvelle tentative automatique pour les lectures publiques.
// Au premier appel après une pause, le serveur se réveille et peut répondre en retard ou en erreur :
// on réessaie quelques fois avec un délai croissant au lieu de laisser une section vide.
const retryable = (err) => {
  const s = err?.response?.status;
  if (!s) return true;                       // réseau coupé, délai dépassé, serveur injoignable
  return s >= 500 || s === 408 || s === 429; // erreurs serveur et surcharge ; pas les 4xx « normales »
};

export async function withRetry(fn, { tries = 4, base = 800 } = {}) {
  let last;
  for (let i = 0; i < tries; i += 1) {
    try { return await fn(); } catch (err) {
      last = err;
      if (!retryable(err) || i === tries - 1) break;
      await new Promise((r) => setTimeout(r, base * 2 ** i)); // 0,8 s, 1,6 s, 3,2 s
    }
  }
  throw last;
}

export default withRetry;
