import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { MagnifyingGlass } from '@phosphor-icons/react';
import { useRotatingExample } from './examples';

// Grande barre de recherche de l'accueil : un cadre rectangulaire aux coins arrondis,
// la saisie en haut, le bouton Rechercher en bas à droite.
export default function HeroSearch() {
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const example = useRotatingExample(!!q);

  const submit = (e) => {
    e.preventDefault();
    const term = q.trim();
    navigate(term ? `/products?search=${encodeURIComponent(term)}` : '/products');
  };

  return (
    <form onSubmit={submit} role="search"
      className="rounded-2xl border-2 border-accent bg-white shadow-[0_10px_30px_-16px_rgba(255,106,0,0.5)] focus-within:ring-4 focus-within:ring-accent/15 transition-shadow">
      <div className="rounded-[14px] px-4 sm:px-5 pt-3 pb-3 flex flex-col gap-2">
        <label htmlFor="hero-search" className="sr-only">Rechercher un produit</label>
        <input id="hero-search" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
          placeholder={`Essayez : ${example}`}
          className="w-full bg-transparent text-base sm:text-lg text-slate-900 placeholder:text-slate-400 focus:outline-none py-1.5" />
        <div className="flex justify-end">
          <button type="submit"
            className="shrink-0 inline-flex items-center gap-2 rounded-full bg-accent hover:bg-accent-hover active:scale-[0.98] text-white font-semibold text-sm sm:text-base px-5 sm:px-7 h-10 sm:h-11 transition"
            aria-label="Rechercher">
            <MagnifyingGlass size={20} weight="bold" />
            <span>Rechercher</span>
          </button>
        </div>
      </div>
    </form>
  );
}
