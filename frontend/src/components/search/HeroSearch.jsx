import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { MagnifyingGlass } from '@phosphor-icons/react';

// Grande barre de recherche de l'accueil : une seule saisie, un seul bouton.
const EXAMPLES = ['ciment CPJ 42.5 en sacs de 50 kg', 'fer à béton HA 12', 'riz parfumé 25 kg', 'groupe électrogène 20 kVA', 'sacs tissés polypropylène', 'tenues de travail haute visibilité'];

export default function HeroSearch() {
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const [ex, setEx] = useState(0);

  useEffect(() => { const t = setInterval(() => setEx((i) => (i + 1) % EXAMPLES.length), 3500); return () => clearInterval(t); }, []);

  const submit = (e) => {
    e.preventDefault();
    const term = q.trim();
    navigate(term ? `/products?search=${encodeURIComponent(term)}` : '/products');
  };

  return (
    <form onSubmit={submit} role="search"
      className="rounded-full p-[2px] bg-gradient-to-r from-[#FF3D00] via-accent to-amber-400 shadow-[0_10px_30px_-12px_rgba(255,106,0,0.45)] focus-within:shadow-[0_14px_40px_-12px_rgba(255,106,0,0.6)] transition-shadow">
      <div className="flex items-center gap-2 rounded-full bg-white pl-5 sm:pl-6 pr-1.5 py-1.5">
        <label htmlFor="hero-search" className="sr-only">Rechercher un produit</label>
        <input id="hero-search" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
          placeholder={`Essayez : ${EXAMPLES[ex]}`}
          className="flex-1 min-w-0 bg-transparent text-base sm:text-lg text-slate-900 placeholder:text-slate-400 focus:outline-none py-2" />
        <button type="submit"
          className="shrink-0 inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-amber-400 via-accent to-[#FF3D00] hover:brightness-105 active:scale-[0.98] text-white font-semibold text-sm sm:text-base px-4 sm:px-7 h-11 sm:h-12 shadow-md shadow-accent/30 transition"
          aria-label="Rechercher">
          <MagnifyingGlass size={20} weight="bold" />
          <span className="hidden sm:inline">Rechercher</span>
        </button>
      </div>
    </form>
  );
}
