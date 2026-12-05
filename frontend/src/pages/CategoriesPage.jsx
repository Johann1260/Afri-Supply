import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { ArrowRight, Package, Users, SealCheck, ShieldCheck, Truck } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { categoriesAPI, productsAPI } from '../lib/api';
import { categoryIcon } from '../lib/categoryIcons';
import { useLocale } from '../context/LocaleContext';
import { useTr } from '../lib/tr';
import { thumb } from '../lib/utils';
import { toast } from 'sonner';
import { PageShell, PageBanner, Panel, RfqBanner } from '../components/design';

const SECTOR_IMAGES = ['/cons-bg.webp', '/bt-bg.webp', '/maintenance-bg.webp', '/hero-bg.webp'];

export default function CategoriesPage() {
  const { t, tf } = useLocale();
  const tr = useTr();
  const { isAuthenticated, isBuyer } = useAuth();
  const canBuy = !isAuthenticated || isBuyer;
  const [categories, setCategories] = useState([]);
  const [counts, setCounts] = useState({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const load = async () => {
      try {
        const catRes = await categoriesAPI.getAll();
        const cats = catRes.data || [];
        setCategories(cats);

        // Comptage exact par catégorie via l'endpoint dédié (pas de limite arbitraire)
        const countResults = await Promise.allSettled(
          cats.map((c) => productsAPI.getCount({ category_id: c.id, is_available: true }))
        );
        const countMap = {};
        cats.forEach((c, i) => {
          const r = countResults[i];
          countMap[c.id] = r.status === 'fulfilled' ? (r.value.data?.count ?? 0) : 0;
        });
        setCounts(countMap);
      } catch (e) {
        console.error(e);
        toast.error(t('common.error'));
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [t]);

  const total = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <Layout>
      <PageShell>
        <PageBanner
          crumbs={[[tr('Accueil', 'Home'), '/'], [t('nav.categories')]]}
          title={t('nav.categories')}
          sub={t('categories.subtitle')}
          aside={!loading && categories.length > 0 && (
            <div className="flex gap-2 sm:gap-3">
              {[[categories.length, tr('secteurs', 'sectors')], [total, tr('produits disponibles', 'products available')]].map(([v, l]) => (
                <div key={l} className="bg-white/80 border border-slate-200 rounded-xl px-4 py-2 text-center min-w-[6rem]">
                  <p className="font-heading font-black text-xl sm:text-2xl text-slate-900">{v}</p>
                  <p className="text-[11px] text-slate-500 leading-tight">{l}</p>
                </div>
              ))}
            </div>
          )}
        />

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {loading ? (
            <div className="mt-4 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {[...Array(6)].map((_, i) => (
                <div key={i} className="bg-white border border-slate-200 rounded-xl overflow-hidden animate-pulse">
                  <div className="aspect-[16/9] bg-slate-200" />
                  <div className="p-4 space-y-2"><div className="h-4 bg-slate-200 rounded w-1/2" /><div className="h-3 bg-slate-100 rounded w-3/4" /></div>
                </div>
              ))}
            </div>
          ) : categories.length === 0 ? (
            <Panel className="mt-4 text-center py-14 px-6">
              <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><Package size={22} /></span>
              <p className="text-slate-500">{t('categories.noneavailable')}</p>
            </Panel>
          ) : (
            <div className="mt-4 grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {categories.map((cat, i) => {
                const Icon = categoryIcon(cat.icon);
                const img = cat.image_url || SECTOR_IMAGES[i % SECTOR_IMAGES.length];
                const count = counts[cat.id] ?? 0;
                const name = tf(cat, 'name');
                const desc = tf(cat, 'description');
                return (
                  <article key={cat.id} className="group bg-white border border-slate-200 rounded-xl overflow-hidden hover:border-accent/50 hover:shadow-[0_12px_32px_-16px_rgba(3,65,104,0.35)] transition-all flex flex-col">
                    <Link to={`/products?category_id=${cat.id}`} className="relative block aspect-[16/9] overflow-hidden bg-slate-100" data-testid={`category-${cat.id}`}>
                      <img src={thumb(img, 700) || img} alt={name} loading="lazy" decoding="async"
                        className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500" />
                      <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-transparent" />
                      <span className="absolute top-3 left-3 w-10 h-10 rounded-xl bg-white/95 text-accent flex items-center justify-center shadow-sm">
                        <Icon size={22} weight="duotone" />
                      </span>
                      <span className="absolute bottom-3 left-4 right-4 text-white">
                        <span className="block font-heading font-bold text-lg leading-tight">{name}</span>
                        <span className="block text-xs text-white/80 mt-0.5">
                          {count > 0 ? `${count} ${tr(count > 1 ? 'produits' : 'produit', count > 1 ? 'products' : 'product')}` : t('cta.seeProducts')}
                        </span>
                      </span>
                    </Link>
                    <div className="p-4 flex flex-col gap-3 flex-1">
                      {desc && <p className="text-sm text-slate-500 line-clamp-2">{desc}</p>}
                      <div className="mt-auto flex gap-2">
                        <Link to={`/products?category_id=${cat.id}`}
                          className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full bg-slate-900 hover:bg-primary text-white text-sm font-semibold py-2 transition-colors">
                          {tr('Voir les produits', 'See products')} <ArrowRight size={15} />
                        </Link>
                        <Link to={`/suppliers?category=${cat.id}`}
                          className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full border border-slate-300 hover:border-slate-900 text-sm font-semibold text-slate-800 py-2 transition-colors">
                          <Users size={15} /> {tr('Fournisseurs', 'Suppliers')}
                        </Link>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}

          {/* Garanties */}
          <div className="mt-6 bg-white rounded-xl border border-slate-200 grid sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-slate-100">
            {[[SealCheck, tr('Fournisseurs vérifiés', 'Verified suppliers'), tr('Identité et entreprise contrôlées', 'Identity and business checked')],
              [ShieldCheck, tr('Paiement protégé', 'Protected payment'), tr('Le fournisseur est payé après la livraison', 'Supplier paid after delivery')],
              [Truck, tr('Livraison partout au Cameroun', 'Delivery across Cameroon'), tr('Prix livré affiché selon votre ville', 'Delivered price shown for your city')]].map(([Icon, t1, t2]) => (
              <div key={t1} className="flex items-center gap-3 p-4">
                <Icon size={28} weight="duotone" className="text-primary shrink-0" />
                <div><p className="text-sm font-semibold text-slate-900">{t1}</p><p className="text-xs text-slate-500">{t2}</p></div>
              </div>
            ))}
          </div>

          {/* Demande de devis : acheteurs et visiteurs seulement */}
          {canBuy && <div className="mt-8"><RfqBanner title={t('categories.cta.title')} /></div>}
        </div>
      </PageShell>
    </Layout>
  );
}
