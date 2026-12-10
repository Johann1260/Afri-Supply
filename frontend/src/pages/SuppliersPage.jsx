import React, { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { Users, SealCheck, IdentificationCard, ShieldCheck, ArrowRight, ArrowDown, MapPin } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import SupplierStore from '../components/suppliers/SupplierStore';
import { supplierAPI, productsAPI, categoriesAPI } from '../lib/api';
import { useLocale } from '../context/LocaleContext';
import { useTr, useLoc } from '../lib/tr';
import { withRetry } from '../lib/retry';
import { categoryIcon } from '../lib/categoryIcons';
import { PageShell, PageBanner, Panel, SupplierCard, RfqBanner } from '../components/design';

const STEP = 12;
const SORTS = {
  rating:   [(a, b) => (b.rating_count || 0) - (a.rating_count || 0) || (b.rating || 0) - (a.rating || 0), 'Mieux notés', 'Top rated'],
  products: [(a, b) => (b.product_count || 0) - (a.product_count || 0), 'Plus de produits', 'Most products'],
  orders:   [(a, b) => (b.orders_completed || 0) - (a.orders_completed || 0), 'Plus de commandes', 'Most orders'],
  recent:   [(a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0), 'Nouveaux', 'Newest'],
};

function SuppliersList() {
  const { localizeAnon } = useLocale();
  const tr = useTr();
  const { L, u } = useLoc();
  const [params, setParams] = useSearchParams();
  const category = params.get('category') || '';
  const [cats, setCats] = useState([]);
  const [list, setList] = useState(null);       // null = chargement
  const [city, setCity] = useState('');
  const [sort, setSort] = useState('rating');
  const [count, setCount] = useState(STEP);
  const [thumbs, setThumbs] = useState({});      // supplier_id -> produits (aperçu)

  useEffect(() => { withRetry(() => categoriesAPI.getAll()).then((r) => setCats(r.data || [])).catch(() => {}); }, []);
  useEffect(() => {
    setList(null); setCount(STEP);
    withRetry(() => supplierAPI.getAll({ limit: 100, category: category || undefined }))
      .then((r) => setList((r.data || []).map((x) => ({ ...x, company_name: localizeAnon(x.company_name) }))))
      .catch(() => setList([]));
  }, [category]); // eslint-disable-line react-hooks/exhaustive-deps

  const cities = useMemo(() => {
    const m = new Map();
    (list || []).forEach((s) => s.city && m.set(s.city, (m.get(s.city) || 0) + 1));
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [list]);

  const sorted = useMemo(() => (list || []).filter((s) => !city || s.city === city).sort(SORTS[sort][0]), [list, city, sort]);
  const shown = sorted.slice(0, count);

  // Aperçu de 3 produits pour chaque fournisseur affiché (chargé une seule fois par fournisseur)
  useEffect(() => {
    shown.filter((s) => !(s.id in thumbs)).forEach((s) => {
      setThumbs((t) => ({ ...t, [s.id]: t[s.id] || [] }));
      productsAPI.getAll({ supplier_id: s.id, limit: 3, ...(category ? { category_id: category } : {}) })
        .then((r) => setThumbs((t) => ({ ...t, [s.id]: r.data || [] }))).catch(() => {});
    });
  }, [shown]); // eslint-disable-line react-hooks/exhaustive-deps

  const setCategory = (id) => {
    setParams((p) => { const sp = new URLSearchParams(p); id ? sp.set('category', id) : sp.delete('category'); return sp; });
    setThumbs({}); setCity('');
  };
  const catName = cats.find((c) => c.id === category)?.name;
  const chip = (on) => `shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm transition-colors ${on ? 'bg-slate-900 border-slate-900 text-white' : 'bg-white border-slate-200 text-slate-700 hover:border-accent hover:text-accent'}`;

  return (
    <Layout>
      <PageShell>
        <PageBanner
          crumbs={[[tr('Accueil', 'Home'), '/'], ...(catName ? [[tr('Fournisseurs', 'Suppliers'), '/suppliers'], [catName]] : [[tr('Fournisseurs', 'Suppliers')]])]}
          title={catName ? tr(`Fournisseurs ${catName}`, `${catName} suppliers`) : tr('Fournisseurs vérifiés', 'Verified suppliers')}
          sub={<>{list ? sorted.length : '…'} {tr('entreprises contrôlées par AfriSupply, partout au Cameroun', 'companies checked by AfriSupply across Cameroon')}</>}
          aside={(
            <Link to="/register?type=supplier" className="hidden sm:inline-flex shrink-0 items-center gap-2 rounded-full bg-accent hover:bg-accent-hover text-white text-sm font-semibold h-10 px-5">
              {tr('Devenir fournisseur', 'Become a supplier')}<ArrowRight size={16} />
            </Link>
          )}
        >
          {cats.length > 0 && (
            <div className="mt-4 -mx-4 px-4 sm:mx-0 sm:px-0 flex gap-2 overflow-x-auto no-scrollbar" aria-label={tr('Secteurs', 'Sectors')}>
              <button type="button" onClick={() => setCategory('')} className={chip(!category)}>{tr('Tous les secteurs', 'All sectors')}</button>
              {cats.map((c) => { const Icon = categoryIcon(c.icon); const on = category === c.id; return (
                <button key={c.id} type="button" onClick={() => setCategory(c.id)} className={chip(on)}>
                  <Icon size={16} weight={on ? 'fill' : 'duotone'} />{L(c)}
                </button>
              ); })}
            </div>
          )}
        </PageBanner>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Ce que « vérifié » veut dire */}
          <div className="mt-4 bg-white rounded-xl border border-slate-200 grid sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-slate-100">
            {[[IdentificationCard, tr('Identité contrôlée', 'Identity checked'), tr('Pièce du responsable vérifiée', 'Owner ID verified')],
              [SealCheck, tr('Entreprise enregistrée', 'Registered business'), tr('NIU et RCCM contrôlés', 'Tax ID and registry checked')],
              [ShieldCheck, tr('Paiement protégé', 'Protected payment'), tr('Le fournisseur est payé après la livraison', 'Supplier paid after delivery')]].map(([Icon, t1, t2]) => (
              <div key={t1} className="flex items-center gap-3 p-4">
                <Icon size={28} weight="duotone" className="text-primary shrink-0" />
                <div><p className="text-sm font-semibold text-slate-900">{t1}</p><p className="text-xs text-slate-500">{t2}</p></div>
              </div>
            ))}
          </div>

          {/* Barre : villes et tri */}
          <Panel className="mt-4 mb-3 px-3 sm:px-4 py-2.5 flex flex-wrap items-center gap-2">
            <div className="flex-1 min-w-0 flex gap-1.5 overflow-x-auto no-scrollbar">
              <button type="button" onClick={() => setCity('')} className={`${chip(!city)} !py-1 !px-3 text-xs`}><MapPin size={13} />{tr('Toutes les villes', 'All cities')}</button>
              {cities.map(([c, n]) => (
                <button key={c} type="button" onClick={() => setCity(c)} className={`${chip(city === c)} !py-1 !px-3 text-xs`}>{c} <span className={city === c ? 'text-white/60' : 'text-slate-400'}>{n}</span></button>
              ))}
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-500">
              <span className="hidden sm:inline">{tr('Trier', 'Sort')}</span>
              <select value={sort} onChange={(e) => setSort(e.target.value)} className="h-9 rounded-full border border-slate-300 bg-white px-3 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-accent/40">
                {Object.entries(SORTS).map(([k, [, fr, en]]) => <option key={k} value={k}>{tr(fr, en)}</option>)}
              </select>
            </label>
          </Panel>

          {list === null ? (
            <div className="grid lg:grid-cols-2 gap-4">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="bg-white rounded-2xl border border-slate-200 p-5 animate-pulse">
                  <div className="flex gap-4"><div className="w-12 h-12 rounded-xl bg-slate-200" /><div className="flex-1 space-y-2"><div className="h-4 w-1/2 bg-slate-200 rounded" /><div className="h-3 w-1/3 bg-slate-200 rounded" /></div></div>
                  <div className="mt-4 h-12 rounded-xl bg-slate-100" />
                  <div className="mt-4 grid grid-cols-3 gap-2.5">{[0, 1, 2].map((k) => <div key={k} className="aspect-square rounded-lg bg-slate-200" />)}</div>
                </div>
              ))}
            </div>
          ) : sorted.length === 0 ? (
            <Panel className="text-center py-14 px-6">
              <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><Users size={22} /></span>
              <p className="font-heading font-bold text-lg text-slate-900">{tr('Aucun fournisseur ici pour l’instant', 'No supplier here yet')}</p>
              <p className="text-sm text-slate-500 mt-1">{tr('Envoyez une demande de devis : nous la transmettons aux fournisseurs du secteur.', 'Send a quote request: we pass it to suppliers in the sector.')}</p>
              {(category || city) && <button type="button" onClick={() => { setCategory(''); setCity(''); }} className="mt-4 inline-flex items-center rounded-full border border-slate-300 hover:border-slate-900 px-5 h-10 text-sm font-semibold">{tr('Voir tous les fournisseurs', 'See all suppliers')}</button>}
            </Panel>
          ) : (
            <>
              <div className="grid lg:grid-cols-2 gap-4">
                {shown.map((s) => <SupplierCard key={s.id} s={s} products={thumbs[s.id] || []} />)}
              </div>
              {sorted.length > count && (
                <div className="mt-6 flex flex-col items-center gap-2">
                  <button type="button" onClick={() => setCount((c) => c + STEP)}
                    className="inline-flex items-center gap-2 rounded-full bg-slate-900 hover:bg-primary text-white px-6 py-2.5 text-sm font-semibold transition-colors">
                    <ArrowDown size={16} />{tr('Voir plus de fournisseurs', 'See more suppliers')}
                  </button>
                  <p className="text-xs text-slate-500">{shown.length} {tr('sur', 'of')} {sorted.length}</p>
                </div>
              )}
            </>
          )}

          <div className="mt-8"><RfqBanner title={tr('Laissez les fournisseurs venir à vous', 'Let suppliers come to you')} /></div>

          <section className="mt-8 rounded-xl bg-white border border-slate-200 p-6 sm:p-8 flex flex-col md:flex-row md:items-center gap-4 justify-between">
            <div>
              <h2 className="font-heading font-bold text-xl sm:text-2xl text-slate-900">{tr('Vous êtes fournisseur ?', 'Are you a supplier?')}</h2>
              <p className="text-slate-500 mt-1">{tr('Ouvrez votre boutique et recevez des demandes de devis d’acheteurs professionnels.', 'Open your store and receive quote requests from professional buyers.')}</p>
            </div>
            <Link to="/sell" className="shrink-0 inline-flex items-center gap-2 bg-primary hover:bg-primary-light text-white font-semibold px-6 py-3 rounded-full">{tr('Vendre sur AfriSupply', 'Sell on AfriSupply')} <ArrowRight size={16} /></Link>
          </section>
        </div>
      </PageShell>
    </Layout>
  );
}

const SuppliersPage = () => {
  const { supplierId } = useParams();
  return supplierId ? <SupplierStore slug={supplierId} /> : <SuppliersList />;
};

export default SuppliersPage;
