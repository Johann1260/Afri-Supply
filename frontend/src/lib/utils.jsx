import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? (import.meta.env.PROD ? '' : 'http://localhost:8000');

/** Adresse d'image. `width` demande une version réduite quand l'hébergeur le permet (Unsplash) :
 * une vignette de 400 px pèse ~35 Ko au lieu de ~220 Ko (C1.1, chargement en 3G). */
const STD = /(@|%40)1200\.webp$/;   // « @ » parfois écrit « %40 » dans l'adresse   // photo au format standard (backend/services/media_standard.py), vignette « @400.webp » à côté
export const thumb = (url, width) => {
  if (width && width <= 480 && STD.test(url || '')) return url.replace(STD, '$1400.webp');
  if (!width || !/^https:\/\/images\.unsplash\.com\//.test(url)) return url;
  try {
    const u = new URL(url);
    u.searchParams.set('w', String(width)); u.searchParams.set('q', '70');
    u.searchParams.set('auto', 'format'); u.searchParams.set('fit', 'crop');
    return u.toString();
  } catch { return url; }
};

/** Jeu de tailles pour srcset (Unsplash seulement) : le navigateur prend la plus petite qui suffit
 * à l'écran, au lieu d'une image de 400 px pour une vignette de 160. */
export const thumbSet = (url, widths = [200, 300, 400, 600]) => {
  if (STD.test(url || '')) return `${thumb(url, 400)} 400w, ${url} 1200w`;
  return /^https:\/\/images\.unsplash\.com\//.test(url || '') ? widths.map((w) => `${thumb(url, w)} ${w}w`).join(', ') : undefined;
};

export const getImageUrl = (path, width) => {
  if (!path) return '';
  if (path.startsWith('http://') || path.startsWith('https://') || path.startsWith('data:') || path.startsWith('blob:')) return thumb(path, width);
  if (path.startsWith('/uploads/')) return `${BACKEND_URL}${path}`;
  return `${BACKEND_URL}${path.startsWith('/') ? '' : '/'}${path}`;
};

export function cn(...inputs) {
  return twMerge(clsx(inputs));
}

/**
 * Formate un prix en XAF.
 * La devise est toujours XAF indépendamment de la locale UI —
 * les prix sont contractuels et ne se convertissent pas.
 */
export function formatPrice(price, currency = 'XAF') {
  if (price === null || price === undefined || isNaN(price)) return '—';
  return new Intl.NumberFormat('fr-FR', {
    style: 'currency',
    currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(price);
}

/**
 * Formate une date selon la locale UI stockée dans localStorage.
 * Appelé sans argument de locale → utilise 'fr-FR' par défaut,
 * se met à jour automatiquement grâce à localStorage.
 */
export function formatDate(dateString) {
  if (!dateString) return '';
  const uiLocale = localStorage.getItem('afri_locale') || 'fr';
  const bcp47 = uiLocale === 'en' ? 'en-GB' : 'fr-FR';
  try {
    return new Date(dateString).toLocaleDateString(bcp47, {
      year: 'numeric',
      month: 'long',
      day: 'numeric',
    });
  } catch {
    return dateString;
  }
}

export function truncateText(text, maxLength = 100) {
  if (!text || text.length <= maxLength) return text;
  return text.substring(0, maxLength) + '...';
}

export function getStatusColor(status) {
  const colors = {
    pending:       'bg-yellow-100 text-yellow-800 border-yellow-200',
    confirmed:     'bg-blue-100 text-blue-800 border-blue-200',
    processing:    'bg-purple-100 text-purple-800 border-purple-200',
    quality_check: 'bg-cyan-100 text-cyan-800 border-cyan-200',
    shipped:       'bg-indigo-100 text-indigo-800 border-indigo-200',
    in_transit:    'bg-amber-100 text-amber-800 border-amber-200',
    delivered:     'bg-green-100 text-green-800 border-green-200',
    completed:     'bg-emerald-100 text-emerald-800 border-emerald-200',
    cancelled:     'bg-red-100 text-red-800 border-red-200',
    disputed:      'bg-orange-100 text-orange-800 border-orange-200',
    refunded:      'bg-pink-100 text-pink-800 border-pink-200',
    paid:          'bg-green-100 text-green-800 border-green-200',
    initiated:     'bg-slate-100 text-slate-800 border-slate-200',
    held:          'bg-blue-100 text-blue-800 border-blue-200',
    released:      'bg-green-100 text-green-800 border-green-200',
  };
  return colors[status] || 'bg-slate-100 text-slate-800 border-slate-200';
}

/**
 * Retourne le label traduit d'un statut de commande.
 * Lit la locale depuis localStorage pour être synchrone
 * (utilisé hors de React dans des contextes non-hook).
 */
export function getStatusLabel(status) {
  const uiLocale = localStorage.getItem('afri_locale') || 'fr';

  const labels = {
    fr: {
      pending:       'En attente',
      confirmed:     'Confirmée',
      processing:    'En traitement',
      quality_check: 'Contrôle qualité',
      shipped:       'Expédiée',
      in_transit:    'En transit',
      delivered:     'Livrée',
      completed:     'Terminée',
      cancelled:     'Annulée',
      disputed:      'Litige ouvert',
      refunded:      'Remboursée',
      paid:          'Payé',
      initiated:     'Initié',
      quoted:        'Devis reçu',
      accepted:      'Accepté',
      rejected:      'Refusé',
      held:          'Fonds bloqués',
      released:      'Fonds libérés',
    },
    en: {
      pending:       'Pending',
      confirmed:     'Confirmed',
      processing:    'Processing',
      quality_check: 'Quality Check',
      shipped:       'Shipped',
      in_transit:    'In Transit',
      delivered:     'Delivered',
      completed:     'Completed',
      cancelled:     'Cancelled',
      disputed:      'Disputed',
      refunded:      'Refunded',
      paid:          'Paid',
      initiated:     'Initiated',
      quoted:        'Quote received',
      accepted:      'Accepted',
      rejected:      'Rejected',
      held:          'Funds Held',
      released:      'Funds Released',
    },
  };

  return (labels[uiLocale] || labels.fr)[status] || status;
}

/**
 * Localise the anonymous ID prefix for display.
 * The canonical form stored in DB is always "Partenaire-XXXXXX".
 * In English UI, the prefix becomes "Partner-".
 *
 * @param {string} anonId  - e.g. "Partenaire-C198DD"
 * @param {Function} t     - translation function from useLocale()
 * @returns {string}       - e.g. "Partner-C198DD" (EN) or "Partenaire-C198DD" (FR)
 */
export function localizeAnonId(anonId, t) {
  if (!anonId || typeof anonId !== 'string') return anonId;
  const suffix = anonId.replace(/^Partenaire-/i, '');
  return `${t('supplier.anon_prefix')}-${suffix}`;
}