import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Tag, Clock, ArrowRight } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { ProductGrid } from '../components/products';
import { productsAPI } from '../lib/api';
import { useDeliveryCity } from '../lib/deliveryCity';
import { formatPrice } from '../lib/utils';

// Page dédiée aux offres en cours : une vitrine (remises, fin proche, par catégorie),
// et non un simple filtre du catalogue.
const discount = (p) => (p.price > 0 && p.effective_price < p.price ? Math.round((1 - p.effective_price / p.price) * 100) : 0);
const msLeft = (p) => (p.promo_ends_at ? new Date(p.promo_ends_at).getTime() - Date.now() : Infinity);
const DAY = 86400000;

const endsLabel = (p) => {
  const ms = msLeft(p);
  if (!Number.isFinite(ms)) return null;
  if (ms < DAY) return `Se termine dans ${Math.max(1, Math.round(ms / 3600000))} h`;
  return `Se termine dans ${Math.ceil(ms / DAY)} j`;
};

const SORTS = [
  ['discount', 'Plus forte remise'],
  ['ending', 'Fin la plus proche'],
  ['price', 'Prix croissant'],
];

export default function PromotionsPage() {
  const [city] = useDeliveryCity();
  const [products, setProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState('');
  const [sort, setSort] = useState('discount');

  useEffect(() => {
    document.title = 'Promotions | AfriSupply';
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

  return (
    <Layout>
      {/* Bandeau */}
      <section className="bg-primary text-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-14">
          <p className="inline-flex items-center gap-2 text-sm font-semibold text-accent bg-white/10 px-3 py-1 rounded-full mb-4">
            <Tag className="w-4 h-4" weight="fill" /> Offres fournisseurs en cours
          </p>
          <h1 className="font-heading font-bold text-3xl sm:text-4xl mb-3">Promotions</h1>
          <p className="text-white/80 max-w-2xl">
            Prix réduits fixés par les fournisseurs, pour une durée limitée. Le paiement reste protégé par séquestre
            jusqu'à la réception de votre commande.
          </p>
          {!loading && products.length > 0 && (
            <div className="flex flex-wrap gap-3 mt-6">
              <div className="bg-white/10 rounded-xl px-4 py-3">
                <p className="text-2xl font-bold">{products.length}</p>
                <p className="text-xs text-white/70">offre{products.length > 1 ? 's' : ''} en cours</p>
              </div>
              <div className="bg-white/10 rounded-xl px-4 py-3">
                <p className="text-2xl font-bold">−{best} %</p>
                <p className="text-xs text-white/70">meilleure remise</p>
              </div>
              {endingSoon.length > 0 && (
                <div className="bg-white/10 rounded-xl px-4 py-3">
                  <p className="text-2xl font-bold">{endingSoon.length}</p>
                  <p className="text-xs text-white/70">se terminent sous 3 jours</p>
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-10">
        {/* Bientôt terminées */}
        {endingSoon.length > 0 && (
          <section>
            <h2 className="font-heading font-bold text-xl text-slate-900 mb-4 flex items-center gap-2">
              <Clock className="w-5 h-5 text-red-600" /> Bientôt terminées
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {endingSoon.map((p) => (
                <Link key={p.id} to={`/products/${p.id}`}
                  className="flex gap-3 bg-white border border-red-100 rounded-xl p-3 hover:border-red-300 transition-colors">
                  <img src={p.images?.[0]} alt="" className="w-16 h-16 rounded-lg object-cover bg-slate-100 shrink-0" />
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-900 line-clamp-2">{p.name}</p>
                    <p className="text-sm font-bold text-primary">{formatPrice(p.effective_price)}
                      <span className="ml-1 text-xs font-medium text-red-600">−{discount(p)} %</span></p>
                    <p className="text-xs text-red-600">{endsLabel(p)}</p>
                  </div>
                </Link>
              ))}
            </div>
          </section>
        )}

        {/* Toutes les offres */}
        <section>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
            <h2 className="font-heading font-bold text-xl text-slate-900">Toutes les offres</h2>
            <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Trier les offres"
              className="border border-slate-200 rounded-lg px-3 py-2 text-sm bg-white">
              {SORTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </div>
          {categories.length > 1 && (
            <div className="flex gap-2 overflow-x-auto -mx-1 px-1 pb-2 mb-4">
              <button onClick={() => setCategory('')}
                className={`px-3 py-1.5 rounded-full text-sm border whitespace-nowrap ${!category ? 'bg-slate-900 text-white border-slate-900' : 'bg-white border-slate-200 text-slate-600'}`}>
                Toutes <span className="opacity-60">{products.length}</span>
              </button>
              {categories.map(([name, n]) => (
                <button key={name} onClick={() => setCategory(name)}
                  className={`px-3 py-1.5 rounded-full text-sm border whitespace-nowrap ${category === name ? 'bg-slate-900 text-white border-slate-900' : 'bg-white border-slate-200 text-slate-600'}`}>
                  {name} <span className="opacity-60">{n}</span>
                </button>
              ))}
            </div>
          )}

          {!loading && products.length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-xl p-12 text-center">
              <Tag className="w-12 h-12 mx-auto text-slate-300 mb-3" />
              <p className="font-semibold text-slate-600">Aucune promotion en cours</p>
              <Link to="/products" className="inline-flex items-center gap-1 text-accent mt-3 hover:underline">
                Voir tout le catalogue <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
          ) : (
            <ProductGrid products={shown} loading={loading} />
          )}
        </section>
      </div>
    </Layout>
  );
}
