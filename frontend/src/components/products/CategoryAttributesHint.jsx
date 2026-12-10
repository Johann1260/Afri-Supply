import React, { useEffect, useState } from 'react';
import { extrasAPI } from '../../lib/api';
import { useTr } from '../../lib/tr';

/** F2.2 : attributs attendus pour la famille choisie (définis par l'équipe). Un clic ajoute
 * les attributs manquants à la fiche technique, à compléter par le fournisseur. */
const CategoryAttributesHint = ({ categoryId, specifications, onApply }) => {
  const tr = useTr();
  const [attrs, setAttrs] = useState([]);
  useEffect(() => {
    if (!categoryId) { setAttrs([]); return; }
    extrasAPI.categoryAttributes(categoryId).then((r) => setAttrs(r.data?.attributes || [])).catch(() => setAttrs([]));
  }, [categoryId]);
  let current = {};
  try { current = typeof specifications === 'string' ? JSON.parse(specifications || '{}') : (specifications || {}); } catch { current = {}; }
  const missing = attrs.filter((a) => !(a in current));
  if (!attrs.length) return null;
  return (
    <div className="text-xs bg-slate-50 border border-slate-200 rounded-md px-3 py-2 mb-2 flex flex-wrap items-center gap-2" data-testid="category-attributes">
      <span className="text-slate-600">{tr('Attributs attendus pour cette famille :', 'Attributes expected for this family:')}</span>
      {attrs.map((a) => (
        <span key={a} className={`px-2 py-0.5 rounded-full ${a in current ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'}`}>{a}</span>
      ))}
      {missing.length > 0 && (
        <button type="button" className="ml-auto underline text-primary"
                onClick={() => onApply(JSON.stringify({ ...current, ...Object.fromEntries(missing.map((a) => [a, ''])) }))}>
          Ajouter les {missing.length} manquants
        </button>
      )}
    </div>
  );
};

export default CategoryAttributesHint;
