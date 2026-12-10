import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Star, MapPin, Calendar, SealCheck, ChatCircle, FileText, Package, ShieldCheck, Buildings,
  Users, CircleNotch, ArrowDown, MagnifyingGlass, Truck, IdentificationCard, CaretRight,
} from '@phosphor-icons/react';
import { Layout } from '../layout';
import { ProductGrid } from '../products';
import { storefrontAPI, supplierAPI, productsAPI, reviewsV2API } from '../../lib/api';
import { useLocale } from '../../context/LocaleContext';
import { useTr, useLoc } from '../../lib/tr';
import { formatDate, getImageUrl } from '../../lib/utils';
import { withRetry } from '../../lib/retry';
import { PageShell, Panel, Crumbs, SupplierAvatar, RfqBanner } from '../design';

/* Boutique d'un fournisseur, façon grande place de marché :
   bandeau, identité et chiffres de confiance, catalogue filtrable, à propos, avis. */

const PAGE = 20;
const CRIT = { quality: ['Qualité', 'Quality'], conformity: ['Conformité', 'As described'], delay: ['Délai', 'Timeliness'], communication: ['Communication', 'Communication'] };

const Stars = ({ value, size = 14 }) => (
  <span className="inline-flex items-center gap-0.5">
    {[...Array(5)].map((_, i) => (
      <Star key={i} size={size} weight="fill" className={i < Math.round(value || 0) ? 'text-amber-400' : 'text-slate-200'} />
    ))}
  </span>
);

export default function SupplierStore({ slug }) {
  const { tf, localizeAnon } = useLocale();
  const tr = useTr();
  const { L, u } = useLoc();
  const [data, setData] = useState(null);       // { storefront, supplier }
  const [error, setError] = useState(false);
  const [products, setProducts] = useState([]);
  const [more, setMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [ratings, setRatings] = useState([]);
  const [summary, setSummary] = useState(null);
  const [cat, setCat] = useState('');
  const [q, setQ] = useState('');

  useEffect(() => {
    let live = true;
    setData(null); setError(false); setProducts([]); setRatings([]); setSummary(null); setCat(''); setQ('');
    withRetry(() => storefrontAPI.getBySlug(slug)).then((r) => {
      if (!live) return;
      const d = r.data || {};
      setData({ storefront: d.storefront || {}, supplier: d.supplier || {} });
      const list = d.products || [];
      setProducts(list);
      setMore(list.length >= PAGE);
      const sid = d.supplier?.id || d.storefront?.supplier_id;
      if (!sid) return;
      supplierAPI.getRatings(sid).then((x) => live && setRatings(x.data || [])).catch(() => {});
      reviewsV2API.supplierSummary(sid).then((x) => live && setSummary(x.data || null)).catch(() => {});
    }).catch(() => live && setError(true));
    return () => { live = false; };
  }, [slug]);

  const s = data ? { ...data.supplier, ...data.storefront, id: data.supplier.id || data.storefront.supplier_id } : null;

  const loadMore = async () => {
    if (!s || loadingMore) return;
    setLoadingMore(true);
    try {
      const r = await withRetry(() => productsAPI.getAll({ supplier_id: s.id, limit: PAGE, skip: products.length }));
      const items = r.data || [];
      setProducts((p) => [...p, ...items.filter((x) => !p.some((y) => y.id === x.id))]);
      setMore(items.length >= PAGE);
    } catch { /* le bouton reste disponible */ } finally { setLoadingMore(false); }
  };

  // Familles de produits du fournisseur, tirées de son catalogue
  const cats = useMemo(() => {
    const m = new Map();
    products.forEach((p) => p.category_name && m.set(p.category_id, { id: p.category_id, name: p.category_name, name_en: p.category_name_en, n: (m.get(p.category_id)?.n || 0) + 1 }));
    return [...m.values()].sort((a, b) => b.n - a.n);
  }, [products]);

  const shown = useMemo(() => {
    const term = q.trim().toLowerCase();
    return products.filter((p) => (!cat || p.category_id === cat) && (!term || `${p.name || ''} ${p.name_en || ''}`.toLowerCase().includes(term)));
  }, [products, cat, q]);

  // Répartition des notes à partir des avis reçus
  const dist = useMemo(() => {
    const d = [0, 0, 0, 0, 0];
    ratings.forEach((r) => { const k = Math.min(5, Math.max(1, Math.round(r.rating || 0))); d[k - 1] += 1; });
    return d;
  }, [ratings]);

  if (error) {
    return (
      <Layout>
        <PageShell>
          <div className="max-w-2xl mx-auto px-4 py-20 text-center">
            <span className="mx-auto mb-4 w-14 h-14 rounded-full bg-white border border-slate-200 text-slate-400 flex items-center justify-center"><Buildings size={26} /></span>
            <h1 className="font-heading font-bold text-2xl text-slate-900">{tr('Boutique introuvable', 'Store not found')}</h1>
            <p className="text-slate-500 mt-1">{tr('Ce fournisseur n’existe pas ou n’est plus actif.', 'This supplier does not exist or is no longer active.')}</p>
            <Link to="/suppliers" className="mt-5 inline-flex items-center rounded-full bg-slate-900 hover:bg-primary text-white px-6 h-11 text-sm font-semibold">{tr('Voir les fournisseurs', 'See suppliers')}</Link>
          </div>
        </PageShell>
      </Layout>
    );
  }

  if (!s) {
    return (
      <Layout>
        <PageShell>
          <div className="h-44 sm:h-56 bg-slate-200 animate-pulse" />
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 -mt-14 relative">
            <Panel className="p-6 animate-pulse flex gap-4">
              <div className="w-20 h-20 rounded-2xl bg-slate-200" />
              <div className="flex-1 space-y-3"><div className="h-6 w-1/3 bg-slate-200 rounded" /><div className="h-4 w-1/2 bg-slate-200 rounded" /></div>
            </Panel>
          </div>
        </PageShell>
      </Layout>
    );
  }

  const name = localizeAnon(s.company_name);
  const rating = Number(s.rating || s.avg_rating || 0);
  const ratingCount = s.rating_count || s.review_count || ratings.length || 0;
  const since = s.year_established || (s.member_since || s.created_at ? new Date(s.member_since || s.created_at).getFullYear() : null);
  const badges = (s.badge_details || []).map((b) => (tr(b.label, b.label_en || b.label)));
  const about = tf(s, 'about');
  const headline = tf(s, 'headline');
  const crit = Object.entries(summary?.criteria || {});

  const facts = [
    [Package, s.product_count ?? s.products_count ?? 0, tr('produits', 'products')],
    [Truck, s.orders_completed ?? 0, tr('commandes livrées', 'orders delivered')],
    [Star, rating ? rating.toFixed(1) : '—', tr(`${ratingCount} avis`, `${ratingCount} reviews`)],
    [Calendar, since || '—', tr('sur AfriSupply depuis', 'on AfriSupply since')],
  ];

  return (
    <Layout>
      <PageShell>
        {/* Bandeau : photo du fournisseur, sinon photo neutre assombrie */}
        <div className="relative h-44 sm:h-56 lg:h-64 overflow-hidden bg-primary">
          <img src={s.banner_image ? getImageUrl(s.banner_image, 1600) : '/hero-bg1.webp'} alt="" className="absolute inset-0 w-full h-full object-cover" />
          <div className={`absolute inset-0 ${s.banner_image ? 'bg-gradient-to-t from-slate-900/60 to-transparent' : 'bg-gradient-to-r from-primary-dark/95 via-primary/85 to-primary/60'}`} />
          <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4">
            <Crumbs light items={[[tr('Accueil', 'Home'), '/'], [tr('Fournisseurs', 'Suppliers'), '/suppliers'], [name]]} />
          </div>
        </div>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Identité */}
          <Panel className="relative -mt-16 sm:-mt-20 p-5 sm:p-6 shadow-[0_16px_40px_-24px_rgba(3,65,104,0.45)]">
            <div className="flex flex-col md:flex-row md:items-start gap-4 md:gap-6">
              {s.logo
                ? <img src={getImageUrl(s.logo, 200)} alt="" className="w-20 h-20 rounded-2xl object-cover border border-slate-200 bg-white shrink-0" />
                : <SupplierAvatar name={name} size="w-20 h-20 text-2xl" />}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="font-heading font-black text-2xl sm:text-3xl text-slate-900 leading-tight">{name}</h1>
                  <span className="inline-flex items-center gap-1 rounded-full bg-sky-50 text-sky-700 text-xs font-semibold px-2.5 py-1"><SealCheck size={14} weight="fill" />{tr('Vérifié', 'Verified')}</span>
                </div>
                {headline && <p className="text-slate-600 mt-1">{headline}</p>}
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-500">
                  <span className="inline-flex items-center gap-1"><MapPin size={15} />{[s.city, s.country].filter(Boolean).join(', ') || 'Cameroun'}</span>
                  {rating > 0 && <span className="inline-flex items-center gap-1.5"><Stars value={rating} /><strong className="text-slate-900">{rating.toFixed(1)}</strong>({ratingCount})</span>}
                  {s.employee_count && <span className="inline-flex items-center gap-1"><Users size={15} />{s.employee_count} {tr('employés', 'employees')}</span>}
                </div>
                {badges.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {badges.map((b) => <span key={b} className="rounded-full bg-slate-100 text-slate-700 text-xs font-medium px-2.5 py-1">{b}</span>)}
                  </div>
                )}
              </div>
              {/* Actions : un bloc à part, deux boutons de même gabarit, le devis en premier */}
              <div className="shrink-0 md:w-64 md:rounded-2xl md:bg-slate-50 md:border md:border-slate-100 md:p-3">
                <div className="flex md:flex-col gap-2">
                  <Link to="/rfq"
                    className="group flex-1 inline-flex items-center gap-3 rounded-xl bg-accent hover:bg-accent-hover text-white font-semibold h-12 pl-2 pr-4 shadow-[0_8px_20px_-10px_rgba(255,106,0,0.7)] hover:-translate-y-px transition-all">
                    <span className="w-8 h-8 shrink-0 rounded-lg bg-white/20 flex items-center justify-center"><FileText size={18} weight="bold" /></span>
                    <span className="flex-1 text-left whitespace-nowrap"><span className="sm:hidden">{tr('Devis', 'Quote')}</span><span className="hidden sm:inline">{tr('Demander un devis', 'Request a quote')}</span></span>
                    <CaretRight size={14} weight="bold" className="hidden md:block opacity-70 group-hover:translate-x-0.5 transition-transform" />
                  </Link>
                  <Link to={`/messages/${s.id}`}
                    className="group flex-1 inline-flex items-center gap-3 rounded-xl bg-white border border-slate-200 hover:border-primary/40 hover:bg-primary/5 text-primary font-semibold h-12 pl-2 pr-4 transition-colors">
                    <span className="w-8 h-8 shrink-0 rounded-lg bg-primary/10 flex items-center justify-center"><ChatCircle size={18} weight="duotone" /></span>
                    <span className="flex-1 text-left whitespace-nowrap">{tr('Contacter', 'Contact')}</span>
                    <CaretRight size={14} weight="bold" className="hidden md:block opacity-50 group-hover:translate-x-0.5 transition-transform" />
                  </Link>
                </div>
                <p className="hidden md:flex items-center justify-center gap-1.5 mt-2.5 text-[11px] text-slate-500">
                  <ShieldCheck size={13} weight="fill" className="text-emerald-600" />{tr('Paiement protégé par AfriSupply', 'Payment protected by AfriSupply')}
                </p>
              </div>
            </div>

            <dl className="mt-5 grid grid-cols-2 sm:grid-cols-4 gap-2">
              {facts.map(([Icon, v, l]) => (
                <div key={l} className="rounded-xl bg-slate-50 px-3 py-3 flex items-center gap-3">
                  <span className="w-9 h-9 shrink-0 rounded-full bg-white text-primary flex items-center justify-center"><Icon size={18} weight="duotone" /></span>
                  <span className="min-w-0"><dd className="font-heading font-bold text-lg text-slate-900 leading-tight">{v}</dd><dt className="text-[11px] text-slate-500 leading-tight">{l}</dt></span>
                </div>
              ))}
            </dl>
          </Panel>

          <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem] items-start">
            {/* Catalogue */}
            <section className="min-w-0">
              <Panel className="mb-3 p-3 sm:p-4">
                <div className="flex flex-col sm:flex-row sm:items-center gap-3">
                  <h2 className="font-heading font-bold text-lg text-slate-900 shrink-0">{tr('Catalogue', 'Catalogue')} <span className="text-slate-400 font-normal text-sm">({shown.length})</span></h2>
                  <label className="relative sm:ml-auto sm:w-64">
                    <span className="sr-only">{tr('Chercher dans la boutique', 'Search this store')}</span>
                    <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={tr('Chercher dans la boutique', 'Search this store')}
                      className="w-full h-9 rounded-full border border-slate-300 pl-4 pr-9 text-sm focus:outline-none focus:ring-2 focus:ring-accent/40 focus:border-accent" />
                    <MagnifyingGlass size={16} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400" />
                  </label>
                </div>
                {cats.length > 1 && (
                  <div className="mt-3 -mx-1 px-1 flex gap-2 overflow-x-auto no-scrollbar">
                    {[{ id: '', name: tr('Tout', 'All'), n: products.length }, ...cats].map((c) => (
                      <button key={c.id || 'all'} type="button" onClick={() => setCat(c.id)}
                        className={`shrink-0 rounded-full border px-3 py-1.5 text-sm transition-colors ${cat === c.id ? 'bg-slate-900 border-slate-900 text-white' : 'bg-white border-slate-200 text-slate-700 hover:border-accent hover:text-accent'}`}>
                        {L(c)} <span className={cat === c.id ? 'text-white/60' : 'text-slate-400'}>{c.n}</span>
                      </button>
                    ))}
                  </div>
                )}
              </Panel>

              <ProductGrid products={shown} loading={false} cols="grid-cols-2 sm:grid-cols-3 xl:grid-cols-4"
                empty={(
                  <Panel className="text-center py-12 px-6">
                    <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><Package size={22} /></span>
                    <p className="text-slate-600">{products.length ? tr('Aucun produit ne correspond.', 'No matching product.') : tr('Ce fournisseur n’a pas encore de produit en ligne.', 'No product online yet.')}</p>
                  </Panel>
                )} />

              {more && !q && !cat && (
                <div className="mt-6 flex justify-center">
                  <button type="button" onClick={loadMore} disabled={loadingMore}
                    className="inline-flex items-center gap-2 rounded-full bg-slate-900 hover:bg-primary text-white px-6 py-2.5 text-sm font-semibold transition-colors disabled:opacity-70">
                    {loadingMore ? <CircleNotch size={16} className="animate-spin" /> : <ArrowDown size={16} />}
                    {tr('Voir plus de produits', 'See more products')}
                  </button>
                </div>
              )}
            </section>

            {/* À propos, garanties, avis */}
            <aside className="space-y-4 lg:sticky lg:top-[128px]">
              <Panel className="p-5">
                <h2 className="font-heading font-bold text-slate-900">{tr('À propos', 'About')}</h2>
                {about
                  ? <p className="mt-2 text-sm text-slate-600 whitespace-pre-line line-clamp-[10]">{about}</p>
                  : <p className="mt-2 text-sm text-slate-500">{tr('Fournisseur vérifié par AfriSupply, basé à', 'Supplier verified by AfriSupply, based in')} {s.city || 'Cameroun'}.</p>}
                {(s.specialties || []).length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {s.specialties.map((x) => <span key={x} className="rounded-full bg-accent/10 text-accent text-xs font-medium px-2.5 py-1">{x}</span>)}
                  </div>
                )}
                {(s.certifications || []).length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {s.certifications.map((x) => <span key={x} className="inline-flex items-center gap-1 rounded-full bg-emerald-50 text-emerald-700 text-xs font-medium px-2.5 py-1"><ShieldCheck size={12} />{x}</span>)}
                  </div>
                )}
                {(s.nui || s.rc_number) && (
                  <dl className="mt-4 pt-4 border-t border-slate-100 grid gap-2 text-sm">
                    {s.nui && <div><dt className="text-[11px] uppercase tracking-wide text-slate-400">NIU</dt><dd className="font-mono font-semibold text-slate-700">{s.nui}</dd></div>}
                    {s.rc_number && <div><dt className="text-[11px] uppercase tracking-wide text-slate-400">RCCM</dt><dd className="font-mono font-semibold text-slate-700">{s.rc_number}</dd></div>}
                  </dl>
                )}
              </Panel>

              <Panel className="p-5">
                <h2 className="font-heading font-bold text-slate-900 flex items-center gap-2"><IdentificationCard size={18} className="text-primary" />{tr('Ce que nous avons vérifié', 'What we checked')}</h2>
                <ul className="mt-3 space-y-2 text-sm text-slate-600">
                  {[tr('Identité du responsable', 'Owner identity'), tr('NIU et registre du commerce', 'Tax ID and business registry'), tr('Paiement bloqué jusqu’à la livraison', 'Payment held until delivery')].map((x) => (
                    <li key={x} className="flex items-start gap-2"><SealCheck size={16} weight="fill" className="text-sky-600 mt-0.5 shrink-0" />{x}</li>
                  ))}
                </ul>
              </Panel>

              <Panel className="p-5">
                <div className="flex items-end justify-between">
                  <h2 className="font-heading font-bold text-slate-900">{tr('Avis clients', 'Customer reviews')}</h2>
                  {rating > 0 && <span className="font-heading font-black text-2xl text-slate-900">{rating.toFixed(1)}<span className="text-sm font-normal text-slate-400">/5</span></span>}
                </div>
                {ratings.length > 0 && (
                  <div className="mt-3 space-y-1">
                    {[5, 4, 3, 2, 1].map((k) => {
                      const n = dist[k - 1]; const pct = ratings.length ? (n / ratings.length) * 100 : 0;
                      return (
                        <div key={k} className="flex items-center gap-2 text-xs text-slate-500">
                          <span className="w-3 text-right">{k}</span><Star size={11} weight="fill" className="text-amber-400" />
                          <span className="flex-1 h-1.5 rounded-full bg-slate-100 overflow-hidden"><span className="block h-full bg-amber-400 rounded-full" style={{ width: `${pct}%` }} /></span>
                          <span className="w-5 text-right">{n}</span>
                        </div>
                      );
                    })}
                  </div>
                )}
                {crit.length > 0 && (
                  <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
                    {crit.map(([k, v]) => <div key={k} className="rounded-lg bg-slate-50 px-2.5 py-1.5 flex justify-between"><dt className="text-slate-500">{tr(...(CRIT[k] || [k, k]))}</dt><dd className="font-semibold text-slate-900">{Number(v).toFixed(1)}</dd></div>)}
                  </dl>
                )}
                {ratings.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-500">{tr('Aucun avis pour l’instant.', 'No reviews yet.')}</p>
                ) : (
                  <ul className="mt-4 divide-y divide-slate-100">
                    {ratings.slice(0, 4).map((r, i) => (
                      <li key={r.id || i} className="py-3 first:pt-0">
                        <div className="flex items-center justify-between gap-2">
                          <Stars value={r.rating} size={12} />
                          <span className="text-[11px] text-slate-400">{formatDate(r.created_at)}</span>
                        </div>
                        {r.comment && <p className="mt-1 text-sm text-slate-700 line-clamp-3">{r.comment}</p>}
                        <p className="mt-0.5 text-[11px] text-slate-400">{localizeAnon(r.buyer_name) || '—'}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
            </aside>
          </div>

          <div className="mt-8"><RfqBanner title={tr('Un besoin précis pour ce fournisseur ?', 'A specific need?')} /></div>
        </div>
      </PageShell>
    </Layout>
  );
}
