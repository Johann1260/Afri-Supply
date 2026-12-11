import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Tag, Clock, ArrowRight, Lightning, ShieldCheck } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { ProductGrid } from '../components/products';
import { productsAPI } from '../lib/api';
import { useDeliveryCity } from '../lib/deliveryCity';
import { formatPrice } from '../lib/utils';
import { useTr, useLoc } from '../lib/tr';
import { PageShell, PageBanner, Panel, SectionTitle, RfqBanner, firstImage } from '../components/design';

// Page dédiée aux offres en cours : une vitrine (remises, fin proche, par catégorie),
// et non un simple filtre du catalogue.
const discount = (p) => (p.price > 0 && p.effective_price < p.price ? Math.round((1 - p.effective_price / p.price) * 100) : 0);
const msLeft = (p) => (p.promo_ends_at ? new Date(p.promo_ends_at).getTime() - Date.now() : Infinity);
const DAY = 86400000;

const endsLabel = (p, tr = (f) => f) => {
  const ms = msLeft(p);
  if (!Number.isFinite(ms)) return null;
  if (ms < DAY) { const h = Math.max(1, Math.round(ms / 3600000)); return tr(`Se termine dans ${h} h`, `Ends in ${h} h`); }
  const d = Math.ceil(ms / DAY);
  return tr(`Se termine dans ${d} j`, `Ends in ${d} day${d > 1 ? 's' : ''}`);
};

const SORTS = [
  ['discount', 'Plus forte remise', 'Biggest discount'],
  ['ending', 'Fin la plus proche', 'Ending soonest'],
  ['price', 'Prix croissant', 'Price: low to high'],
];

export default function PromotionsPage() {
  const tr = useTr();
  const { L, u } = useLoc();
  const [city] = useDeliveryCity();
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState('');
  const [sort, setSort] = useState('discount');

  useEffect(() => {
    document.title = 'Promotions | AfriSupply';
    setLoading(true);
    productsAPI.getAll({ promo_only: true, limit: 100, city: city || undefined })
      .then((r) => setProducts((r.data || []).filter((p) => p.on_promo)))
      .catch(() => setProducts([]))
      .finally(() => setLoading(false));
  }, [city]);

  const categories = useMemo(() => {
    const m = new Map();
    products.forEach((p) => p.category_name && m.set(p.category_name, (m.get(p.category_name) || 0) + 1));
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [products]);
  const catEn = useMemo(() => Object.fromEntries(products.filter((p) => p.category_name_en).map((p) => [p.category_name, p.category_name_en])), [products]);

  const shown = useMemo(() => {
    const list = products.filter((p) => !category || p.category_name === category);
    const by = {
      discount: (a, b) => discount(b) - discount(a),
      ending: (a, b) => msLeft(a) - msLeft(b),
      price: (a, b) => a.effective_price - b.effective_price,
    }[sort];
    return [...list].sort(by);
  }, [products, category, sort]);

  const best = products.reduce((m, p) => Math.max(m, discount(p)), 0);
  const endingSoon = useMemo(
    () => products.filter((p) => msLeft(p) < 3 * DAY).sort((a, b) => msLeft(a) - msLeft(b)).slice(0, 4),
    [products],
  );
  const chip = (on) => `shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs sm:text-sm transition-colors ${on ? 'bg-slate-900 border-slate-900 text-white' : 'bg-white border-slate-200 text-slate-700 hover:border-accent hover:text-accent'}`;

  const stats = !loading && products.length > 0 && (
    <div className="flex gap-2 sm:gap-3">
      {[[products.length, tr(products.length > 1 ? 'offres en cours' : 'offre en cours', 'live offers'), 'text-slate-900'],
        [`−${best} %`, tr('meilleure remise', 'best discount'), 'text-accent'],
        ...(endingSoon.length ? [[endingSoon.length, tr('finissent sous 3 j', 'end within 3 days'), 'text-red-600']] : [])].map(([v, l, c]) => (
        <div key={l} className="bg-white/80 border border-slate-200 rounded-xl px-3 sm:px-4 py-2 text-center min-w-[5.5rem]">
          <p className={`font-heading font-black text-xl sm:text-2xl ${c}`}>{v}</p>
          <p className="text-[11px] text-slate-500 leading-tight">{l}</p>
        </div>
      ))}
    </div>
  );

  return (
    <Layout>
      <PageShell>
        <PageBanner
          crumbs={[[tr('Accueil', 'Home'), '/'], [tr('Promotions', 'Deals')]]}
          title={<span className="inline-flex items-center gap-2"><Tag size={28} weight="fill" className="text-accent" />{tr('Promotions', 'Deals')}</span>}
          sub={tr('Prix réduits fixés par les fournisseurs, pour une durée limitée.', 'Reduced prices set by suppliers, for a limited time.')}
          aside={stats}
        >
          <p className="mt-3 inline-flex items-center gap-1.5 text-xs text-slate-600">
            <ShieldCheck size={15} weight="duotone" className="text-primary" />
            {tr('Le paiement reste bloqué jusqu’à la réception de votre commande.', 'Payment stays held until you receive your order.')}
          </p>
        </PageBanner>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Bientôt terminées */}
          {endingSoon.length > 0 && (
            <Panel className="mt-4 p-4 sm:p-5 border-red-100">
              <SectionTitle title={<span className="inline-flex items-center gap-2"><Clock size={22} className="text-red-600" />{tr('Bientôt terminées', 'Ending soon')}</span>}
                sub={tr('Dernière chance de profiter de ces prix', 'Last chance for these prices')} />
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                {endingSoon.map((p) => (
                  <Link key={p.id} to={`/products/${p.id}`}
                    className="group flex gap-3 rounded-lg border border-slate-200 hover:border-red-300 hover:shadow-md bg-white p-2.5 transition">
                    <span className="relative w-20 h-20 shrink-0 rounded-md overflow-hidden bg-slate-100">
                      <img src={firstImage(p, 200)} alt="" loading="lazy" className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300" />
                      <span className="absolute top-1 left-1 bg-accent text-white text-[10px] font-bold px-1 py-0.5 rounded">−{discount(p)}%</span>
                    </span>
                    <span className="min-w-0 flex flex-col">
                      <span className="text-[13px] text-slate-800 leading-snug line-clamp-2">{L(p)}</span>
                      <span className="mt-1 font-bold text-slate-900">{formatPrice(p.effective_price)}
                        <span className="ml-1 text-[11px] font-normal text-slate-500 line-through">{formatPrice(p.price)}</span></span>
                      <span className="mt-auto inline-flex items-center gap-1 text-[11px] font-semibold text-red-600"><Lightning size={12} weight="fill" />{endsLabel(p, tr)}</span>
                    </span>
                  </Link>
                ))}
              </div>
            </Panel>
          )}

          {/* Barre : catégories et tri */}
          <div className="mt-6"><SectionTitle title={tr('Toutes les offres', 'All deals')} /></div>
          <Panel className="mb-3 px-3 sm:px-4 py-2.5 flex flex-wrap items-center gap-2">
            <div className="w-full sm:w-auto sm:flex-1 min-w-0 flex gap-1.5 overflow-x-auto no-scrollbar">
              <button type="button" onClick={() => setCategory('')} className={chip(!category)}>
                {tr('Toutes', 'All')} <span className={!category ? 'text-white/60' : 'text-slate-400'}>{products.length}</span>
              </button>
              {categories.map(([name, n]) => (
                <button key={name} type="button" onClick={() => setCategory(name)} className={chip(category === name)}>
                  {L({ name, name_en: catEn[name] })} <span className={category === name ? 'text-white/60' : 'text-slate-400'}>{n}</span>
                </button>
              ))}
            </div>
            <label className="ml-auto flex items-center gap-2 text-sm text-slate-500">
              <span>{tr('Trier', 'Sort')}</span>
              <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label={tr('Trier les offres', 'Sort deals')}
                className="h-9 rounded-full border border-slate-300 bg-white px-3 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-accent/40">
                {SORTS.map(([k, fr, en]) => <option key={k} value={k}>{tr(fr, en)}</option>)}
              </select>
            </label>
          </Panel>

          {!loading && products.length === 0 ? (
            <Panel className="text-center py-14 px-6">
              <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><Tag size={22} /></span>
              <p className="font-heading font-bold text-lg text-slate-900">{tr('Aucune promotion en cours', 'No deals right now')}</p>
              <p className="text-sm text-slate-500 mt-1">{tr('Revenez bientôt, ou parcourez tout le catalogue.', 'Come back soon, or browse the full catalogue.')}</p>
              <Link to="/products" className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-slate-900 hover:bg-primary text-white px-5 h-10 text-sm font-semibold">
                {tr('Voir tout le catalogue', 'Browse the catalogue')} <ArrowRight size={16} />
              </Link>
            </Panel>
          ) : (
            <ProductGrid products={shown} loading={loading} />
          )}

          <div className="mt-8"><RfqBanner /></div>
        </div>
      </PageShell>
    </Layout>
  );
}
