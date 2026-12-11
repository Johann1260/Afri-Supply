import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { X, Star } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { productsAPI } from '../lib/api';
import { useCompare, toggleCompare, clearCompare } from '../lib/compare';
import { useTr, useLoc } from '../lib/tr';
import { useLocale } from '../context/LocaleContext';
import { formatPrice, getImageUrl } from '../lib/utils';
import { unitPriceFor } from '../components/products/ProductPricing';

/** Comparateur de produits (B1.6–B1.7) : prix, MOQ, délai, norme, note côte à côte. */
const ComparePage = () => {
  const tr = useTr();
  const { L, u } = useLoc();
  const { tf, localizeAnon } = useLocale();
  const ids = useCompare();
  const [items, setItems] = useState(null);

  useEffect(() => {
    Promise.all(ids.map((id) => productsAPI.getById(id).then((r) => r.data).catch(() => null)))
      .then((rows) => setItems(rows.filter(Boolean)));
  }, [ids.join(',')]); // eslint-disable-line react-hooks/exhaustive-deps

  const rows = [
    [tr('Prix unitaire', 'Unit price'), (p) => {
      const u = unitPriceFor(p, p.min_order_quantity || 1);
      return <>{formatPrice(u)}{u < Number(p.price) && <span className="block text-xs text-slate-500 line-through">{formatPrice(p.price)}</span>}</>;
    }, (p) => unitPriceFor(p, p.min_order_quantity || 1), 'min'],
    [tr('Commande minimum', 'Minimum order'), (p) => `${p.min_order_quantity} ${u(p.unit, p.min_order_quantity)}`],
    [tr('Prix dégressifs', 'Volume pricing'), (p) => (p.price_tiers || []).length
      ? p.price_tiers.map((t) => `${t.min_qty}+ : ${formatPrice(t.price)}`).join(' · ') : '—'],
    [tr("Délai d'expédition", 'Lead time'), (p) => `${p.lead_time_days ?? 3} ${tr('j', 'd')}`, (p) => p.lead_time_days ?? 3, 'min'],
    [tr('Normes', 'Standards'), (p) => p.norms || '—'],
    [tr('Note', 'Rating'), (p) => p.rating > 0 ? <span className="inline-flex items-center gap-1"><Star className="w-4 h-4 text-yellow-500" weight="fill" />{p.rating.toFixed(1)} ({p.review_count})</span> : '—',
      (p) => p.rating || 0, 'max'],
    [tr('Stock', 'Stock'), (p) => p.is_available ? `${p.stock_quantity} ${u(p.unit, p.stock_quantity)}` : tr('Rupture', 'Out of stock')],
    [tr('Fiches techniques', 'Data sheets'), (p) => (p.documents || []).length || '—'],
    [tr('Fournisseur', 'Supplier'), (p) => localizeAnon(p.supplier_company || p.supplier_name || '—')],
  ];
  const best = (fn, dir) => {
    if (!fn || !items?.length) return null;
    const vals = items.map(fn); const b = dir === 'min' ? Math.min(...vals) : Math.max(...vals);
    return vals.filter((v) => v === b).length === vals.length ? null : b;
  };

  return (
    <Layout>
      <div className="max-w-7xl mx-auto px-4 py-8">
        <div className="flex items-center justify-between flex-wrap gap-3 mb-6">
          <h1 className="section-heading">{tr('Comparer les produits', 'Compare products')}</h1>
          {ids.length > 0 && <Button variant="outline" onClick={clearCompare}>{tr('Vider la sélection', 'Clear selection')}</Button>}
        </div>
        {items === null ? <p className="text-slate-400">…</p> : items.length < 2 ? (
          <div className="bg-white border rounded-xl p-8 text-center">
            <p className="text-slate-600 mb-4">{tr('Cochez « Comparer » sur 2 à 4 produits du catalogue.', 'Tick "Compare" on 2 to 4 catalogue products.')}</p>
            <Link to="/products"><Button>{tr('Aller au catalogue', 'Browse the catalogue')}</Button></Link>
          </div>
        ) : (
          <div className="overflow-x-auto bg-white border border-slate-200 rounded-xl">
            <table className="w-full text-sm min-w-[640px]">
              <thead><tr>
                <th className="w-44" />
                {items.map((p) => (
                  <th key={p.id} className="p-4 text-left align-top">
                    <div className="relative">
                      <button type="button" aria-label={tr('Retirer', 'Remove')} onClick={() => toggleCompare(p.id)} className="absolute -top-1 -right-1 text-slate-400 hover:text-red-600"><X className="w-4 h-4" /></button>
                      {p.images?.[0] && <img src={getImageUrl(p.images[0], 400)} alt="" className="w-20 h-20 object-cover rounded-lg mb-2" />}
                      <Link to={`/products/${p.id}`} className="font-semibold hover:text-accent line-clamp-2">{tf(p, 'name')}</Link>
                    </div>
                  </th>
                ))}
              </tr></thead>
              <tbody className="divide-y">
                {rows.map(([label, render, metric, dir]) => {
                  const b = best(metric, dir);
                  return (
                    <tr key={label}>
                      <td className="p-4 text-slate-500 font-medium">{label}</td>
                      {items.map((p) => (
                        <td key={p.id} className={`p-4 ${b !== null && metric(p) === b ? 'bg-green-50 font-semibold text-green-800' : ''}`}>{render(p)}</td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Layout>
  );
};

export default ComparePage;
