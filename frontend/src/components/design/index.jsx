import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { CaretRight, SealCheck, MapPin, Star, Package, ChatText } from '@phosphor-icons/react';
import { formatPrice, thumb, thumbSet } from '../../lib/utils';
import { useTr, useLoc } from '../../lib/tr';
import { startRfqDraft } from '../../lib/rfqDraft';

/* Éléments de mise en page communs, repris de la page d'accueil :
   titres de section, bandeau de page, cartes produit et fournisseur, demande de devis rapide. */

export const price = (p) => p.effective_price ?? p.promo_price ?? p.price;
export const firstImage = (p, w) => thumb(p.images?.[0], w) || '/hero-bg.webp';

const UNITS = [['UN', 'unit'], ['t', 't'], ['sac', 'bag'], ['kg', 'kg'], ['L', 'L'], ['m', 'm'], ['carton', 'carton'], ['pièce', 'piece'], ['palette', 'pallet']];
const CITIES = ['Douala', 'Yaoundé', 'Bafoussam', 'Garoua', 'Bamenda', 'Kribi', 'Limbé', 'Ngaoundéré', 'Bertoua', 'Maroua'];

/** Fond de page gris clair, comme l'accueil : les blocs blancs s'en détachent. */
export const PageShell = ({ children, className = '' }) => (
  <div className={`bg-slate-100/70 pb-12 min-h-[60vh] ${className}`}>{children}</div>
);

/** Titre de section avec lien « Tout voir ». */
export function SectionTitle({ title, sub, to, label }) {
  const tr = useTr();
  return (
    <div className="flex items-end justify-between gap-3 mb-4">
      <div className="min-w-0">
        <h2 className="font-heading font-bold text-xl sm:text-2xl text-slate-900">{title}</h2>
        {sub && <p className="text-sm text-slate-500 mt-0.5">{sub}</p>}
      </div>
      {to && <Link to={to} className="text-sm font-medium text-primary hover:text-accent flex items-center gap-1 shrink-0">{label || tr('Tout voir', 'See all')} <CaretRight size={14} /></Link>}
    </div>
  );
}

/** Fil d'Ariane discret. items = [[label, to?], ...] */
export function Crumbs({ items, light = false }) {
  const tr = useTr();
  return (
    <nav aria-label={tr("Fil d'Ariane", 'Breadcrumb')} className={`flex flex-wrap items-center gap-1 text-xs sm:text-sm min-w-0 ${light ? 'text-white/75' : 'text-slate-500'}`}>
      {items.map(([label, to], i) => (
        <React.Fragment key={i}>
          {i > 0 && <CaretRight size={11} className={light ? 'text-white/50' : 'text-slate-300'} />}
          {to ? <Link to={to} className={light ? 'hover:text-white' : 'hover:text-accent'}>{label}</Link>
            : <span className={`truncate max-w-[18rem] ${light ? 'text-white' : 'text-slate-800'}`}>{label}</span>}
        </React.Fragment>
      ))}
    </nav>
  );
}

/** Bandeau de haut de page : dégradé doux de l'accueil, fil d'Ariane, titre, sous-titre et zone libre. */
export function PageBanner({ crumbs, title, sub, children, aside }) {
  return (
    <div className="bg-gradient-to-br from-orange-50 via-white to-rose-50 border-b border-slate-200/70">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 sm:py-7">
        {crumbs && <Crumbs items={crumbs} />}
        <div className="mt-2 flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
          <div className="min-w-0">
            <h1 className="font-heading font-black text-2xl sm:text-3xl text-slate-900 leading-tight">{title}</h1>
            {sub && <p className="text-sm sm:text-base text-slate-500 mt-1">{sub}</p>}
          </div>
          {aside}
        </div>
        {children}
      </div>
    </div>
  );
}

/** Carte produit compacte (grilles denses de l'accueil). */
export function CompactProduct({ p }) {
  const { tr, L, u } = useLoc();
  const unit = u(p.unit || 'unité');
  const promo = p.on_promo && p.promo_price && p.promo_price < p.price;
  const off = promo ? Math.round((1 - p.promo_price / p.price) * 100) : 0;
  return (
    <Link to={`/products/${p.id}`} className="group bg-white rounded-lg border border-slate-200 hover:border-accent/50 hover:shadow-md transition overflow-hidden flex flex-col">
      <div className="relative aspect-square bg-slate-100 overflow-hidden">
        <img src={firstImage(p, 400)} srcSet={thumbSet(p.images?.[0])} sizes="(min-width: 1024px) 220px, (min-width: 640px) 30vw, 45vw"
          alt={L(p)} width={400} height={400} loading="lazy" decoding="async"
          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300" />
        {promo && <span className="absolute top-2 left-2 bg-accent text-white text-[11px] font-bold px-1.5 py-0.5 rounded">-{off}%</span>}
      </div>
      <div className="p-2.5 flex flex-col gap-1 flex-1">
        <p className="text-[13px] text-slate-800 leading-snug line-clamp-2 min-h-[2.4em]">{L(p)}</p>
        <p className="text-base font-bold text-slate-900">
          {formatPrice(price(p))}
          <span className="text-[11px] font-normal text-slate-500"> /{unit}</span>
        </p>
        {promo && <p className="text-[11px] text-slate-500 line-through -mt-1">{formatPrice(p.price)}</p>}
        <p className="text-[11px] text-slate-500">Min. {p.min_order_quantity || 1} {u(p.unit || 'unité', p.min_order_quantity || 1)}</p>
        <p className="mt-auto pt-1 flex items-center gap-1 text-[11px] text-sky-700">
          <SealCheck size={13} weight="fill" /> {tr('Fournisseur vérifié', 'Verified supplier')}
        </p>
      </div>
    </Link>
  );
}

/** Grille dense de cartes, mêmes colonnes que l'accueil. */
export const denseGrid = 'grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3';

export const initialsOf = (name) => (name || '?').replace(/[^A-Za-zÀ-ÿ0-9 ]/g, ' ').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();

/** Pastille d'initiales du fournisseur. */
export const SupplierAvatar = ({ name, size = 'w-12 h-12 text-base' }) => (
  <span className={`shrink-0 ${size} rounded-xl bg-gradient-to-br from-primary to-[#0b5d8f] text-white font-heading font-bold flex items-center justify-center shadow-sm`}>{initialsOf(name)}</span>
);

/** Carte fournisseur : identité, chiffres de confiance, aperçu de ses produits, actions. */
export function SupplierCard({ s, products = [] }) {
  const { tr, L } = useLoc();
  const name = s.company_name || s.full_name || tr('Fournisseur', 'Supplier');
  const count = s.product_count ?? s.products_count ?? 0;
  const year = s.created_at ? new Date(s.created_at).getFullYear() : null;
  const shown = products.slice(0, 3);
  return (
    <article className="group bg-white rounded-2xl border border-slate-200 hover:border-slate-300 hover:shadow-[0_12px_32px_-16px_rgba(3,65,104,0.35)] transition-all overflow-hidden">
      <div className="p-5 flex items-start gap-4">
        <SupplierAvatar name={name} />
        <div className="min-w-0 flex-1">
          <Link to={`/suppliers/${s.id}`} className="block font-heading font-bold text-[17px] text-slate-900 hover:text-accent truncate">{name}</Link>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1 rounded-full bg-sky-50 text-sky-700 font-semibold px-2 py-0.5"><SealCheck size={13} weight="fill" /> {tr('Vérifié', 'Verified')}</span>
            <span className="inline-flex items-center gap-1 text-slate-500"><MapPin size={13} />{s.city || tr('Cameroun', 'Cameroon')}</span>
            {year && <span className="text-slate-500">{tr(`Sur AfriSupply depuis ${year}`, `On AfriSupply since ${year}`)}</span>}
          </div>
        </div>
        <span className="shrink-0 hidden sm:inline-flex items-center gap-1 rounded-lg bg-amber-50 text-amber-700 text-sm font-bold px-2.5 py-1">
          <Star size={14} weight="fill" className="text-amber-400" />{s.rating ? Number(s.rating).toFixed(1) : '—'}
          <span className="text-[11px] font-normal text-amber-700/70">({s.rating_count || 0})</span>
        </span>
      </div>

      <dl className="mx-5 grid grid-cols-3 divide-x divide-slate-100 rounded-xl bg-slate-50 py-2.5 text-center">
        <div><dd className="font-heading font-bold text-slate-900">{count}</dd><dt className="text-[11px] text-slate-500">{tr('produits', 'products')}</dt></div>
        <div><dd className="font-heading font-bold text-slate-900">{s.orders_completed ?? 0}</dd><dt className="text-[11px] text-slate-500">{tr('commandes livrées', 'orders delivered')}</dt></div>
        <div><dd className="font-heading font-bold text-slate-900">{s.rating_count || 0}</dd><dt className="text-[11px] text-slate-500">{tr('avis clients', 'reviews')}</dt></div>
      </dl>

      <div className="p-5 pt-4 grid grid-cols-3 gap-2.5">
        {shown.map((p) => (
          <Link key={p.id} to={`/products/${p.id}`} className="block min-w-0">
            <span className="block aspect-square rounded-lg overflow-hidden bg-slate-100">
              <img src={firstImage(p, 300)} alt={L(p)} width={300} height={300} loading="lazy" decoding="async" className="w-full h-full object-cover hover:scale-105 transition-transform duration-300" />
            </span>
            <span className="mt-1.5 block text-xs font-bold text-slate-900 truncate">{formatPrice(price(p))}</span>
            <span className="block text-[11px] text-slate-500 truncate">{L(p)}</span>
          </Link>
        ))}
        {Array.from({ length: Math.max(0, 3 - shown.length) }).map((_, i) => (
          <Link key={`e${i}`} to={`/suppliers/${s.id}`} className="aspect-square rounded-lg border border-dashed border-slate-200 bg-slate-50 flex flex-col items-center justify-center gap-1 text-[11px] text-slate-400 hover:text-accent hover:border-accent/40">
            <Package size={20} /> {tr('Voir le catalogue', 'See catalogue')}
          </Link>
        ))}
      </div>

      <div className="px-5 pb-5 flex gap-2">
        <Link to={`/suppliers/${s.id}`} className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full border border-slate-300 hover:border-slate-900 text-sm font-semibold text-slate-800 py-2 transition-colors">
          <span className="sm:hidden">{tr('Profil', 'Profile')}</span><span className="hidden sm:inline">{tr('Voir le fournisseur', 'View supplier')}</span>
        </Link>
        <Link to="/rfq" className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full bg-accent hover:bg-accent-hover text-white text-sm font-semibold py-2 transition-colors">
          <ChatText size={16} /> <span className="sm:hidden">{tr('Devis', 'Quote')}</span><span className="hidden sm:inline">{tr('Demander un devis', 'Request a quote')}</span>
        </Link>
      </div>
    </article>
  );
}

/** Formulaire de demande de devis en trois champs ; le brouillon est repris sur /rfq. */
export function QuickRfq({ compact = false, initialProduct = '' }) {
  const tr = useTr();
  const navigate = useNavigate();
  const [f, setF] = useState({ product: initialProduct, qty: '', unit: 'UN', city: 'Douala' });
  const [tried, setTried] = useState(false);
  const ok = f.product.trim().length >= 2 && Number(f.qty) > 0;
  const go = (e) => {
    e.preventDefault();
    if (!ok) { setTried(true); return; }
    const title = f.product.trim();
    startRfqDraft(title, { city: f.city, item: { title, quantity: String(parseInt(f.qty, 10)), unit: f.unit } });
    navigate('/rfq?draft=1');
  };
  const input = 'w-full h-10 rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-accent/40 focus:border-accent';
  return (
    <form onSubmit={go} className="space-y-2.5">
      <input className={input} placeholder={tr('Quel produit cherchez-vous ?', 'What product are you looking for?')} value={f.product}
        onChange={(e) => setF({ ...f, product: e.target.value })} aria-label={tr('Produit recherché', 'Product wanted')} />
      <div className="flex gap-2">
        <input className={input} type="number" min="1" inputMode="numeric" placeholder={tr('Quantité', 'Quantity')} value={f.qty}
          onChange={(e) => setF({ ...f, qty: e.target.value })} aria-label={tr('Quantité', 'Quantity')} />
        <select className={input + ' max-w-[45%]'} value={f.unit} onChange={(e) => setF({ ...f, unit: e.target.value })} aria-label={tr('Unité', 'Unit')}>
          {UNITS.map(([v, en]) => <option key={v} value={v}>{tr(v, en)}</option>)}
        </select>
      </div>
      {!compact && (
        <select className={input} value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} aria-label={tr('Ville de livraison', 'Delivery city')}>
          {CITIES.map((c) => <option key={c} value={c}>{tr(`Livraison à ${c}`, `Delivery to ${c}`)}</option>)}
        </select>
      )}
      {tried && !ok && <p className="text-[11px] text-red-600">{tr('Indiquez le produit et la quantité.', 'Enter the product and quantity.')}</p>}
      <button type="submit"
        className="w-full h-11 rounded-md bg-accent hover:bg-accent-hover text-white font-semibold text-sm transition-colors">
        {tr('Demander des devis', 'Request quotes')}
      </button>
      <p className="text-[11px] text-slate-500 text-center">{tr('Gratuit · sans inscription pour commencer', 'Free · no sign-up to start')}</p>
    </form>
  );
}

/** Grand bandeau bleu « Vous ne trouvez pas votre produit ? » avec le formulaire rapide. */
export function RfqBanner({ title, initialProduct = '' }) {
  const tr = useTr();
  return (
    <section className="rounded-xl overflow-hidden bg-primary text-white grid lg:grid-cols-[1fr_22rem]">
      <div className="p-6 sm:p-8">
        <p className="text-accent-light text-xs font-semibold uppercase tracking-wider">{tr('Demande de devis', 'Request for quotation')}</p>
        <h2 className="font-heading font-black text-2xl sm:text-3xl mt-1">{title || tr('Vous ne trouvez pas votre produit ?', 'Can’t find your product?')}</h2>
        <p className="text-white/80 mt-2 max-w-xl">{tr('Décrivez votre besoin en une minute. Les fournisseurs vérifiés vous envoient leurs prix et délais, vous comparez et vous commandez en toute sécurité.', 'Describe your need in a minute. Verified suppliers send their prices and lead times; you compare and order safely.')}</p>
        <ol className="mt-5 grid sm:grid-cols-3 gap-4">
          {[['1', tr('Décrivez', 'Describe'), tr('Produit, quantité, ville', 'Product, quantity, city')], ['2', tr('Recevez', 'Receive'), tr('Plusieurs offres comparables', 'Several comparable offers')], ['3', tr('Commandez', 'Order'), tr('Paiement bloqué jusqu’à la livraison', 'Payment held until delivery')]].map(([n, t, s]) => (
            <li key={n} className="flex gap-3">
              <span className="w-8 h-8 shrink-0 rounded-full bg-accent text-white font-bold flex items-center justify-center">{n}</span>
              <span><span className="block font-semibold">{t}</span><span className="block text-sm text-white/70">{s}</span></span>
            </li>
          ))}
        </ol>
      </div>
      <div className="bg-white text-slate-900 p-5 sm:p-6 lg:m-4 lg:rounded-xl">
        <p className="font-bold mb-3">{tr('Commencez maintenant', 'Start now')}</p>
        <QuickRfq initialProduct={initialProduct} />
      </div>
    </section>
  );
}

/** Tuile photo avec dégradé et titre (secteurs, catégories). */
export function PhotoTile({ to, img, title, sub, className = 'aspect-[4/3]' }) {
  return (
    <Link to={to} className={`group relative ${className} rounded-xl overflow-hidden bg-slate-200 block`}>
      {img && <img src={thumb(img, 600)} alt="" width={600} height={400} loading="lazy" decoding="async" className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300" />}
      <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-transparent" />
      <span className="absolute bottom-3 left-3 right-3 text-white">
        <span className="block font-semibold text-sm sm:text-base leading-tight">{title}</span>
        {sub && <span className="block text-[11px] sm:text-xs text-white/80 mt-0.5">{sub}</span>}
      </span>
    </Link>
  );
}

/** Bloc blanc arrondi, l'unité de base des pages. */
export const Panel = ({ as: Tag = 'section', className = '', children, ...rest }) => (
  <Tag className={`bg-white rounded-xl border border-slate-200 ${className}`} {...rest}>{children}</Tag>
);

/** Étapes du parcours d'achat : panier, livraison et paiement, confirmation. */
export function CheckoutSteps({ step = 1, labels: given }) {
  const tr = useTr();
  const labels = given || [tr('Panier', 'Cart'), tr('Livraison et paiement', 'Delivery & payment'), tr('Confirmation', 'Confirmation')];
  return (
    <ol className="mt-4 flex items-center gap-2 sm:gap-3 text-xs sm:text-sm" aria-label={tr('Étapes de la commande', 'Order steps')}>
      {labels.map((l, i) => {
        const n = i + 1; const done = n < step; const on = n === step;
        return (
          <React.Fragment key={l}>
            {i > 0 && <span className={`h-px flex-1 max-w-16 ${done || on ? 'bg-accent' : 'bg-slate-300'}`} />}
            <li className={`flex items-center gap-1.5 shrink-0 ${on ? 'text-slate-900 font-semibold' : done ? 'text-accent' : 'text-slate-400'}`} aria-current={on ? 'step' : undefined}>
              <span className={`w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-bold ${on ? 'bg-accent text-white' : done ? 'bg-accent/15 text-accent' : 'bg-slate-200 text-slate-500'}`}>{done ? '✓' : n}</span>
              <span className={on ? '' : 'hidden sm:inline'}>{l}</span>
            </li>
          </React.Fragment>
        );
      })}
    </ol>
  );
}
