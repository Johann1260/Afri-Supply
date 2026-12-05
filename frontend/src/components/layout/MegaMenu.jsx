import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from '@phosphor-icons/react';
import { categoriesAPI, statsAPI, productsAPI, blogAPI } from '../../lib/api';
import { categoryIcon } from '../../lib/categoryIcons';
import { getImageUrl, thumb, formatPrice } from '../../lib/utils';
import { withRetry } from '../../lib/retry';

// Panneaux déroulants de la navigation (au survol), inspirés des grands sites B2B :
// une carte d'accroche avec chiffres clés, des vignettes avec de vraies photos du site
// (produits, promotions, catégories, articles) et une colonne de liens.
let cache = null;
let pending = null;
const arr = (r) => { const d = r?.data; return Array.isArray(d) ? d : Array.isArray(d?.items) ? d.items : Array.isArray(d?.posts) ? d.posts : []; };
const loadMenuData = () => {
  if (cache) return Promise.resolve(cache);
  if (!pending) {
    pending = Promise.all([
      withRetry(() => categoriesAPI.getAll()).then(arr).catch(() => null),
      withRetry(() => statsAPI.getPublic()).then((r) => r?.data || {}).catch(() => null),
      withRetry(() => productsAPI.getPopular(6)).then(arr).catch(() => null),
      withRetry(() => productsAPI.getAll({ promo_only: true, limit: 6 })).then(arr).catch(() => null),
      withRetry(() => blogAPI.getAll({ limit: 3 })).then(arr).catch(() => null),
    ]).then(([cats, stats, popular, promos, posts]) => {
      const data = { cats: cats || [], stats: stats || {}, popular: popular || [], promos: promos || [], posts: posts || [] };
      // en cas d'échec partiel, on ne garde pas le résultat : le prochain survol réessaiera
      if ([cats, stats, popular, promos, posts].some((x) => x === null)) { pending = null; return data; }
      cache = data;
      // préchargement des photos des panneaux, pour qu'elles soient prêtes au survol
      [...cats.slice(0, 10).map(cimg), ...popular.slice(0, 3).map(pimg), ...promos.slice(0, 3).map(pimg), ...posts.slice(0, 3).map(bimg)]
        .forEach((src) => { const i = new Image(); i.decoding = 'async'; i.src = src; });
      return cache;
    });
  }
  return pending;
};
const useMenuData = () => {
  const [data, setData] = useState(cache || { cats: [], stats: {}, popular: [], promos: [], posts: [] });
  useEffect(() => { let on = true; loadMenuData().then((d) => on && setData(d)); return () => { on = false; }; }, []);
  return data;
};
// Précharge discrètement les données dès que la souris approche de la navigation.
export const prefetchMenu = () => { loadMenuData(); };

const n = (v) => (typeof v === 'number' ? v.toLocaleString('fr-FR') : '—');
const W = 500; // vignettes légères : le panneau doit s'afficher tout de suite
const pimg = (p) => thumb(p?.images?.[0], W) || '/hero-bg.webp';
const cimg = (c) => (c?.image_url ? getImageUrl(c.image_url, W) : '/hero-bg.webp');
const bimg = (b) => (b?.cover_image ? getImageUrl(b.cover_image, W) : '/hero-bg.webp');

const Tile = ({ to, img, title, sub, badge, onNavigate, className = '' }) => (
  <Link to={to} onClick={onNavigate} className={`group relative overflow-hidden h-[240px] min-w-0 bg-primary ${className}`}>
    <img src={img} alt="" loading="lazy" decoding="async" className="absolute inset-0 w-full h-full object-cover transition-transform duration-500 group-hover:scale-105" />
    <span className="absolute inset-0 bg-gradient-to-t from-[#0b2a4a]/95 via-[#0b2a4a]/35 to-transparent" />
    {badge && <span className="absolute top-3 left-3 rounded-md bg-accent text-white text-xs font-bold px-2 py-0.5">{badge}</span>}
    <span className="absolute left-3.5 right-3.5 bottom-3.5 flex flex-col gap-2">
      <span className="block text-white font-heading font-bold text-sm leading-snug line-clamp-3 [overflow-wrap:anywhere]">{title}</span>
      <span className="flex items-center justify-between gap-2">
        <span className="min-w-0 text-white/80 text-xs truncate">{sub}</span>
        <span className="shrink-0 w-8 h-8 rounded-full bg-white text-primary flex items-center justify-center transition-transform group-hover:translate-x-0.5"><ArrowRight size={15} weight="bold" /></span>
      </span>
    </span>
  </Link>
);

const Panel = ({ intro, tiles, side, onNavigate }) => (
  <div className="flex gap-5">
    <div className="flex-1 min-w-0 grid grid-cols-[minmax(0,1.25fr)_repeat(2,minmax(0,1fr))] lg:grid-cols-[minmax(0,1.25fr)_repeat(3,minmax(0,1fr))] rounded-2xl overflow-hidden">
      <div className="bg-sky-100/80 p-5 flex flex-col min-w-0">
        <h3 className="font-heading font-bold text-lg text-[#0b2a4a] leading-tight">{intro.title}</h3>
        {intro.stats && (
          <dl className="mt-4 flex flex-wrap gap-x-5 gap-y-2">
            {intro.stats.map(([v, l]) => (
              <div key={l}><dt className="sr-only">{l}</dt><dd className="font-heading font-bold text-lg text-[#0b2a4a]">{v}</dd><dd className="text-xs text-slate-600 whitespace-nowrap">{l}</dd></div>
            ))}
          </dl>
        )}
        {intro.text && <p className="mt-2 text-sm text-slate-600 line-clamp-4">{intro.text}</p>}
        <Link to={intro.cta[1]} onClick={onNavigate} className="mt-auto pt-4 self-start">
          <span className="inline-flex items-center whitespace-nowrap rounded-full bg-[#0b2a4a] hover:bg-primary text-white text-sm font-semibold px-5 py-2.5 transition-colors">{intro.cta[0]}</span>
        </Link>
      </div>
      {tiles.slice(0, 3).map((t, i) => <Tile key={t.title + i} {...t} onNavigate={onNavigate} className={i === 2 ? 'hidden lg:block' : ''} />)}
    </div>
    <div className="hidden xl:block w-56 shrink-0 rounded-2xl bg-slate-100 p-5">
      <p className="font-heading font-bold text-base text-slate-900 mb-3">{side.title}</p>
      <ul className="space-y-1">
        {side.links.map(([label, to]) => (
          <li key={to + label}><Link to={to} onClick={onNavigate} className="block py-1.5 text-sm text-slate-700 hover:text-accent">{label}</Link></li>
        ))}
      </ul>
    </div>
  </div>
);

export const MegaMenu = ({ id, onNavigate }) => {
  const { cats, stats: s, popular, promos, posts } = useMenuData();
  const byName = (re) => cats.find((c) => re.test(c.name || '')) || null;

  if (id === 'categories') {
    const seen = new Set();
    const withImg = cats.filter((c) => c.image_url && !seen.has(c.image_url) && seen.add(c.image_url)).slice(0, 3);
    return (
      <div className="flex gap-5">
        <ul className="w-56 lg:w-64 shrink-0 rounded-2xl bg-slate-50 p-2 max-h-[240px] overflow-y-auto">
          {cats.map((c) => { const Icon = categoryIcon(c.icon); return (
            <li key={c.id}>
              <Link to={`/products?category_id=${c.id}`} onClick={onNavigate} className="flex items-center gap-3 px-3 py-2 rounded-lg text-sm text-slate-700 hover:bg-white hover:text-accent">
                <Icon size={18} className="shrink-0 text-slate-500" /> <span className="truncate">{c.name}</span>
              </Link>
            </li>
          ); })}
        </ul>
        <div className="flex-1 min-w-0 grid grid-cols-2 lg:grid-cols-3 rounded-2xl overflow-hidden">
          {withImg.map((c, i) => <Tile key={c.id} to={`/products?category_id=${c.id}`} img={cimg(c)} title={c.name} sub="Voir les produits" onNavigate={onNavigate} className={i === 2 ? 'hidden lg:block' : ''} />)}
        </div>
        <div className="hidden xl:flex w-56 shrink-0 rounded-2xl bg-slate-100 p-5 flex-col">
          <p className="font-heading font-bold text-base text-slate-900">{n(s.categories)} secteurs industriels</p>
          <p className="text-sm text-slate-600 mt-2">Du BTP à l’agroalimentaire, achetez en gros auprès de fournisseurs camerounais.</p>
          <Link to="/categories" onClick={onNavigate} className="mt-auto self-start inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline">Toutes les catégories <ArrowRight size={14} /></Link>
        </div>
      </div>
    );
  }

  const productTile = (p) => ({ to: `/products/${p.id}`, img: pimg(p), title: p.name, sub: `${formatPrice(p.effective_price ?? p.price)} / ${p.unit || 'unité'}` });
  const off = (p) => (p.promo_price && p.price ? `-${Math.round((1 - p.promo_price / p.price) * 100)}%` : null);
  const btp = byName(/btp|construction/i), agro = byName(/agro/i), emb = byName(/emball/i), metal = byName(/m[ée]tal/i), textile = byName(/textile/i), energy = byName(/[ée]nergie/i);

  const panels = {
    products: {
      intro: { title: 'Tout le catalogue industriel, prix de gros', stats: [[n(s.products), 'Produits'], [n(s.categories), 'Secteurs'], [n(s.suppliers), 'Fournisseurs']], cta: ['Voir les produits', '/products'] },
      tiles: popular.slice(0, 3).map(productTile),
      side: { title: 'Accès rapides', links: [['Produits les plus demandés', '/products'], ['Toutes les catégories', '/categories'], ['Offres du jour', '/promotions'], ['Comparateur', '/compare'], ['Demande de devis', '/rfq']] },
    },
    promotions: {
      intro: { title: 'Les meilleures offres du moment', text: 'Prix réduits pour une durée limitée, chez des fournisseurs vérifiés. Paiement Mobile Money bloqué jusqu’à la livraison.', cta: ['Voir les promotions', '/promotions'] },
      tiles: promos.slice(0, 3).map((p) => ({ ...productTile(p), badge: off(p) })),
      side: { title: 'Bon à savoir', links: [['Toutes les promotions', '/promotions'], ['Produits les plus demandés', '/products'], ['Négocier un prix : demande de devis', '/rfq']] },
    },
    suppliers: {
      intro: { title: 'Votre accès à des fournisseurs vérifiés', stats: [[n(s.suppliers), 'Fournisseurs vérifiés'], [n(s.categories), 'Secteurs couverts'], [n(s.orders_delivered), 'Commandes livrées']], cta: ['Aller découvrir', '/suppliers'] },
      tiles: [btp, agro, emb].filter(Boolean).map((c) => ({ to: `/suppliers?category=${c.id}`, img: cimg(c), title: `Fournisseurs ${c.name.toLowerCase()}`, sub: 'Documents d’entreprise contrôlés' })),
      side: { title: 'Autres accès', links: [['Annuaire des fournisseurs', '/suppliers'], ['Recevoir des offres (devis)', '/rfq'], ['Vendre sur AfriSupply', '/sell']] },
    },
    news: {
      intro: { title: 'Guides d’achat et actualités industrielles', text: 'Conseils pratiques pour acheter en gros au Cameroun : matériaux, logistique, paiement et réglementation.', cta: ['Lire le blog', '/blog'] },
      tiles: posts.slice(0, 3).map((p) => ({ to: `/blog/${p.id}`, img: bimg(p), title: p.title, sub: (p.tags || []).join(' · ') })),
      side: { title: 'Thèmes', links: [['Tous les articles', '/blog'], ['Achats BTP', '/blog'], ['Logistique et livraison', '/blog'], ['Paiement sécurisé', '/blog']] },
    },
    sell: {
      intro: { title: 'Vendez aux entreprises du Cameroun', stats: [[n(s.suppliers), 'Fournisseurs actifs'], ['5 %', 'Commission seulement'], ['0 F', 'Abonnement']], cta: ['Ouvrir mon compte', '/register?type=supplier'] },
      tiles: [
        metal && { to: '/register?type=supplier', img: cimg(metal), title: '1. Ouvrez votre compte', sub: 'Gratuit, en quelques minutes' },
        (textile || energy) && { to: '/sell', img: cimg(textile || energy), title: '2. Publiez vos produits', sub: 'Prix de gros, quantités minimales' },
        { to: '/rfq', img: cimg(energy || emb), title: '3. Répondez aux devis, soyez payé', sub: 'Paiement garanti après livraison' },
      ].filter(Boolean),
      side: { title: 'Pour les fournisseurs', links: [['Comment ça marche', '/sell'], ['Demandes de devis ouvertes', '/rfq'], ['Créer un compte fournisseur', '/register?type=supplier']] },
    },
  };
  const p = panels[id];
  return p ? <Panel {...p} onNavigate={onNavigate} /> : null;
};

export default MegaMenu;
