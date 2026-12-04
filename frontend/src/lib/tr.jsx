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
