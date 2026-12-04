// Retour à la dernière page visitée après connexion (logigramme C3.4).
import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';

const KEY = 'afri_return_to';
const SKIP = /^\/(login|register|forgot-password|reset-password|verify|verify-phone|onboarding)/;

/** Placé dans le routeur : retient la dernière page « utile » (hors pages d'authentification). */
export const RouteMemory = () => {
  const { pathname, search } = useLocation();
  useEffect(() => {
    if (!SKIP.test(pathname)) { try { sessionStorage.setItem(KEY, pathname + search); } catch { /* navigation privée */ } }
  }, [pathname, search]);
  return null;
};

/** Page où renvoyer l'utilisateur une fois connecté ; l'accueil n'est pas une destination utile. */
export const takeReturnTo = (fallback = '/dashboard') => {
  try {
    const p = sessionStorage.getItem(KEY); sessionStorage.removeItem(KEY);
    return p && p !== '/' && p.startsWith('/') ? p : fallback;
  } catch { return fallback; }
};
