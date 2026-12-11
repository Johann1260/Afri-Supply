import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Heart, ShoppingCart, Star, Scales, SealCheck } from '@phosphor-icons/react';
import { useCompare, toggleCompare, COMPARE_MAX } from '../../lib/compare';
import { formatPrice, getImageUrl, thumbSet } from '../../lib/utils';
import { useCart } from '../../context/CartContext';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { favoritesAPI } from '../../lib/api';
import { registerFavoritesCacheReset } from '../../context/AuthContext';
import { toast } from 'sonner';
import { useTr, unitLabel } from '../../lib/tr';

let _favoritesCache = null;
let _favoritesLoading = false;
let _favoritesCallbacks = [];

// Expose reset to AuthContext
registerFavoritesCacheReset(() => { _favoritesCache = null; });

const loadFavoritesOnce = (callback) => {
  if (_favoritesCache !== null) {
    callback(_favoritesCache);
    return;
  }
  _favoritesCallbacks.push(callback);
  if (_favoritesLoading) return;

  _favoritesLoading = true;
  favoritesAPI
    .getAll()
    .then((res) => {
      _favoritesCache = new Set((res.data || []).map((p) => p.id));
      _favoritesCallbacks.forEach((cb) => cb(_favoritesCache));
      _favoritesCallbacks = [];
    })
    .catch(() => {
      _favoritesCache = new Set();
      _favoritesCallbacks.forEach((cb) => cb(_favoritesCache));
      _favoritesCallbacks = [];
    })
    .finally(() => {
      _favoritesLoading = false;
    });
};

// Invalider le cache quand on ajoute/supprime un favori
const invalidateFavoritesCache = () => {
  _favoritesCache = null;
};

export const ProductCard = ({ product, onFavoriteToggle }) => {
  const tr = useTr();
  const navigate = useNavigate();
  const { addToCart, loading: cartLoading } = useCart();
  const { isAuthenticated, isBuyer } = useAuth();
  const canBuy = !isAuthenticated || isBuyer;
  const { t, tf, localizeAnon } = useLocale();

  const [isFavorite, setIsFavorite] = useState(false);
  const compared = useCompare().includes(product.id);
  const onCompare = (e) => {
    e.preventDefault(); e.stopPropagation();
    if (!toggleCompare(product.id)) toast.error(tr(`${COMPARE_MAX} produits au maximum dans le comparateur`, `${COMPARE_MAX} products at most in the comparison`));
  };
  const onPromo = product.on_promo && product.effective_price != null && Number(product.effective_price) < Number(product.price);
  const [isAddingToCart, setIsAddingToCart] = useState(false);

  // P2-10: charger l'état favori initial depuis l'API (via cache partagé)
  useEffect(() => {
    if (!isAuthenticated) return;
    let mounted = true;
    loadFavoritesOnce((favSet) => {
      if (mounted) setIsFavorite(favSet.has(product.id));
    });
    return () => { mounted = false; };
  }, [isAuthenticated, product.id]);

  const handleAddToCart = async (e) => {
    e.preventDefault();
    e.stopPropagation();

    if (!isAuthenticated) {
      toast.error(t('products.addToCart') + tr(' — connexion requise', ' — sign-in required'));
      return;
    }

    setIsAddingToCart(true);
    try {
      await addToCart(product.id, product.min_order_quantity || 1);
      toast.success(tr('Produit ajouté au panier', 'Added to cart'));
    } catch (error) {
      toast.error(t('common.error'));
    } finally {
      setIsAddingToCart(false);
    }
  };

  const handleToggleFavorite = async (e) => {
    e.preventDefault();
    e.stopPropagation();

    if (!isAuthenticated) {
      toast.error(t('nav.login'));
      return;
    }

    const newState = !isFavorite;
    setIsFavorite(newState); // optimiste

    try {
      if (isFavorite) {
        await favoritesAPI.remove(product.id);
        toast.success(tr('Retiré des favoris', 'Removed from favourites'));
      } else {
        await favoritesAPI.add(product.id);
        toast.success(tr('Ajouté aux favoris', 'Added to favourites'));
      }
      // Invalider le cache pour la prochaine lecture
      invalidateFavoritesCache();
      onFavoriteToggle?.();
    } catch (error) {
      setIsFavorite(!newState); // rollback
      toast.error(tr('Erreur', 'Error'));
    }
  };

  const { locale } = useLocale();
  const unit = unitLabel(product.unit || 'unité', locale);
  const units = unitLabel(product.unit || 'unité', locale, product.min_order_quantity || 1);
  return (
    <Link
      to={`/products/${product.id}`}
      className="card-product group h-full flex flex-col bg-white border border-slate-200 rounded-lg overflow-hidden hover:border-accent/50 hover:shadow-md transition"
      data-testid={`product-card-${product.id}`}
    >
      {/* Photo */}
      <div className="relative aspect-square overflow-hidden bg-slate-100 flex-shrink-0">
        {product.images?.[0] ? (
          <img
            src={getImageUrl(product.images[0], 400)}
            srcSet={thumbSet(product.images[0])} sizes="(min-width: 1024px) 280px, (min-width: 640px) 30vw, 45vw"
            alt={tf(product, 'name')}
            width={400} height={400} loading="lazy" decoding="async"
            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-slate-300">
            <ShoppingCart className="w-10 h-10" />
          </div>
        )}

        {onPromo && (
          <span className="absolute top-2 left-2 bg-accent text-white text-[11px] font-bold px-1.5 py-0.5 rounded">
            -{Math.round((1 - product.effective_price / product.price) * 100)}%
          </span>
        )}
        {!product.is_available && (
          <span className="absolute top-2 left-2 bg-slate-900/80 text-white text-[11px] font-bold px-1.5 py-0.5 rounded" style={onPromo ? { top: '2rem' } : undefined}>
            {tr('Rupture', 'Out of stock')}
          </span>
        )}

        {canBuy && <button
          type="button"
          onClick={handleToggleFavorite}
          aria-label={isFavorite ? tr('Retirer des favoris', 'Remove from favourites') : tr('Ajouter aux favoris', 'Add to favourites')}
          className={`absolute top-2 right-2 w-8 h-8 flex items-center justify-center rounded-full bg-white/90 shadow-sm backdrop-blur-sm transition ${
            isFavorite ? 'text-red-500' : 'text-slate-500 hover:text-red-500 lg:opacity-0 lg:group-hover:opacity-100 focus:opacity-100'
          }`}
        >
          <Heart className="w-4 h-4" weight={isFavorite ? 'fill' : 'regular'} />
        </button>}

        <button type="button" onClick={onCompare} data-testid={`compare-${product.id}`}
          className={`absolute bottom-2 right-2 flex items-center gap-1 px-2 py-1 rounded-full text-[11px] font-medium shadow-sm backdrop-blur-sm transition ${
            compared ? 'bg-slate-900 text-white' : 'bg-white/90 text-slate-700 hover:bg-white lg:opacity-0 lg:group-hover:opacity-100 focus:opacity-100'}`}>
          <Scales className="w-3.5 h-3.5" />{compared ? '✓ ' : ''}{tr('Comparer', 'Compare')}
        </button>
      </div>

      {/* Contenu */}
      <div className="p-2.5 sm:p-3 flex flex-col gap-1 flex-grow">
        <h3 className="text-[13px] sm:text-sm text-slate-800 leading-snug line-clamp-2 min-h-[2.5em] group-hover:text-accent transition-colors">
          {tf(product, 'name')}
        </h3>

        <div className="flex items-end justify-between gap-2">
          <div className="min-w-0">
            <p className="text-base sm:text-[17px] font-bold text-slate-900 leading-tight">
              {formatPrice(onPromo ? product.effective_price : product.price)}
              <span className="text-[11px] font-normal text-slate-500"> /{unit}</span>
            </p>
            {onPromo && <p className="text-[11px] text-slate-500 line-through">{formatPrice(product.price)}</p>}
          </div>
          {canBuy && <button
            type="button"
            onClick={handleAddToCart}
            disabled={!product.is_available || isAddingToCart || cartLoading}
            aria-label={t('products.addToCart')}
            className="shrink-0 w-8 h-8 rounded-full bg-accent/10 text-accent hover:bg-accent hover:text-white hidden sm:flex items-center justify-center transition-colors disabled:opacity-40 disabled:pointer-events-none"
          >
            <ShoppingCart className="w-4 h-4" weight="bold" />
          </button>}
        </div>

        <p className="text-[11px] text-slate-500 truncate">Min. {product.min_order_quantity || 1} {units}</p>
        {product.delivery_city && (product.delivers_to_city ? (
          <p className="text-[11px] text-emerald-700 truncate" title={tr(`${formatPrice(product.delivered_total_moq)} livrés pour ${product.min_order_quantity} ${units}, frais ${formatPrice(product.delivery_fee)}`, `${formatPrice(product.delivered_total_moq)} delivered for ${product.min_order_quantity} ${units}, fee ${formatPrice(product.delivery_fee)}`)}>
            {formatPrice(product.delivered_unit_price)} {tr('livré à', 'delivered to')} {product.delivery_city}{product.delivery_lead_days != null ? ` · ${product.delivery_lead_days} ${tr('j', 'd')}` : ''}
          </p>
        ) : (
          <p className="text-[11px] text-slate-400 truncate">{tr(`Ne livre pas ${product.delivery_city}`, `No delivery to ${product.delivery_city}`)}</p>
        ))}

        <div className="mt-auto pt-1.5 flex items-center justify-between gap-2 text-[11px]">
          <span className="flex items-center gap-1 text-sky-700 min-w-0">
            <SealCheck size={13} weight="fill" className="shrink-0" />
            <span className="truncate">{product.supplier_company ? localizeAnon(product.supplier_company) : tr('Fournisseur vérifié', 'Verified supplier')}</span>
          </span>
          {product.rating > 0 && (
            <span className="shrink-0 flex items-center gap-0.5 text-slate-600">
              <Star className="w-3 h-3 text-amber-400" weight="fill" />{product.rating.toFixed(1)}
            </span>
          )}
        </div>
      </div>
    </Link>
  );
};

export const MemoizedProductCard = React.memo(ProductCard);