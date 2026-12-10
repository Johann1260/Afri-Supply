import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { MagnifyingGlass, FileText, SealCheck } from '@phosphor-icons/react';
import { statsAPI } from '../../lib/api';
import { useTr } from '../../lib/tr';
import { startRfqDraft } from '../../lib/rfqDraft';
import { searchExamples, useRotatingExample } from '../search/examples';
import { useLocale } from '../../context/LocaleContext';

/* Bandeau d'accueil : fond bleu nuit à motif géométrique discret, titre, carte de recherche à deux
   onglets (trouver un produit / demander des devis), demandes fréquentes, photo de chantier et
   bordure en zigzag façon pagne. Les chiffres viennent de /stats/public (jamais inventés). */

const PATTERN = "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='48' height='48' viewBox='0 0 48 48'%3E%3Cpath d='M24 4 44 24 24 44 4 24Z' fill='none' stroke='%23ffffff' stroke-opacity='.06' stroke-width='1.5'/%3E%3Cpath d='M24 16 32 24 24 32 16 24Z' fill='%23ffffff' fill-opacity='.035'/%3E%3C/svg%3E\")";

// Bordure en triangles alternés orange / ocre, motif répété sur toute la largeur
export function ZigzagBorder({ className = '' }) {
  return (
    <svg className={`block w-full h-3 ${className}`} aria-hidden="true" preserveAspectRatio="none">
      <defs>
        <pattern id="afs-zigzag" width="24" height="12" patternUnits="userSpaceOnUse">
          <rect width="24" height="12" fill="#034168" />
          <path d="M0 12 L6 2 L12 12 Z" fill="#FF6A00" />
          <path d="M12 12 L18 2 L24 12 Z" fill="#F5A623" />
        </pattern>
      </defs>
      <rect width="100%" height="12" fill="url(#afs-zigzag)" />
    </svg>
  );
}

// Nom court pour une puce : avant le premier tiret ou la première virgule, au plus 3 mots
const short = (name = '') => name.split(/\s[—–-]\s|,|\(/)[0].trim().split(/\s+/).slice(0, 3).join(' ');

export default function HomeHero({ popular = [] }) {
  const tr = useTr();
  const { locale } = useLocale();
  const navigate = useNavigate();
  const [tab, setTab] = useState('find');
  const [q, setQ] = useState('');
  const [stats, setStats] = useState(null);
  const example = useRotatingExample(!!q);
  useEffect(() => { statsAPI.getPublic().then((r) => setStats(r.data)).catch(() => {}); }, []);

  const chips = [...new Set(popular.map((p) => short(p.name)).filter(Boolean))].slice(0, 4);
  const chipList = chips.length >= 3 ? chips : searchExamples(locale).slice(0, 4);

  const submit = (e) => {
    e.preventDefault();
    const term = q.trim();
    if (tab === 'quote') { startRfqDraft(term); navigate('/rfq?draft=1'); return; }
    navigate(term ? `/products?search=${encodeURIComponent(term)}` : '/products');
  };

  const tabs = [
    ['find', MagnifyingGlass, tr('Trouver un produit', 'Find a product')],
    ['quote', FileText, tr('Demander des devis', 'Request quotes')],
  ];
  const facts = stats ? [
    [stats.suppliers, tr('fournisseurs vérifiés', 'verified suppliers')],
    [stats.products, tr('produits en ligne', 'products online')],
    [stats.quotes, tr('devis envoyés', 'quotes sent')],
  ].filter(([n]) => n > 0) : [];

  return (
    <section className="relative bg-primary text-white overflow-hidden">
      <div className="absolute inset-0 pointer-events-none" style={{ backgroundImage: PATTERN }} aria-hidden="true" />
      <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-6 pb-8 sm:pt-10 sm:pb-12 lg:py-14 grid lg:grid-cols-[minmax(0,1fr)_25rem] xl:grid-cols-[minmax(0,1fr)_28rem] gap-8 lg:gap-12 items-center">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-accent text-[11px] sm:text-xs font-bold uppercase tracking-[0.14em]">
            <span className="w-6 h-[2px] bg-accent" aria-hidden="true" />
            {tr('Marketplace industrielle B2B · Cameroun', 'B2B industrial marketplace · Cameroon')}
          </p>
          <h1 className="font-heading font-black text-[1.9rem] leading-[1.1] sm:text-5xl lg:text-[3.4rem] mt-3 max-w-2xl">
            {tr('Vos achats industriels,', 'Your industrial purchasing,')}{' '}
            <span className="text-accent">{tr('sourcés ici.', 'sourced here.')}</span>
          </h1>
          <p className="mt-3 sm:mt-4 text-white/75 text-sm sm:text-lg max-w-xl">
            {tr('Décrivez votre besoin une fois. Des fournisseurs camerounais vérifiés vous envoient leurs devis, vous comparez et vous commandez.',
              'Describe your need once. Verified Cameroonian suppliers send you their quotes; you compare and order.')}
          </p>

          {/* Carte de recherche à deux onglets */}
          <form onSubmit={submit} role="search" className="mt-5 sm:mt-7 bg-white rounded-2xl shadow-[0_24px_60px_-24px_rgba(0,0,0,0.55)] p-2 sm:p-2.5 max-w-2xl">
            <div className="flex gap-1 p-1" role="tablist">
              {tabs.map(([id, Icon, label]) => (
                <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
                  className={`flex-1 sm:flex-none inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-2 sm:px-4 h-9 text-xs sm:text-sm font-semibold transition-colors ${
                    tab === id ? 'bg-primary text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                  <Icon size={16} weight="bold" className="hidden sm:block" />{label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2 mt-1 pl-3 pr-1 py-1 rounded-xl border border-slate-200 focus-within:border-accent focus-within:ring-4 focus-within:ring-accent/15">
              <label htmlFor="hero-search" className="sr-only">{tabs.find(([id]) => id === tab)[2]}</label>
              <input id="hero-search" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
                placeholder={tab === 'find' ? tr(`Ex. : ${example}`, `e.g. ${example}`) : tr('Ex. : charpente métallique 12 t, Douala', 'e.g. steel frame 12 t, Douala')}
                className="flex-1 min-w-0 h-11 bg-transparent text-slate-900 text-sm sm:text-base placeholder:text-slate-400 focus:outline-none" />
              <button type="submit"
                className="shrink-0 inline-flex items-center gap-2 rounded-lg bg-accent hover:bg-accent-hover active:scale-[0.98] text-white font-semibold text-sm px-4 sm:px-6 h-11 transition">
                {tab === 'find' ? <MagnifyingGlass size={18} weight="bold" /> : <FileText size={18} weight="bold" />}
                <span className="hidden sm:inline">{tab === 'find' ? tr('Rechercher', 'Search') : tr('Lancer ma demande', 'Start my request')}</span>
              </button>
            </div>
          </form>

          {/* Souvent demandé */}
          <div className="mt-4 flex flex-wrap items-center gap-2 max-w-2xl">
            <span className="text-xs sm:text-sm text-white/60 mr-1">{tr('Souvent demandé :', 'Often requested:')}</span>
            {chipList.map((c) => (
              <Link key={c} to={`/products?search=${encodeURIComponent(c)}`}
                className="inline-flex items-center rounded-full border border-white/20 hover:border-accent hover:text-accent px-3 h-8 text-xs sm:text-sm text-white/90 transition-colors">
                {c}
              </Link>
            ))}
          </div>

          {facts.length > 0 && (
            <ul className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm text-white/70">
              {facts.map(([n, label]) => (
                <li key={label} className="flex items-baseline gap-1.5"><strong className="font-heading text-lg text-white">{n.toLocaleString(locale === 'en' ? 'en-US' : 'fr-FR')}</strong>{label}</li>
              ))}
            </ul>
          )}
        </div>

        {/* Photo de chantier et exemple de demande */}
        <div className="relative hidden lg:block">
          <div className="rounded-2xl border-4 border-accent overflow-hidden aspect-[4/5] shadow-2xl">
            <img src="/cons-bg.webp" alt={tr('Soudeur sur un chantier de construction métallique', 'Welder on a steel construction site')}
              className="w-full h-full object-cover object-[60%_center]" fetchpriority="high" decoding="async" />
          </div>
          <div className="absolute -left-10 bottom-8 w-64 bg-white text-slate-900 rounded-xl shadow-2xl p-4">
            <p className="text-[10px] font-bold uppercase tracking-[0.14em] text-accent">{tr('Exemple de demande', 'Sample request')}</p>
            <p className="font-heading font-bold mt-1">{tr('Charpente métallique 12 t', 'Steel frame, 12 t')}</p>
            <p className="text-xs text-slate-500">{tr('Douala, Bonabéri · 3 lots', 'Douala, Bonabéri · 3 lots')}</p>
            <p className="text-xs text-slate-500 mt-0.5">{tr('Acier · Boulonnerie · EPI', 'Steel · Bolts · PPE')}</p>
            <div className="mt-3 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1 text-slate-600"><SealCheck size={14} weight="fill" className="text-emerald-600" />{tr('Fournisseurs vérifiés', 'Verified suppliers')}</span>
              {stats?.suppliers > 0 && <span className="rounded-full bg-primary text-white font-bold px-2 py-0.5">{stats.suppliers}</span>}
            </div>
          </div>
        </div>
      </div>
      <ZigzagBorder />
    </section>
  );
}
