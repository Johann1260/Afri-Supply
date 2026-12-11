import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { MagnifyingGlass, FileText, SealCheck } from '@phosphor-icons/react';
import { statsAPI } from '../../lib/api';
import { useTr } from '../../lib/tr';
import { startRfqDraft } from '../../lib/rfqDraft';
import { searchExamples, useRotatingExample } from '../search/examples';
import { useLocale } from '../../context/LocaleContext';

/* Bandeau d'accueil : fond bleu nuit en dégradé, deux halos lumineux (orange et bleu ciel) et une
   trame de points qui s'efface, panneaux en verre dépoli. Titre, carte de recherche à deux onglets
   (trouver un produit / demander des devis), demandes fréquentes, photo de chantier.
   Les chiffres viennent de /stats/public (jamais inventés). */

// Trame de points très légère, estompée vers les bords
const DOTS = { backgroundImage: 'radial-gradient(rgba(255,255,255,0.09) 1px, transparent 1px)', backgroundSize: '22px 22px',
  maskImage: 'radial-gradient(ellipse 70% 60% at 50% 40%, #000 30%, transparent 100%)',
  WebkitMaskImage: 'radial-gradient(ellipse 70% 60% at 50% 40%, #000 30%, transparent 100%)' };

// Nom court pour une puce : avant le premier tiret ou la première virgule, au plus 3 mots
// Avant le premier tiret ou la première virgule, sans chiffre de tête (« 20 kVA », « 50 L »), au plus 3 mots
const short = (name = '') => name.split(/\s[—–-]\s|,|\(/)[0].trim()
  .replace(/^(\d[\d.,"]*\s*(kVA|kW|W|L|kg|m|mm|t)?\s+)+/i, '').split(/\s+/).slice(0, 3).join(' ');

export default function HomeHero({ popular = [] }) {
  const tr = useTr();
  const { locale } = useLocale();
  const navigate = useNavigate();
  const [tab, setTab] = useState('find');
  const [q, setQ] = useState('');
  const [stats, setStats] = useState(null);
  const example = useRotatingExample(!!q);
  useEffect(() => { statsAPI.getPublic().then((r) => setStats(r.data)).catch(() => {}); }, []);

  const chips = [...new Set(popular.map((p) => short(locale === 'en' && p.name_en ? p.name_en : p.name)).filter(Boolean))].slice(0, 4);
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
    <section className="relative isolate text-white overflow-hidden bg-[linear-gradient(135deg,#022a45_0%,#034168_55%,#0a5687_100%)]">
      <div className="absolute inset-0 -z-10 pointer-events-none" aria-hidden="true">
        <div className="absolute -top-32 right-[-8rem] w-[34rem] h-[34rem] rounded-full bg-accent/25 blur-[120px]" />
        <div className="absolute -bottom-40 -left-24 w-[30rem] h-[30rem] rounded-full bg-sky-400/20 blur-[110px]" />
        <div className="absolute inset-0" style={DOTS} />
        <div className="absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-white/25 to-transparent" />
      </div>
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
          <form onSubmit={submit} role="search" className="mt-5 sm:mt-7 max-w-2xl rounded-2xl p-2 sm:p-2.5 bg-white/10 backdrop-blur-xl border border-white/20 shadow-[0_24px_60px_-24px_rgba(0,0,0,0.6)]">
            <div className="flex gap-1 p-1" role="tablist">
              {tabs.map(([id, Icon, label]) => (
                <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
                  className={`flex-1 sm:flex-none inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-2 sm:px-4 h-9 text-xs sm:text-sm font-semibold transition-colors ${
                    tab === id ? 'bg-white text-primary shadow-sm' : 'text-white/80 hover:bg-white/10'}`}>
                  <Icon size={16} weight="bold" className="hidden sm:block" />{label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2 mt-1.5 pl-3 pr-1 py-1 rounded-xl bg-white border border-white focus-within:border-accent focus-within:ring-4 focus-within:ring-accent/25">
              <label htmlFor="hero-search" className="sr-only">{tabs.find(([id]) => id === tab)[2]}</label>
              <input id="hero-search" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
                placeholder={tab === 'find' ? tr(`Ex. : ${example}`, `e.g. ${example}`) : tr('Ex. : charpente métallique 12 t, Douala', 'e.g. steel frame 12 t, Douala')}
                className="flex-1 min-w-0 h-11 bg-transparent text-slate-900 text-sm sm:text-base placeholder:text-slate-400 focus:outline-none" />
              <button type="submit" aria-label={tab === 'find' ? tr('Rechercher', 'Search') : tr('Lancer ma demande', 'Start my request')}
                className="shrink-0 inline-flex items-center gap-2 rounded-lg bg-accent hover:bg-accent-hover active:scale-[0.98] text-white font-semibold text-sm px-4 sm:px-6 h-11 transition">
                {tab === 'find' ? <MagnifyingGlass size={18} weight="bold" /> : <FileText size={18} weight="bold" />}
                <span className="hidden sm:inline">{tab === 'find' ? tr('Rechercher', 'Search') : tr('Lancer ma demande', 'Start my request')}</span>
              </button>
            </div>
          </form>

          {/* Souvent demandé */}
          {/* Hauteur fixe : les puces changent quand les produits populaires arrivent, la page ne doit pas bouger. */}
          <div className="mt-4 flex flex-wrap content-start items-center gap-2 max-w-2xl h-[4.5rem] overflow-hidden">
            <span className="text-xs sm:text-sm text-white/60 mr-1">{tr('Souvent demandé :', 'Often requested:')}</span>
            {chipList.map((c) => (
              <Link key={c} to={`/products?search=${encodeURIComponent(c)}`}
                className="inline-flex items-center rounded-full bg-white/[0.07] backdrop-blur border border-white/15 hover:bg-white/15 hover:border-white/30 px-3 h-8 text-xs sm:text-sm text-white/90 transition-colors">
                {c}
              </Link>
            ))}
          </div>

          {/* Place réservée avant l'arrivée des chiffres : sans elle, tout le bandeau descendait (décalage de mise en page). */}
          <ul className={`mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm text-white/70 min-h-16 sm:min-h-7 transition-opacity duration-300 ${facts.length ? 'opacity-100' : 'opacity-0'}`}
            aria-hidden={facts.length ? undefined : true}>
            {facts.map(([n, label]) => (
              <li key={label} className="flex items-baseline gap-1.5"><strong className="font-heading text-lg text-white">{n.toLocaleString(locale === 'en' ? 'en-US' : 'fr-FR')}</strong>{label}</li>
            ))}
          </ul>
        </div>

        {/* Photo de chantier et exemple de demande */}
        <div className="relative hidden lg:block">
          <div className="rounded-[1.75rem] p-2 bg-white/10 backdrop-blur-xl border border-white/20 shadow-2xl">
          <div className="rounded-[1.35rem] overflow-hidden aspect-[4/5]">
            <picture>
            <source media="(min-width: 1024px)" srcSet="/cons-bg.webp" />
            <img src="data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==" width={1504} height={999} alt={tr('Soudeur sur un chantier de construction métallique', 'Welder on a steel construction site')}
              className="w-full h-full object-cover object-[60%_center]" fetchpriority="high" decoding="async" />
            </picture>
          </div>
          </div>
          <div className="absolute -left-10 bottom-8 w-64 bg-white/85 backdrop-blur-xl border border-white/60 text-slate-900 rounded-2xl shadow-2xl p-4">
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
    </section>
  );
}
