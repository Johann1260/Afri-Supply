import { useMemo } from 'react';
import { useLocale } from '../context/LocaleContext';

/** Texte bilingue en ligne pour les écrans récents : tr('Français', 'English'). */
export const useTr = () => {
  const { locale } = useLocale();
  return (fr, en) => (locale === 'en' && en ? en : fr);
};

export const apiError = (e, fallback) => {
  const d = e?.response?.data?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg;
  return fallback;
};

// ── Données saisies (produits, familles, unités) ─────────────────────────────────────────
// Les fiches portent un champ français (name, description, title…) et souvent son double
// anglais (name_en…). En anglais on affiche le double s'il existe, sinon le français.
export const pick = (obj, field = 'name', locale = 'fr') => {
  if (!obj) return '';
  if (locale === 'en') {
    const en = obj[`${field}_en`];
    if (typeof en === 'string' && en.trim()) return en;
  }
  return obj[field] ?? '';
};

// Unités saisies par les fournisseurs (en français) : [singulier, pluriel] en anglais.
// Pour ajouter une unité : une ligne ici. Une unité inconnue s'affiche telle quelle.
const UNITS_EN = {
  'unité': ['unit', 'units'], 'unités': ['units', 'units'], un: ['unit', 'units'],
  'pièce': ['piece', 'pieces'], 'pièces': ['pieces', 'pieces'], pce: ['piece', 'pieces'],
  sac: ['bag', 'bags'], sacs: ['bags', 'bags'], bloc: ['block', 'blocks'], barre: ['bar', 'bars'],
  bidon: ['can', 'cans'], feuille: ['sheet', 'sheets'], panneau: ['panel', 'panels'], kit: ['kit', 'kits'],
  contrat: ['contract', 'contracts'], lot: ['lot', 'lots'], seau: ['bucket', 'buckets'], tenue: ['outfit', 'outfits'],
  tube: ['tube', 'tubes'], visite: ['visit', 'visits'], carton: ['carton', 'cartons'], palette: ['pallet', 'pallets'],
  rouleau: ['roll', 'rolls'], 'mètre': ['metre', 'metres'], 'mètres': ['metres', 'metres'], litre: ['litre', 'litres'],
  tonne: ['tonne', 'tonnes'], tonnes: ['tonnes', 'tonnes'], paire: ['pair', 'pairs'], boite: ['box', 'boxes'], 'boîte': ['box', 'boxes'],
  caisse: ['crate', 'crates'], bouteille: ['bottle', 'bottles'], jour: ['day', 'days'], heure: ['hour', 'hours'],
  forfait: ['flat fee', 'flat fees'], 'big bag': ['big bag', 'big bags'], camion: ['truck', 'trucks'], voyage: ['trip', 'trips'],
};

/** Unité dans la langue choisie ; n (facultatif) met l'anglais au pluriel au-delà de 1. */
export const unitLabel = (unit, locale = 'fr', n) => {
  if (!unit || locale !== 'en') return unit || '';
  const hit = UNITS_EN[String(unit).trim().toLowerCase()];
  if (!hit) return unit;
  return n != null && Number(n) > 1 ? hit[1] : hit[0];
};

/** Tout-en-un pour les écrans : tr, champ localisé L(obj, 'name') et unité u(unit, n). */
export const useLoc = () => {
  const { locale } = useLocale();
  return useMemo(() => ({
    locale,
    tr: (fr, en) => (locale === 'en' && en ? en : fr),
    L: (obj, field = 'name') => pick(obj, field, locale),
    u: (unit, n) => unitLabel(unit, locale, n),
  }), [locale]);
};
