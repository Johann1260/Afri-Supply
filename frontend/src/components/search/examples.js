import { useEffect, useState } from 'react';
import { useLocale } from '../../context/LocaleContext';

// Exemples qui défilent dans les barres de recherche (accueil et en-tête), en français et en anglais.
const EXAMPLES = [
  ['ciment CPJ 42.5 en sacs de 50 kg', 'CPJ 42.5 cement in 50 kg bags'],
  ['fer à béton HA 12', 'HA 12 rebar'],
  ['riz parfumé 25 kg', 'fragrant rice 25 kg'],
  ['groupe électrogène 20 kVA', '20 kVA generator'],
  ['sacs tissés polypropylène', 'woven polypropylene bags'],
  ['tenues de travail haute visibilité', 'high-visibility workwear'],
];
export const searchExamples = (locale = 'fr') => EXAMPLES.map(([fr, en]) => (locale === 'en' ? en : fr));

// Renvoie l'exemple courant, qui change toutes les 3,5 s (à l'arrêt quand `paused` est vrai).
export function useRotatingExample(paused = false) {
  const { locale } = useLocale();
  const [i, setI] = useState(0);
  useEffect(() => {
    if (paused) return undefined;
    const t = setInterval(() => setI((x) => (x + 1) % EXAMPLES.length), 3500);
    return () => clearInterval(t);
  }, [paused]);
  return searchExamples(locale)[i];
}
