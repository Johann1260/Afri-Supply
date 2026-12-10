import React, { useEffect, useState } from "react";
import { toast } from "sonner";
import { useTr } from '../../lib/tr';

// Bandeau hors ligne, annonce d'une nouvelle version et proposition d'installer l'application.
const INSTALL_KEY = "afs_install_dismissed_at";

export default function PwaStatus() {
  const tr = useTr();
  const [online, setOnline] = useState(typeof navigator === "undefined" ? true : navigator.onLine);
  const [installEvt, setInstallEvt] = useState(null);

  useEffect(() => {
    const on = () => { setOnline(true); toast.success(tr('Connexion rétablie', 'Back online')); };
    const off = () => setOnline(false);
    const upd = () => toast(tr('Nouvelle version d’AfriSupply disponible', 'A new version of AfriSupply is available'), {
      duration: Infinity,
      action: { label: tr('Mettre à jour', 'Update'), onClick: () => window.location.reload() },
    });
    const beforeInstall = (e) => {
      e.preventDefault();
      const last = Number(localStorage.getItem(INSTALL_KEY) || 0);
      if (Date.now() - last > 14 * 24 * 3600 * 1000) setInstallEvt(e);
    };
    const installed = () => setInstallEvt(null);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    window.addEventListener("afs:update", upd);
    window.addEventListener("beforeinstallprompt", beforeInstall);
    window.addEventListener("appinstalled", installed);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
      window.removeEventListener("afs:update", upd);
      window.removeEventListener("beforeinstallprompt", beforeInstall);
      window.removeEventListener("appinstalled", installed);
    };
  }, []);

  const install = async () => {
    const e = installEvt;
    setInstallEvt(null);
    if (!e) return;
    e.prompt();
    const choice = await e.userChoice.catch(() => null);
    if (choice?.outcome !== "accepted") localStorage.setItem(INSTALL_KEY, String(Date.now()));
  };
  const later = () => { localStorage.setItem(INSTALL_KEY, String(Date.now())); setInstallEvt(null); };

  return (
    <>
      {!online && (
        <div role="status" className="fixed top-0 inset-x-0 z-[100] bg-slate-900 text-white text-xs sm:text-sm text-center py-2 px-4">
          Vous êtes hors ligne. Les pages déjà consultées restent disponibles ; le reste se chargera au retour du réseau.
        </div>
      )}
      {installEvt && online && (
        <div className="fixed bottom-4 left-4 right-4 sm:left-auto sm:right-4 sm:w-96 z-[90] bg-white border border-slate-200 rounded-xl shadow-lg p-4 flex items-start gap-3">
          <img src="/icons/icon-192.png" alt="" className="w-11 h-11 rounded-lg shrink-0" />
          <div className="flex-1 min-w-0">
            <p className="font-semibold text-sm text-slate-900">{tr('Installer AfriSupply', 'Install AfriSupply')}</p>
            <p className="text-xs text-slate-500 mt-0.5">{tr('Accès direct depuis votre écran d’accueil, plus rapide, même avec un réseau faible.', 'Open it straight from your home screen, faster, even on a weak network.')}</p>
            <div className="flex gap-2 mt-3">
              <button type="button" onClick={install} className="px-3 py-1.5 bg-accent hover:bg-accent-hover text-white rounded-md text-xs font-semibold">{tr('Installer', 'Install')}</button>
              <button type="button" onClick={later} className="px-3 py-1.5 text-slate-600 hover:bg-slate-100 rounded-md text-xs font-semibold">{tr('Plus tard', 'Later')}</button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
