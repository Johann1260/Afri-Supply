import { lazy } from "react";

// Après un déploiement, un onglet ouvert avant garde l'ancienne liste des fichiers de pages :
// le fichier demandé n'existe plus. On recharge alors la page une fois pour récupérer la nouvelle version.
const KEY = "afs_chunk_reload_at";

export function reloadForNewVersion() {
  const last = Number(sessionStorage.getItem(KEY) || 0);
  if (Date.now() - last < 15000) return false; // déjà rechargé il y a peu : ne pas boucler
  sessionStorage.setItem(KEY, String(Date.now()));
  window.location.reload();
  return true;
}

export function lazyRetry(factory) {
  return lazy(() =>
    factory().catch((err) => {
      if (reloadForNewVersion()) return new Promise(() => {}); // la page se recharge
      throw err;
    })
  );
}
