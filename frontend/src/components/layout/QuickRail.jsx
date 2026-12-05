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

  const item = 'group flex flex-col items-center gap-1 px-2 py-3 w-[84px] text-center text-[11px] leading-tight font-medium text-slate-600 hover:text-accent transition-colors';
  return (
    <>
      <nav aria-label="Accès rapide"
        className="hidden lg:flex fixed right-0 top-1/2 -translate-y-1/2 z-40 flex-col bg-white rounded-l-xl border border-r-0 border-slate-200 shadow-[0_8px_30px_-10px_rgba(3,65,104,0.25)] divide-y divide-slate-100">
        <Link to="/messages" className={item}>
          <ChatText size={24} className="text-slate-700 group-hover:text-accent" />
          Messagerie
        </Link>
        <Link to="/rfq" className={`${item} text-accent`}>
          <span className="inline-flex items-center justify-center w-8 h-6 rounded-md bg-accent text-white text-[10px] font-extrabold tracking-wide group-hover:brightness-110">RFQ</span>
          Demander un devis
        </Link>
        {scrolled && (
          <button type="button" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })} className={item}>
            <ArrowUp size={22} className="text-slate-700 group-hover:text-accent" />
            Haut de page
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
