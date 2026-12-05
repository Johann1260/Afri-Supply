import React from 'react';
import { MagnifyingGlass } from '@phosphor-icons/react';
import { MemoizedProductCard as ProductCard } from './ProductCard';
import { useLocale } from '../../context/LocaleContext';

// Colonnes par défaut : grille dense de l'accueil. Les pages avec filtres à gauche passent `cols`.
const DENSE = 'grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5';

export const ProductGrid = ({ products, loading, onFavoriteToggle, cols = DENSE, skeletons = 10, empty }) => {
  const { t } = useLocale();
  const grid = `grid ${cols} gap-3`;

  if (loading) {
    return (
      <div className={grid} aria-busy="true">
        {[...Array(skeletons)].map((_, i) => (
          <div key={i} className="bg-white border border-slate-200 rounded-lg overflow-hidden animate-pulse">
            <div className="aspect-square bg-slate-200" />
            <div className="p-3 space-y-2">
              <div className="h-3 bg-slate-200 rounded w-full" />
              <div className="h-3 bg-slate-200 rounded w-2/3" />
              <div className="h-5 bg-slate-200 rounded w-1/2 mt-3" />
              <div className="h-3 bg-slate-200 rounded w-1/3" />
            </div>
          </div>
        ))}
      </div>
    );
  }

  if (!products || products.length === 0) {
    return empty || (
      <div className="bg-white rounded-xl border border-slate-200 text-center py-14 px-6">
        <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><MagnifyingGlass size={22} /></span>
        <p className="text-slate-600">{t('common.noResults')}</p>
      </div>
    );
  }

  return (
    <div className={grid}>
      {products.map((product) => (
        <ProductCard key={product.id} product={product} onFavoriteToggle={onFavoriteToggle} />
      ))}
    </div>
  );
};

export default React.memo(ProductGrid);
