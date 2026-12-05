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
      className="rounded-2xl p-[2px] bg-gradient-to-r from-[#FF3D00] via-accent to-amber-400 shadow-[0_10px_30px_-12px_rgba(255,106,0,0.45)] focus-within:shadow-[0_14px_40px_-12px_rgba(255,106,0,0.6)] transition-shadow">
      <div className="rounded-[14px] bg-white px-4 sm:px-5 pt-3 pb-3 flex flex-col gap-2">
        <label htmlFor="hero-search" className="sr-only">Rechercher un produit</label>
        <input id="hero-search" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
          placeholder={`Essayez : ${example}`}
          className="w-full bg-transparent text-base sm:text-lg text-slate-900 placeholder:text-slate-400 focus:outline-none py-1.5" />
        <div className="flex justify-end">
          <button type="submit"
            className="shrink-0 inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-amber-400 via-accent to-[#FF3D00] hover:brightness-105 active:scale-[0.98] text-white font-semibold text-sm sm:text-base px-5 sm:px-7 h-10 sm:h-11 shadow-md shadow-accent/30 transition"
            aria-label="Rechercher">
            <MagnifyingGlass size={20} weight="bold" />
            <span>Rechercher</span>
          </button>
        </div>
      </div>
    </form>
  );
}
