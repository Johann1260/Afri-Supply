import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CaretRight, ShieldCheck, Truck, DeviceMobile, SealCheck, FileText, Lightning,
  ArrowRight, Tag, Storefront, ChatsCircle, Package, CircleNotch,
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import HeroSearch from '../components/search/HeroSearch';
import { categoriesAPI, productsAPI, supplierAPI, statsAPI } from '../lib/api';
import { categoryIcon } from '../lib/categoryIcons';
import { withRetry } from '../lib/retry';
import { useAuth } from '../context/AuthContext';
import { SectionTitle, CompactProduct, SupplierCard, QuickRfq, RfqBanner, PhotoTile, denseGrid } from '../components/design';

/* Maquette de la nouvelle page d'accueil (aperçu, non liée au menu).
   Mise en page de place de marché B2B : catégories à gauche, bannière au centre,
   demande de devis rapide à droite, offres du jour, produits en grille dense. */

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

export default function HomePage() {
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
          <div className="mt-8"><RfqBanner /></div>

          {/* Catégories en images */}
          {catImages.length > 0 && (
            <section className="mt-8">
              <SectionTitle title="Explorer par secteur" to="/categories" />
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {catImages.map((c) => (
                  <PhotoTile key={c.id} to={`/products?category_id=${c.id}`} img={c.image_url} title={c.name} />
                ))}
              </div>
            </section>
          )}

          {/* Produits populaires */}
          {popular.length > 0 && (
            <section className="mt-8">
              <SectionTitle title="Produits les plus demandés" sub="Sélectionnés selon les commandes et les consultations" to="/products" />
              <div className={denseGrid}>
                {popular.map((p) => <CompactProduct key={p.id} p={p} />)}
              </div>
            </section>
          )}

          {/* Plus de produits */}
          {more.length > 0 && (
            <section className="mt-8">
              <SectionTitle title="Découvrir plus de produits" sub="Tout le catalogue, des fournisseurs vérifiés de tout le Cameroun" to="/products" />
              <div className={denseGrid}>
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
