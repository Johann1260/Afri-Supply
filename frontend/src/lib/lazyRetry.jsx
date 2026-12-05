import { lazy } from "react";

// Après un déploiement, un onglet ouvert avant garde l'ancienne liste des fichiers de pages :
// le fichier demandé n'existe plus. On réessaie, puis on recharge la page une fois pour récupérer
// la nouvelle version. Hors ligne, on laisse l'écran « Pas de connexion » s'afficher : il se
// recharge tout seul au retour du réseau.
const KEY = "afs_chunk_reload_at";

export function isChunkError(err) {
  const msg = String(err?.message || err || "");
  return /dynamically imported module|Importing a module script failed|Failed to fetch|ChunkLoadError|Loading chunk|error loading dynamically|Unable to preload CSS/i.test(msg)
    || err?.name === "ChunkLoadError";
}

export function reloadForNewVersion() {
  if (typeof navigator !== "undefined" && navigator.onLine === false) return false;
  const last = Number(sessionStorage.getItem(KEY) || 0);
  if (Date.now() - last < 15000) return false; // déjà rechargé il y a peu : ne pas boucler
  sessionStorage.setItem(KEY, String(Date.now()));
  window.location.reload();
  return true;
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

export function lazyRetry(factory) {
  return lazy(async () => {
    try {
      return await factory();
    } catch (err) {
      if (navigator.onLine === false) throw err; // écran hors ligne
      await wait(800);
      try {
        return await factory(); // simple coupure réseau passagère
      } catch (err2) {
        if (reloadForNewVersion()) return new Promise(() => {}); // la page se recharge
        throw err2;
      }
    }
  });
}
