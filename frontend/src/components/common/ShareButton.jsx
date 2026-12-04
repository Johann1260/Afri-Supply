import React from 'react';
import { ShareNetwork } from '@phosphor-icons/react';
import { toast } from 'sonner';
import { useTr } from '../../lib/tr';

/** Partage le lien de la page : feuille de partage du téléphone si disponible, sinon copie (U.18). */
export default function ShareButton({ title, className = '' }) {
  const tr = useTr();
  const share = async () => {
    const url = window.location.href;
    try {
      if (navigator.share) { await navigator.share({ title: title || document.title, url }); return; }
      await navigator.clipboard.writeText(url);
      toast.success(tr('Lien copié', 'Link copied'));
    } catch (e) {
      if (e?.name !== 'AbortError') toast.error(tr('Copie impossible', 'Could not copy'));
    }
  };
  return (
    <button type="button" onClick={share}
            className={`inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-primary ${className}`}>
      <ShareNetwork size={16} /> {tr('Partager', 'Share')}
    </button>
  );
}
