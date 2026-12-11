import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CaretRight, ShieldCheck, SealCheck, Factory, Lightning, ArrowRight, CircleNotch, Handshake,
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import HomeHero from '../components/home/HomeHero';
import { categoriesAPI, productsAPI } from '../lib/api';
import { categoryIcon } from '../lib/categoryIcons';
import { withRetry } from '../lib/retry';
import { CompactProduct, firstImage } from '../components/design';
import { useLoc } from '../lib/tr';

/* Accueil « mobile first » sur le modèle des grandes places de marché B2B :
   la recherche, trois atouts, une rangée compacte (catégories, recherches fréquentes,
   offre du jour), puis un long fil de produits qui se charge au défilement. */

const PAGE = 24;
const feedGrid = 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-2 sm:gap-3';
const arr = (r) => { const d = r?.data; return Array.isArray(d) ? d : Array.isArray(d?.items) ? d.items : []; };

const perks = (tr) => [
  [SealCheck, tr('Fournisseurs vérifiés', 'Verified suppliers'), tr('Documents d’entreprise contrôlés', 'Company documents checked')],
  [ShieldCheck, tr('Paiement protégé', 'Protected payment'), tr('Le fournisseur est payé après livraison', 'The supplier is paid after delivery')],
  [Factory, tr('Prix directs', 'Direct prices'), tr('Achetez auprès des fournisseurs', 'Buy straight from suppliers')],
];

/* Tuile « recherche fréquente » : un intitulé et trois photos de produits. */
function FrequentTile({ title, to, items, extra }) {
  return (
    <Link to={to} className={`group bg-white rounded-xl border border-slate-200 hover:border-accent/50 hover:shadow-md transition p-3 flex-col gap-2 min-w-0 ${extra ? 'hidden lg:flex' : 'flex'}`}>
      <p className="text-sm font-semibold text-slate-900 truncate group-hover:text-accent">{title}</p>
      <div className="grid grid-cols-3 gap-1.5">
        {items.slice(0, 3).map((p) => (
          <div key={p.id} className="aspect-square rounded-md bg-slate-100 overflow-hidden">
            <img src={firstImage(p, 160)} alt="" width={160} height={160} loading="lazy" decoding="async" className="w-full h-full object-cover" />
          </div>
        ))}
      </div>
    </Link>
  );
}

export default function HomePage() {
  const { tr, L } = useLoc();
  const [cats, setCats] = useState([]);
  const [popular, setPopular] = useState([]);
  const [promos, setPromos] = useState([]);

  // Fil « Pour vous » : catalogue paginé, chargé par blocs au défilement
  const [feed, setFeed] = useState([]);
  const [feedDone, setFeedDone] = useState(false);
  const [feedLoading, setFeedLoading] = useState(false);
  const state = useRef({ loading: false, done: false, skip: 0 });

  const loadMore = useCallback(async () => {
    const s = state.current;
    if (s.loading || s.done) return;
    s.loading = true; setFeedLoading(true);
    try {
      const r = await withRetry(() => productsAPI.getAll({ limit: PAGE, skip: s.skip }));
      const items = arr(r);
      s.skip += items.length;
      setFeed((m) => [...m, ...items.filter((x) => !m.some((y) => y.id === x.id))]);
      if (items.length < PAGE) { s.done = true; setFeedDone(true); }
    } catch { /* le bouton « Voir plus » reste disponible pour réessayer */ } finally {
      s.loading = false; setFeedLoading(false);
    }
  }, []);

  useEffect(() => {
    withRetry(() => categoriesAPI.getAll()).then((r) => setCats(arr(r))).catch(() => {});
    withRetry(() => productsAPI.getPopular(12)).then((r) => setPopular(arr(r))).catch(() => {});
    withRetry(() => productsAPI.getAll({ promo_only: true, limit: 6 })).then((r) => setPromos(arr(r))).catch(() => {});
    loadMore();
  }, [loadMore]);

  // Chargement automatique quand le bas du fil approche
  const sentinel = useRef(null);
  useEffect(() => {
    const el = sentinel.current;
    if (!el || feedDone || typeof IntersectionObserver === 'undefined') return undefined;
    const io = new IntersectionObserver((e) => { if (e[0].isIntersecting) loadMore(); }, { rootMargin: '600px 0px' });
    io.observe(el);
    return () => io.disconnect();
  }, [feedDone, loadMore, feed.length]);

  // Recherches fréquentes : les catégories les plus présentes parmi les produits populaires
  const frequent = useMemo(() => {
    const source = popular.length ? popular : feed;
    const by = {};
    source.forEach((p) => { if (!p.category_id) return; (by[p.category_id] ||= []).push(p); });
    const name = (id) => { const c = cats.find((x) => x.id === id); return c ? L(c) : undefined; };
    const tiles = Object.entries(by).filter(([id]) => name(id)).sort((a, b) => b[1].length - a[1].length)
      .slice(0, 4).map(([id, items]) => ({ title: name(id), to: `/products?category_id=${id}`, items }));
    if (tiles.length < 2 && source.length >= 3) tiles.push({ title: tr('Les plus demandés', 'Most requested'), to: '/products', items: source });
    return tiles.slice(0, 4);
  }, [popular, feed, cats, tr, L]);

  // Le fil commence par les produits populaires, puis le reste du catalogue
  const items = useMemo(() => {
    const seen = new Set();
    return [...popular, ...feed].filter((p) => (seen.has(p.id) ? false : seen.add(p.id)));
  }, [popular, feed]);

  const deal = promos[0];

  return (
    <Layout>
      <div className="bg-slate-100/70 pb-12">
        <HomeHero popular={popular} />

        <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8">
          {/* Trois atouts */}
          <div className="mt-3 grid grid-cols-3 gap-2 sm:gap-3">
            {perks(tr).map(([Icon, t, s]) => (
              <div key={t} className="bg-white rounded-xl border border-slate-200 px-2 py-2.5 sm:p-3 flex flex-col sm:flex-row items-center gap-1.5 sm:gap-3 text-center sm:text-left">
                <span className="w-8 h-8 sm:w-10 sm:h-10 shrink-0 rounded-full bg-accent/10 text-accent flex items-center justify-center"><Icon size={18} weight="duotone" /></span>
                <span className="min-w-0">
                  <span className="block text-[11px] sm:text-sm font-semibold text-slate-900 leading-tight">{t}</span>
                  <span className="hidden sm:block text-xs text-slate-500">{s}</span>
                </span>
              </div>
            ))}
          </div>

          {/* Catégories (mobile) */}
          {cats.length > 0 && (
            <div className="lg:hidden mt-3 -mx-3 px-3 flex gap-2 overflow-x-auto no-scrollbar">
              {cats.map((c) => { const Icon = categoryIcon(c.icon); return (
                <Link key={c.id} to={`/products?category_id=${c.id}`}
                  className="shrink-0 inline-flex items-center gap-1.5 rounded-full bg-white border border-slate-200 px-3 h-9 text-[13px] text-slate-700">
                  <Icon size={16} weight="duotone" className="text-primary" />{L(c)}
                </Link>
              ); })}
            </div>
          )}

          {/* Rangée compacte : catégories / recherches fréquentes / offre du jour */}
          <div className="mt-3 grid gap-3 lg:grid-cols-[15rem_1fr_17rem]">
            <aside className="hidden lg:block bg-white rounded-xl border border-slate-200 py-2">
              <p className="px-4 pt-1 pb-1.5 text-sm font-bold text-slate-900">{tr('Catégories', 'Categories')}</p>
              <ul>
                {cats.slice(0, 8).map((c) => { const Icon = categoryIcon(c.icon); return (
                  <li key={c.id}>
                    <Link to={`/products?category_id=${c.id}`} className="group flex items-center gap-3 px-4 py-1.5 text-sm text-slate-700 hover:bg-accent/5 hover:text-accent">
                      <Icon size={18} weight="duotone" className="text-slate-400 group-hover:text-accent" />
                      <span className="flex-1 truncate">{L(c)}</span>
                      <CaretRight size={12} className="text-slate-300 group-hover:text-accent" />
                    </Link>
                  </li>
                ); })}
              </ul>
              <Link to="/categories" className="block px-4 pt-1.5 text-sm font-medium text-primary hover:text-accent">{tr('Toutes les catégories', 'All categories')}</Link>
            </aside>

            {frequent.length > 0 && (
              <section className="min-w-0">
                <p className="text-sm font-bold text-slate-900 mb-2">{tr('Recherches fréquentes', 'Frequent searches')}</p>
                <div className="grid grid-cols-2 gap-2 sm:gap-3">
                  {frequent.map((f, k) => <FrequentTile key={f.title} {...f} extra={k > 1} />)}
                </div>
              </section>
            )}

            <Link to="/promotions" className="group relative rounded-xl overflow-hidden bg-gradient-to-br from-accent to-[#FF3D00] text-white p-4 flex lg:flex-col gap-3 items-center lg:items-start min-h-[6.5rem]">
              <div className="flex-1 min-w-0">
                <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-white/85"><Lightning size={14} weight="fill" /> {tr('Offres du jour', 'Today’s deals')}</p>
                <p className="mt-1 font-heading font-bold text-lg leading-tight line-clamp-2">{deal ? L(deal) : tr('Prix réduits sur une sélection de produits', 'Reduced prices on selected products')}</p>
                <span className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-white text-accent text-sm font-semibold px-4 h-9 group-hover:bg-orange-50">
                  {tr('Voir les offres', 'See deals')} <ArrowRight size={14} />
                </span>
              </div>
              {deal && (
                <div className="w-24 h-24 lg:w-full lg:h-32 shrink-0 rounded-lg overflow-hidden bg-white/15">
                  <img src={firstImage(deal, 200)} alt="" width={200} height={200} loading="lazy" decoding="async" className="w-full h-full object-cover" />
                </div>
              )}
            </Link>
          </div>

          {/* Fil de produits */}
          <section className="mt-6">
            <h2 className="font-heading font-bold text-lg sm:text-xl text-slate-900 mb-3">{tr('Pour vous', 'For you')}</h2>
            {items.length > 0 ? (
              <div className={feedGrid}>
                {items.map((p) => <CompactProduct key={p.id} p={p} />)}
              </div>
            ) : (
              <div className={feedGrid}>
                {Array.from({ length: 12 }).map((_, k) => <div key={k} className="aspect-[3/4] rounded-lg bg-white border border-slate-200 animate-pulse" />)}
              </div>
            )}
            <div ref={sentinel} className="mt-6 flex justify-center">
              {feedDone ? (
                <Link to="/products" className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white hover:border-accent hover:text-accent px-6 py-2.5 text-sm font-semibold text-slate-700 transition-colors">
                  {tr('Voir tout le catalogue', 'See the whole catalogue')} <ArrowRight size={16} />
                </Link>
              ) : (
                <button type="button" onClick={loadMore} disabled={feedLoading}
                  className="inline-flex items-center gap-2 rounded-full bg-slate-900 hover:bg-primary text-white px-6 py-2.5 text-sm font-semibold transition-colors disabled:opacity-70">
                  {feedLoading && <CircleNotch size={16} className="animate-spin" />}
                  {feedLoading ? tr('Chargement…', 'Loading…') : tr('Voir plus de produits', 'See more products')}
                </button>
              )}
            </div>
          </section>

          {/* Vendre */}
          <Link to="/sell" className="mt-8 rounded-xl bg-white border border-slate-200 hover:border-accent/50 p-4 sm:p-5 flex items-center gap-3">
            <span className="w-10 h-10 shrink-0 rounded-full bg-primary/10 text-primary flex items-center justify-center"><Handshake size={20} weight="duotone" /></span>
            <span className="flex-1 min-w-0">
              <span className="block font-semibold text-slate-900">{tr('Vous êtes fournisseur ?', 'Are you a supplier?')}</span>
              <span className="block text-xs sm:text-sm text-slate-500">{tr('Recevez des commandes d’acheteurs professionnels dans tout le Cameroun.', 'Receive orders from business buyers across Cameroon.')}</span>
            </span>
            <ArrowRight size={18} className="text-slate-400 shrink-0" />
          </Link>
        </div>
      </div>
    </Layout>
  );
}
