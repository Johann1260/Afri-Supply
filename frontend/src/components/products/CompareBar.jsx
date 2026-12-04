import React from 'react';
import { Link } from 'react-router-dom';
import { Scales, X } from '@phosphor-icons/react';
import { useCompare, clearCompare, COMPARE_MAX } from '../../lib/compare';
import { useTr } from '../../lib/tr';

/** Barre flottante du comparateur (B1.7). */
const CompareBar = () => {
  const ids = useCompare();
  const tr = useTr();
  if (!ids.length) return null;
  return (
    <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-40 bg-slate-900 text-white rounded-full shadow-2xl pl-5 pr-2 py-2 flex items-center gap-3 text-sm">
      <Scales className="w-5 h-5" />
      <span>{ids.length}/{COMPARE_MAX} {tr('à comparer', 'to compare')}</span>
      <Link to="/compare" className={`px-4 py-1.5 rounded-full font-medium ${ids.length >= 2 ? 'bg-accent hover:bg-accent-hover' : 'bg-white/20 pointer-events-none'}`}>
        {tr('Comparer', 'Compare')}</Link>
      <button type="button" aria-label={tr('Vider', 'Clear')} onClick={clearCompare} className="p-1.5 hover:bg-white/10 rounded-full"><X className="w-4 h-4" /></button>
    </div>
  );
};

export default CompareBar;
