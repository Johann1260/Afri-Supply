import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from '@phosphor-icons/react';
import { categoriesAPI, statsAPI } from '../../lib/api';
import { categoryIcon } from '../../lib/categoryIcons';
import { getImageUrl } from '../../lib/utils';

// Panneaux déroulants de la navigation (au survol), inspirés des grands sites B2B :
// une carte d'accroche avec chiffres clés, des vignettes photo et une colonne de liens.
let cache = { cats: null, stats: null };
const useMenuData = () => {
  const [data, setData] = useState(cache);
  useEffect(() => {
    if (cache.cats && cache.stats) return;
    const arr = (r) => { const d = r?.data; return Array.isArray(d) ? d : Array.isArray(d?.items) ? d.items : []; };
    Promise.all([
      cache.cats ? cache.cats : categoriesAPI.getAll().then(arr).catch(() => []),
      cache.stats ? cache.stats : statsAPI.getPublic().then((r) => r?.data || {}).catch(() => ({})),
    ]).then(([cats, stats]) => { cache = { cats, stats }; setData(cache); });
  }, []);
  return data;
};

const n = (v) => (typeof v === 'number' ? v.toLocaleString('fr-FR') : '—');

const Tile = ({ to, img, title, onNavigate }) => (
  <Link to={to} onClick={onNavigate} className="group relative overflow-hidden min-h-[220px] bg-primary">
    <img src={img} alt="" loading="lazy" className="absolute inset-0 w-full h-full object-cover transition-transform duration-500 group-hover:scale-105" />
    <span className="absolute inset-0 bg-gradient-to-t from-[#034168]/90 via-[#034168]/35 to-transparent" />
    <span className="absolute left-4 right-4 bottom-4 flex items-end justify-between gap-3">
      <span className="text-white font-heading font-bold text-base leading-snug">{title}</span>
      <span className="shrink-0 w-9 h-9 rounded-full bg-white text-primary flex items-center justify-center transition-transform group-hover:translate-x-0.5"><ArrowRight size={16} weight="bold" /></span>
    </span>
  </Link>
);

const Panel = ({ intro, tiles, side, onNavigate }) => (
  <div className="flex gap-5">
    <div className="flex-1 grid grid-cols-[1.3fr_repeat(3,1fr)] rounded-2xl overflow-hidden">
      <div className="bg-sky-100/80 p-6 flex flex-col">
        <h3 className="font-heading font-bold text-xl text-[#0b2a4a] leading-tight">{intro.title}</h3>
        {intro.stats && (
          <dl className="mt-5 grid grid-cols-3 gap-3">
            {intro.stats.map(([v, l]) => (
              <div key={l}><dt className="sr-only">{l}</dt><dd className="font-heading font-bold text-xl text-[#0b2a4a]">{v}</dd><dd className="text-xs text-slate-600 leading-tight mt-0.5">{l}</dd></div>
            ))}
          </dl>
        )}
        {intro.text && <p className="mt-3 text-sm text-slate-600">{intro.text}</p>}
        <Link to={intro.cta[1]} onClick={onNavigate} className="mt-auto self-start inline-flex items-center rounded-full bg-[#0b2a4a] hover:bg-primary text-white text-sm font-semibold px-5 py-2.5 transition-colors">{intro.cta[0]}</Link>
      </div>
      {tiles.map((t) => <Tile key={t.title} {...t} onNavigate={onNavigate} />)}
    </div>
    <div className="w-60 shrink-0 rounded-2xl bg-slate-100 p-5">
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
  const { cats, stats } = useMenuData();
  const s = stats || {};
  const list = cats || [];

  if (id === 'categories') {
    const withImg = list.filter((c) => c.image_url).slice(0, 3);
    return (
      <div className="flex gap-5">
        <ul className="w-64 shrink-0 rounded-2xl bg-slate-50 p-2 max-h-[320px] overflow-y-auto">
          {list.map((c) => { const Icon = categoryIcon(c.icon); return (
            <li key={c.id}>
              <Link to={`/products?category_id=${c.id}`} onClick={onNavigate} className="flex items-center gap-3 px-3 py-2 rounded-lg text-sm text-slate-700 hover:bg-white hover:text-accent">
                <Icon size={18} className="shrink-0 text-slate-500" /> <span className="truncate">{c.name}</span>
              </Link>
            </li>
          ); })}
        </ul>
        <div className="flex-1 grid grid-cols-3 rounded-2xl overflow-hidden">
          {withImg.map((c) => <Tile key={c.id} to={`/products?category_id=${c.id}`} img={getImageUrl(c.image_url)} title={c.name} onNavigate={onNavigate} />)}
        </div>
        <div className="w-60 shrink-0 rounded-2xl bg-slate-100 p-5 flex flex-col">
          <p className="font-heading font-bold text-base text-slate-900">{n(s.categories)} secteurs industriels</p>
          <p className="text-sm text-slate-600 mt-2">Du BTP à l’agroalimentaire, achetez en gros auprès de fournisseurs camerounais.</p>
          <Link to="/categories" onClick={onNavigate} className="mt-auto self-start inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline">Toutes les catégories <ArrowRight size={14} /></Link>
        </div>
      </div>
    );
  }

  const panels = {
    products: {
      intro: { title: 'Tout le catalogue industriel, prix de gros', stats: [[n(s.products), 'Produits'], [n(s.categories), 'Secteurs'], [n(s.suppliers), 'Fournisseurs']], cta: ['Voir les produits', '/products'] },
      tiles: [
        { to: '/products', img: '/cons-bg.webp', title: 'Matériaux et équipements' },
        { to: '/compare', img: '/hero-bg1.webp', title: 'Comparer des produits' },
        { to: '/rfq', img: '/pexels-photo-3862384.webp', title: 'Demander un devis' },
      ],
      side: { title: 'Accès rapides', links: [['Toutes les catégories', '/categories'], ['Offres du jour', '/promotions'], ['Comparateur', '/compare'], ['Demande de devis', '/rfq']] },
    },
    promotions: {
      intro: { title: 'Les meilleures offres du moment', text: 'Prix réduits pour une durée limitée, chez des fournisseurs vérifiés. Paiement Mobile Money bloqué jusqu’à la livraison.', cta: ['Voir les promotions', '/promotions'] },
      tiles: [
        { to: '/promotions', img: '/btp-bg.webp', title: 'Offres du jour' },
        { to: '/promotions', img: '/hero-bg1.webp', title: 'Achats en gros' },
        { to: '/rfq', img: '/hero-bg.webp', title: 'Négocier un prix' },
      ],
      side: { title: 'Bon à savoir', links: [['Toutes les promotions', '/promotions'], ['Produits les plus demandés', '/products'], ['Demander un devis', '/rfq']] },
    },
    suppliers: {
      intro: { title: 'Votre accès à des fournisseurs vérifiés', stats: [[n(s.suppliers), 'Fournisseurs vérifiés'], [n(s.categories), 'Secteurs couverts'], [n(s.orders_delivered), 'Commandes livrées']], cta: ['Aller découvrir', '/suppliers'] },
      tiles: [
        { to: '/suppliers', img: '/hero-bg.webp', title: 'Trouver un fournisseur' },
        { to: '/rfq', img: '/btp-bg.webp', title: 'Recevoir des offres' },
        { to: '/sell', img: '/cons-bg.webp', title: 'Devenir fournisseur' },
      ],
      side: { title: 'Autres accès', links: [['Annuaire des fournisseurs', '/suppliers'], ['Demande de devis', '/rfq'], ['Vendre sur AfriSupply', '/sell']] },
    },
  };
  const p = panels[id];
  return p ? <Panel {...p} onNavigate={onNavigate} /> : null;
};

export default MegaMenu;
