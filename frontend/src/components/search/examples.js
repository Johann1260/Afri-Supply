import { useEffect, useState } from 'react';

// Exemples qui défilent dans les barres de recherche (accueil et en-tête).
export const SEARCH_EXAMPLES = [
  'ciment CPJ 42.5 en sacs de 50 kg',
  'fer à béton HA 12',
  'riz parfumé 25 kg',
  'groupe électrogène 20 kVA',
  'sacs tissés polypropylène',
  'tenues de travail haute visibilité',
];

// Renvoie l'exemple courant, qui change toutes les 3,5 s (à l'arrêt quand `paused` est vrai).
export function useRotatingExample(paused = false) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (paused) return undefined;
    const t = setInterval(() => setI((x) => (x + 1) % SEARCH_EXAMPLES.length), 3500);
    return () => clearInterval(t);
  }, [paused]);
  return SEARCH_EXAMPLES[i];
}
