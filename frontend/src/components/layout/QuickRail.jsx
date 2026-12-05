import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ChatText, FileText, ArrowUp } from '@phosphor-icons/react';

// Barre d'accès rapide, collée au bord droit (grand écran) : messagerie, demande de devis, haut de page.
// Sur mobile, la demande de devis passe par un bouton flottant en bas de l'écran.
export const QuickRail = ({ mobileRfq = false }) => {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 600);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Au repos : une colonne d'icônes discrète. Au survol : le panneau s'élargit et affiche les libellés.
  const item = 'flex items-center gap-3 rounded-lg px-2.5 py-2.5 text-sm text-slate-700 hover:bg-slate-100 transition-colors whitespace-nowrap';
  const label = 'max-w-0 opacity-0 overflow-hidden group-hover/rail:max-w-[120px] group-hover/rail:opacity-100 transition-all duration-200';
  return (
    <>
      <nav aria-label="Accès rapide"
        className="group/rail hidden lg:flex fixed right-3 top-1/2 -translate-y-1/2 z-40 flex-col p-1.5 bg-white rounded-xl border border-slate-200 shadow-[0_8px_30px_-10px_rgba(3,65,104,0.3)] divide-y divide-slate-100">
        <Link to="/messages" className={item} aria-label="Messagerie">
          <ChatText size={22} className="shrink-0 text-slate-800" />
          <span className={label}>Messagerie</span>
        </Link>
        <Link to="/rfq" className={item} aria-label="Demander un devis">
          <span className="shrink-0 inline-flex items-center justify-center w-[22px] h-[16px] rounded-[4px] bg-accent text-white text-[8px] font-extrabold tracking-tight">RFQ</span>
          <span className={label}>Demander un devis</span>
        </Link>
        {scrolled && (
          <button type="button" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} className={item} aria-label="Haut de page">
            <ArrowUp size={22} className="shrink-0 text-slate-800" />
            <span className={label}>Haut de page</span>
          </button>
        )}
      </nav>

      {mobileRfq && <Link to="/rfq"
        className="lg:hidden fixed bottom-6 left-4 z-40 inline-flex items-center gap-2 bg-accent text-white font-semibold text-sm px-4 py-3 rounded-full shadow-lg shadow-accent/30">
        <FileText size={18} weight="bold" /> Demander un devis
      </Link>}
    </>
  );
};

export default QuickRail;
