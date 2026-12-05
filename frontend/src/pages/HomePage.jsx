import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  CaretRight, ShieldCheck, Truck, DeviceMobile, SealCheck, FileText, Lightning,
  Star, MapPin, ArrowRight, Tag, Storefront, ChatsCircle, Package, CircleNotch, ChatText,
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import HeroSearch from '../components/search/HeroSearch';
import { categoriesAPI, productsAPI, supplierAPI, statsAPI } from '../lib/api';
import { formatPrice, thumb } from '../lib/utils';
import { categoryIcon } from '../lib/categoryIcons';
import { withRetry } from '../lib/retry';
import { useAuth } from '../context/AuthContext';

/* Maquette de la nouvelle page d'accueil (aperçu, non liée au menu).
   Mise en page de place de marché B2B : catégories à gauche, bannière au centre,
   demande de devis rapide à droite, offres du jour, produits en grille dense. */

const DRAFT_KEY = 'afs_rfq_draft';
const UNITS = ['unité', 'tonne', 'sac', 'kg', 'litre', 'mètre', 'carton', 'pièce', 'palette'];
const CITIES = ['Douala', 'Yaoundé', 'Bafoussam', 'Garoua', 'Bamenda', 'Kribi', 'Limbé', 'Ngaoundéré', 'Bertoua', 'Maroua'];

const price = (p) => p.effective_price ?? p.promo_price ?? p.price;
const firstImage = (p, w) => thumb(p.images?.[0], w) || '/hero-bg.webp';

function QuickRfq({ compact = false }) {
  const navigate = useNavigate();
  const [f, setF] = useState({ product: '', qty: '', unit: 'unité', city: 'Douala' });
  const [tried, setTried] = useState(false);
  const ok = f.product.trim().length >= 2 && Number(f.qty) > 0;
  const go = (e) => {
    e.preventDefault();
    if (!ok) { setTried(true); return; }
    const draft = {
      title: f.product.trim(), description: '', category_id: '', delivery_location: f.city, delivery_deadline: '',
      closes_in_days: 7, mode: 'standard',
      lots: [{ title: f.product.trim(), quantity: String(parseInt(f.qty, 10)), unit: f.unit, specifications: '', target_price: '', grade: '', certificates: '' }],
    };
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify(draft)); } catch { /* quota */ }
    navigate('/rfq?draft=1');
  };
  const input = 'w-full h-10 rounded-md border border-slate-300 bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-accent/40 focus:border-accent';
  return (
    <form onSubmit={go} className="space-y-2.5">
      <input className={input} placeholder="Quel produit cherchez-vous ?" value={f.product}
        onChange={(e) => setF({ ...f, product: e.target.value })} aria-label="Produit recherché" />
      <div className="flex gap-2">
        <input className={input} type="number" min="1" inputMode="numeric" placeholder="Quantité" value={f.qty}
          onChange={(e) => setF({ ...f, qty: e.target.value })} aria-label="Quantité" />
        <select className={input + ' max-w-[45%]'} value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })} aria-label="Unité">
          {UNITS.map((u) => <option key={u}>{u}</option>)}
        </select>
      </div>
      {!compact && (
        <select className={input} value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} aria-label="Ville de livraison">
          {CITIES.map((c) => <option key={c} value={c}>Livraison à {c}</option>)}
        </select>
      )}
      {tried && !ok && <p className="text-[11px] text-red-600">Indiquez le produit et la quantité.</p>}
      <button type="submit"
        className="w-full h-11 rounded-md bg-accent hover:bg-accent-hover text-white font-semibold text-sm transition-colors">
        Demander des devis
      </button>
      <p className="text-[11px] text-slate-500 text-center">Gratuit · sans inscription pour commencer</p>
    </form>
  );
}

function Banner({ stats }) {
  const slides = [
    { img: '/hero-bg.webp', kicker: 'Marketplace B2B du Cameroun',
      title: 'Achetez en gros auprès de fournisseurs vérifiés',
      sub: 'Paiement Mobile Money bloqué jusqu’à la livraison.', cta: ['Voir le catalogue', '/products'] },
    { img: '/btp-bg.webp', kicker: 'Offres du moment',
      title: 'Promotions BTP, emballage et énergie',
      sub: 'Prix dégressifs dès les premières quantités.', cta: ['Voir les promotions', '/promotions'] },
    { img: '/maintenance-bg.webp', kicker: 'Demande de devis',
      title: 'Un besoin précis ? Recevez plusieurs offres',
      sub: `${stats?.suppliers ? stats.suppliers + ' fournisseurs vérifiés' : 'Des fournisseurs vérifiés'} peuvent vous répondre.`, cta: ['Demander un devis', '/rfq'] },
  ];
  const [i, setI] = useState(0);
  useEffect(() => { const t = setInterval(() => setI((x) => (x + 1) % slides.length), 6000); return () => clearInterval(t); }, [slides.length]);
  const s = slides[i];
  return (
    <div className="relative h-56 sm:h-72 lg:h-full min-h-[18rem] rounded-xl overflow-hidden bg-primary">
      {slides.map((x, k) => (
        <img key={x.img} src={x.img} alt="" className={`absolute inset-0 w-full h-full object-cover transition-opacity duration-700 ${k === i ? 'opacity-100' : 'opacity-0'}`}
          fetchpriority={k === 0 ? 'high' : 'low'} />
      ))}
      <div className="absolute inset-0 bg-gradient-to-r from-primary-dark/90 via-primary/70 to-transparent" />
      <div className="relative h-full flex flex-col justify-center p-6 sm:p-10 max-w-lg">
        <span className="text-accent-light text-xs font-semibold uppercase tracking-wider mb-2">{s.kicker}</span>
        <h1 className="font-heading font-black text-2xl sm:text-3xl lg:text-4xl text-white leading-tight">{s.title}</h1>
        <p className="text-white/80 text-sm sm:text-base mt-2">{s.sub}</p>
        <Link to={s.cta[1]} className="mt-5 inline-flex w-fit items-center gap-2 bg-accent hover:bg-accent-hover text-white text-sm font-semibold px-5 py-2.5 rounded-md">
          {s.cta[0]} <ArrowRight size={16} />
        </Link>
      </div>
      <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex gap-1.5">
        {slides.map((_, k) => (
          <button key={k} type="button" onClick={() => setI(k)} aria-label={`Bannière ${k + 1}`}
            className={`h-1.5 rounded-full transition-all ${k === i ? 'w-6 bg-white' : 'w-1.5 bg-white/50'}`} />
        ))}
      </div>
    </div>
  );
}

function CompactProduct({ p }) {
  const promo = p.on_promo && p.promo_price && p.promo_price < p.price;
  const off = promo ? Math.round((1 - p.promo_price / p.price) * 100) : 0;
  return (
    <Link to={`/products/${p.id}`} className="group bg-white rounded-lg border border-slate-200 hover:border-accent/50 hover:shadow-md transition overflow-hidden flex flex-col">
      <div className="relative aspect-square bg-slate-100 overflow-hidden">
        <img src={firstImage(p, 400)} alt={p.name} loading="lazy" decoding="async"
          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300" />
        {promo && <span className="absolute top-2 left-2 bg-accent text-white text-[11px] font-bold px-1.5 py-0.5 rounded">-{off}%</span>}
      </div>
      <div className="p-2.5 flex flex-col gap-1 flex-1">
        <p className="text-[13px] text-slate-800 leading-snug line-clamp-2 min-h-[2.4em]">{p.name}</p>
        <p className="text-base font-bold text-slate-900">
          {formatPrice(price(p))}
          <span className="text-[11px] font-normal text-slate-500"> /{p.unit || 'unité'}</span>
        </p>
        {promo && <p className="text-[11px] text-slate-400 line-through -mt-1">{formatPrice(p.price)}</p>}
        <p className="text-[11px] text-slate-500">Min. {p.min_order_quantity || 1} {p.unit || 'unité'}</p>
        <p className="mt-auto pt-1 flex items-center gap-1 text-[11px] text-sky-700">
          <SealCheck size={13} weight="fill" /> Fournisseur vérifié
        </p>
      </div>
    </Link>
  );
}

// Carte fournisseur : identité, chiffres de confiance, aperçu de ses produits, actions.
function SupplierCard({ s, products }) {
  const name = s.company_name || s.full_name || 'Fournisseur';
  const initials = name.replace(/[^A-Za-zÀ-ÿ0-9 ]/g, ' ').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  const count = s.product_count ?? s.products_count ?? 0;
  const year = s.created_at ? new Date(s.created_at).getFullYear() : null;
  const shown = products.slice(0, 3);
  return (
    <article className="group bg-white rounded-2xl border border-slate-200 hover:border-slate-300 hover:shadow-[0_12px_32px_-16px_rgba(3,65,104,0.35)] transition-all overflow-hidden">
      <div className="p-5 flex items-start gap-4">
        <span className="shrink-0 w-12 h-12 rounded-xl bg-gradient-to-br from-primary to-[#0b5d8f] text-white font-heading font-bold text-base flex items-center justify-center shadow-sm">{initials}</span>
        <div className="min-w-0 flex-1">
          <Link to={`/suppliers/${s.id}`} className="block font-heading font-bold text-[17px] text-slate-900 hover:text-accent truncate">{name}</Link>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1 rounded-full bg-sky-50 text-sky-700 font-semibold px-2 py-0.5"><SealCheck size={13} weight="fill" /> Vérifié</span>
            <span className="inline-flex items-center gap-1 text-slate-500"><MapPin size={13} />{s.city || 'Cameroun'}</span>
            {year && <span className="text-slate-500">Sur AfriSupply depuis {year}</span>}
          </div>
        </div>
        <span className="shrink-0 hidden sm:inline-flex items-center gap-1 rounded-lg bg-amber-50 text-amber-700 text-sm font-bold px-2.5 py-1">
          <Star size={14} weight="fill" className="text-amber-400" />{s.rating ? Number(s.rating).toFixed(1) : '—'}
          <span className="text-[11px] font-normal text-amber-700/70">({s.rating_count || 0})</span>
        </span>
      </div>

      <dl className="mx-5 grid grid-cols-3 divide-x divide-slate-100 rounded-xl bg-slate-50 py-2.5 text-center">
        <div><dd className="font-heading font-bold text-slate-900">{count}</dd><dt className="text-[11px] text-slate-500">produits</dt></div>
        <div><dd className="font-heading font-bold text-slate-900">{s.orders_completed ?? 0}</dd><dt className="text-[11px] text-slate-500">commandes livrées</dt></div>
        <div><dd className="font-heading font-bold text-slate-900">{s.rating_count || 0}</dd><dt className="text-[11px] text-slate-500">avis clients</dt></div>
      </dl>

      <div className="p-5 pt-4 grid grid-cols-3 gap-2.5">
        {shown.map((p) => (
          <Link key={p.id} to={`/products/${p.id}`} className="block min-w-0">
            <span className="block aspect-square rounded-lg overflow-hidden bg-slate-100">
              <img src={firstImage(p, 300)} alt={p.name} loading="lazy" decoding="async" className="w-full h-full object-cover hover:scale-105 transition-transform duration-300" />
            </span>
            <span className="mt-1.5 block text-xs font-bold text-slate-900 truncate">{formatPrice(price(p))}</span>
            <span className="block text-[11px] text-slate-500 truncate">{p.name}</span>
          </Link>
        ))}
        {Array.from({ length: Math.max(0, 3 - shown.length) }).map((_, i) => (
          <Link key={`e${i}`} to={`/suppliers/${s.id}`} className="aspect-square rounded-lg border border-dashed border-slate-200 bg-slate-50 flex flex-col items-center justify-center gap-1 text-[11px] text-slate-400 hover:text-accent hover:border-accent/40">
            <Package size={20} /> Voir le catalogue
          </Link>
        ))}
      </div>

      <div className="px-5 pb-5 flex gap-2">
        <Link to={`/suppliers/${s.id}`} className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full border border-slate-300 hover:border-slate-900 text-sm font-semibold text-slate-800 py-2 transition-colors">
          <Storefront size={16} /> <span className="sm:hidden">Profil</span><span className="hidden sm:inline">Voir le fournisseur</span>
        </Link>
        <Link to="/rfq" className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full bg-accent hover:bg-accent-hover text-white text-sm font-semibold py-2 transition-colors">
          <ChatText size={16} /> <span className="sm:hidden">Devis</span><span className="hidden sm:inline">Demander un devis</span>
        </Link>
      </div>
    </article>
  );
}

function SectionTitle({ title, sub, to, label = 'Tout voir' }) {
  return (
    <div className="flex items-end justify-between mb-4">
      <div>
        <h2 className="font-heading font-bold text-xl sm:text-2xl text-slate-900">{title}</h2>
        {sub && <p className="text-sm text-slate-500 mt-0.5">{sub}</p>}
      </div>
      {to && <Link to={to} className="text-sm font-medium text-primary hover:text-accent flex items-center gap-1 shrink-0">{label} <CaretRight size={14} /></Link>}
    </div>
  );
}

export default function HomePage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [cats, setCats] = useState([]);
  const [popular, setPopular] = useState([]);
  const [promos, setPromos] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [stats, setStats] = useState(null);
  // « Découvrir plus de produits » : liste paginée, chargée par blocs de 20
  const [more, setMore] = useState([]);
  const [moreDone, setMoreDone] = useState(false);
  const [moreLoading, setMoreLoading] = useState(false);
  const PAGE = 20;
  const loadMore = async () => {
    if (moreLoading || moreDone) return;
    setMoreLoading(true);
    try {
      const r = await withRetry(() => productsAPI.getAll({ limit: PAGE, skip: more.length }));
      const d = r?.data; const items = Array.isArray(d) ? d : Array.isArray(d?.items) ? d.items : [];
      setMore((m) => [...m, ...items.filter((x) => !m.some((y) => y.id === x.id))]);
      if (items.length < PAGE) setMoreDone(true);
    } catch { /* le bouton « Voir plus » reste disponible pour réessayer */ } finally { setMoreLoading(false); }
  };

  useEffect(() => {
    const arr = (r) => { const d = r?.data; return Array.isArray(d) ? d : Array.isArray(d?.items) ? d.items : []; };
    withRetry(() => categoriesAPI.getAll()).then((r) => setCats(arr(r))).catch(() => {});
    withRetry(() => productsAPI.getPopular(10)).then((r) => setPopular(arr(r))).catch(() => {});
    withRetry(() => productsAPI.getAll({ promo_only: true, limit: 12 })).then((r) => setPromos(arr(r))).catch(() => {});
    withRetry(() => supplierAPI.getAll()).then((r) => setSuppliers(arr(r).sort((a, b) => (b.rating_count || 0) - (a.rating_count || 0) || (b.product_count || 0) - (a.product_count || 0)).slice(0, 4))).catch(() => {});
    loadMore();
    withRetry(() => statsAPI.getPublic()).then((r) => setStats(r?.data || null)).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Photos des produits de chaque fournisseur, à partir des produits déjà chargés sur la page
  const supplierProducts = useMemo(() => {
    const m = {};
    [...popular, ...promos, ...more].forEach((p) => { if (!p.supplier_id) return; (m[p.supplier_id] ||= []); if (!m[p.supplier_id].some((x) => x.id === p.id)) m[p.supplier_id].push(p); });
    return m;
  }, [popular, promos, more]);

  const catImages = useMemo(() => cats.filter((c) => c.image_url).slice(0, 8), [cats]);

  return (
    <Layout>
      <div className="bg-slate-100/70 pb-12">
        {/* Bandeau de recherche (celle de l'en-tête n'apparaît qu'au défilement) */}
        <div className="bg-gradient-to-br from-orange-50 via-white to-rose-50 border-b border-slate-200/70">
          <div className="max-w-4xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
            <p className="text-center font-heading font-bold text-lg sm:text-2xl text-slate-900 mb-4">
              Trouvez vos fournisseurs industriels au Cameroun
            </p>
            <HeroSearch />
          </div>
        </div>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Catégories mobiles */}
          <div className="lg:hidden mt-4 flex gap-3 overflow-x-auto no-scrollbar pb-1">
            {cats.map((c) => { const Icon = categoryIcon(c.icon); return (
              <Link key={c.id} to={`/products?category_id=${c.id}`} className="shrink-0 w-20 flex flex-col items-center gap-1.5 text-center">
                <span className="w-14 h-14 rounded-full bg-white border border-slate-200 flex items-center justify-center text-primary"><Icon size={24} weight="duotone" /></span>
                <span className="text-[11px] leading-tight text-slate-700 line-clamp-2">{c.name}</span>
              </Link>
            ); })}
          </div>

          {/* Bloc principal : catégories / bannière / devis */}
          <div className="mt-4 grid gap-4 lg:grid-cols-[15rem_1fr_17rem]">
            <aside className="hidden lg:block bg-white rounded-xl border border-slate-200 py-2 self-stretch">
              <p className="px-4 pt-2 pb-2 text-sm font-bold text-slate-900">Catégories</p>
              <ul>
                {cats.map((c) => { const Icon = categoryIcon(c.icon); return (
                  <li key={c.id}>
                    <Link to={`/products?category_id=${c.id}`} className="group flex items-center gap-3 px-4 py-2 text-sm text-slate-700 hover:bg-accent/5 hover:text-accent">
                      <Icon size={18} weight="duotone" className="text-slate-400 group-hover:text-accent" />
                      <span className="flex-1 truncate">{c.name}</span>
                      <CaretRight size={12} className="text-slate-300 group-hover:text-accent" />
                    </Link>
                  </li>
                ); })}
              </ul>
              <Link to="/categories" className="block px-4 pt-2 text-sm font-medium text-primary hover:text-accent">Toutes les catégories</Link>
            </aside>

            <div className="flex flex-col gap-4 min-w-0">
              <Banner stats={stats} />
              <div className="grid grid-cols-3 gap-3">
                {[
                  { icon: Tag, t: 'Offres du jour', s: 'Prix réduits', to: '/promotions' },
                  { icon: Storefront, t: 'Fournisseurs vérifiés', s: 'Documents contrôlés', to: '/suppliers' },
                  { icon: Truck, t: 'Livraison', s: '10 villes', to: '/products' },
                ].map(({ icon: Icon, t, s, to }) => (
                  <Link key={t} to={to} className="bg-white rounded-xl border border-slate-200 p-3 flex flex-col sm:flex-row items-center sm:items-start gap-2 hover:border-accent/50 text-center sm:text-left">
                    <span className="w-10 h-10 shrink-0 rounded-full bg-accent/10 text-accent flex items-center justify-center"><Icon size={20} weight="duotone" /></span>
                    <span><span className="block text-[13px] font-semibold text-slate-900 leading-tight">{t}</span><span className="block text-[11px] text-slate-500">{s}</span></span>
                  </Link>
                ))}
              </div>
            </div>

            <div className="flex flex-col gap-4">
              <div className="bg-white rounded-xl border border-slate-200 p-4">
                {user ? (
                  <>
                    <p className="text-sm text-slate-500">Bonjour,</p>
                    <p className="font-semibold text-slate-900 truncate">{user.full_name || user.company_name || 'Bienvenue'}</p>
                    <div className="grid grid-cols-3 gap-2 mt-3 text-center text-[11px]">
                      {[[Package, 'Commandes', '/dashboard'], [FileText, 'Devis', '/rfq'], [ChatsCircle, 'Messages', '/messages']].map(([Icon, l, to]) => (
                        <Link key={l} to={to} className="flex flex-col items-center gap-1 p-2 rounded-lg hover:bg-slate-50 text-slate-700"><Icon size={20} className="text-primary" />{l}</Link>
                      ))}
                    </div>
                  </>
                ) : (
                  <>
                    <p className="font-semibold text-slate-900">Bienvenue sur AfriSupply</p>
                    <p className="text-xs text-slate-500 mt-0.5">Achetez en gros, payez en toute sécurité.</p>
                    <div className="grid grid-cols-2 gap-2 mt-3">
                      <Link to="/register" className="h-9 rounded-md bg-accent hover:bg-accent-hover text-white text-sm font-semibold flex items-center justify-center">S’inscrire</Link>
                      <Link to="/login" className="h-9 rounded-md border border-slate-300 hover:bg-slate-50 text-slate-700 text-sm font-semibold flex items-center justify-center">Se connecter</Link>
                    </div>
                  </>
                )}
              </div>
              <div className="bg-white rounded-xl border-2 border-accent/30 p-4 flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className="w-8 h-8 rounded-full bg-accent/10 text-accent flex items-center justify-center"><FileText size={18} weight="duotone" /></span>
                  <p className="font-bold text-slate-900">Demande de devis</p>
                </div>
                <p className="text-xs text-slate-500 mb-3">Une demande, plusieurs offres de fournisseurs vérifiés.</p>
                <QuickRfq />
              </div>
            </div>
          </div>

          {/* Garanties */}
          <div className="mt-4 bg-white rounded-xl border border-slate-200 grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 lg:divide-x divide-slate-100">
            {[
              [ShieldCheck, 'Paiement protégé', 'Le fournisseur est payé après la livraison'],
              [SealCheck, 'Fournisseurs vérifiés', 'NIU, RCCM et documents contrôlés'],
              [DeviceMobile, 'Mobile Money', 'MTN MoMo et Orange Money'],
              [Truck, 'Livraison suivie', 'Partout au Cameroun'],
            ].map(([Icon, t, s], k) => (
              <div key={t} className={`flex items-center gap-3 p-4 ${k === 1 ? 'border-l lg:border-l-0 border-slate-100' : ''}`}>
                <Icon size={28} weight="duotone" className="text-primary shrink-0" />
                <div><p className="text-sm font-semibold text-slate-900">{t}</p><p className="text-[11px] sm:text-xs text-slate-500">{s}</p></div>
              </div>
            ))}
          </div>

          {/* Offres du jour */}
          {promos.length > 0 && (
            <section className="mt-8 bg-white rounded-xl border border-slate-200 p-4 sm:p-5">
              <SectionTitle title={<span className="flex items-center gap-2"><Lightning size={22} weight="fill" className="text-accent" /> Offres du jour</span>}
                sub="Prix réduits pour une durée limitée" to="/promotions" />
              <div className="flex gap-3 overflow-x-auto no-scrollbar snap-x pb-1">
                {promos.map((p) => <div key={p.id} className="snap-start shrink-0 w-40 sm:w-44"><CompactProduct p={p} /></div>)}
              </div>
            </section>
          )}

          {/* Bandeau demande de devis */}
          <section className="mt-8 rounded-xl overflow-hidden bg-primary text-white grid lg:grid-cols-[1fr_22rem]">
            <div className="p-6 sm:p-8">
              <p className="text-accent-light text-xs font-semibold uppercase tracking-wider">Demande de devis</p>
              <h2 className="font-heading font-black text-2xl sm:text-3xl mt-1">Vous ne trouvez pas votre produit ?</h2>
              <p className="text-white/80 mt-2 max-w-xl">Décrivez votre besoin en une minute. Les fournisseurs vérifiés vous envoient leurs prix et délais, vous comparez et vous commandez en toute sécurité.</p>
              <ol className="mt-5 grid sm:grid-cols-3 gap-4">
                {[['1', 'Décrivez', 'Produit, quantité, ville'], ['2', 'Recevez', 'Plusieurs offres comparables'], ['3', 'Commandez', 'Paiement bloqué jusqu’à la livraison']].map(([n, t, s]) => (
                  <li key={n} className="flex gap-3">
                    <span className="w-8 h-8 shrink-0 rounded-full bg-accent text-white font-bold flex items-center justify-center">{n}</span>
                    <span><span className="block font-semibold">{t}</span><span className="block text-sm text-white/70">{s}</span></span>
                  </li>
                ))}
              </ol>
            </div>
            <div className="bg-white text-slate-900 p-5 sm:p-6 lg:m-4 lg:rounded-xl">
              <p className="font-bold mb-3">Commencez maintenant</p>
              <QuickRfq />
            </div>
          </section>

          {/* Catégories en images */}
          {catImages.length > 0 && (
            <section className="mt-8">
              <SectionTitle title="Explorer par secteur" to="/categories" />
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {catImages.map((c) => (
                  <Link key={c.id} to={`/products?category_id=${c.id}`} className="group relative aspect-[4/3] rounded-xl overflow-hidden bg-slate-200">
                    <img src={thumb(c.image_url, 600)} alt="" loading="lazy" decoding="async" className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300" />
                    <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-transparent" />
                    <span className="absolute bottom-3 left-3 right-3 text-white font-semibold text-sm sm:text-base leading-tight">{c.name}</span>
                  </Link>
                ))}
              </div>
            </section>
          )}

          {/* Produits populaires */}
          {popular.length > 0 && (
            <section className="mt-8">
              <SectionTitle title="Produits les plus demandés" sub="Sélectionnés selon les commandes et les consultations" to="/products" />
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
                {popular.map((p) => <CompactProduct key={p.id} p={p} />)}
              </div>
            </section>
          )}

          {/* Plus de produits */}
          {more.length > 0 && (
            <section className="mt-8">
              <SectionTitle title="Découvrir plus de produits" sub="Tout le catalogue, des fournisseurs vérifiés de tout le Cameroun" to="/products" />
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
                {more.map((p) => <CompactProduct key={p.id} p={p} />)}
              </div>
              <div className="mt-6 flex justify-center">
                {moreDone ? (
                  <Link to="/products" className="inline-flex items-center gap-2 rounded-full border border-slate-300 bg-white hover:border-accent hover:text-accent px-6 py-2.5 text-sm font-semibold text-slate-700 transition-colors">
                    Voir tout le catalogue <ArrowRight size={16} />
                  </Link>
                ) : (
                  <button type="button" onClick={loadMore} disabled={moreLoading}
                    className="inline-flex items-center gap-2 rounded-full bg-slate-900 hover:bg-primary text-white px-6 py-2.5 text-sm font-semibold transition-colors disabled:opacity-70">
                    {moreLoading ? <CircleNotch size={16} className="animate-spin" /> : null}
                    Voir plus de produits
                  </button>
                )}
              </div>
            </section>
          )}

          {/* Fournisseurs */}
          {suppliers.length > 0 && (
            <section className="mt-10">
              <SectionTitle title="Fournisseurs vérifiés" sub="Identité et documents d’entreprise contrôlés par AfriSupply" to="/suppliers" label="Tous les fournisseurs" />
              <div className="grid lg:grid-cols-2 gap-4">
                {suppliers.map((s) => <SupplierCard key={s.id} s={s} products={supplierProducts[s.id] || []} />)}
              </div>
            </section>
          )}

          {/* Vendre */}
          <section className="mt-8 rounded-xl bg-white border border-slate-200 p-6 sm:p-8 flex flex-col md:flex-row md:items-center gap-4 justify-between">
            <div>
              <h2 className="font-heading font-bold text-xl sm:text-2xl text-slate-900">Vous êtes fournisseur ?</h2>
              <p className="text-slate-500 mt-1">Recevez des demandes de devis et des commandes d’acheteurs professionnels dans tout le Cameroun.</p>
            </div>
            <Link to="/sell" className="shrink-0 inline-flex items-center gap-2 bg-primary hover:bg-primary-light text-white font-semibold px-6 py-3 rounded-md">Vendre sur AfriSupply <ArrowRight size={16} /></Link>
          </section>
        </div>
      </div>

    </Layout>
  );
}
