import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Heart, ShoppingCart, Star, Scales } from '@phosphor-icons/react';
import { useCompare, toggleCompare, COMPARE_MAX } from '../../lib/compare';
import { formatPrice, getImageUrl } from '../../lib/utils';
import { useCart } from '../../context/CartContext';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import { favoritesAPI } from '../../lib/api';
import { registerFavoritesCacheReset } from '../../context/AuthContext';
import { toast } from 'sonner';
import { Button } from '../ui/button';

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
  const navigate = useNavigate();
  const { addToCart, loading: cartLoading } = useCart();
  const { isAuthenticated, isBuyer } = useAuth();
  const canBuy = !isAuthenticated || isBuyer;
  const { t, tf, localizeAnon } = useLocale();

  const [isFavorite, setIsFavorite] = useState(false);
  const compared = useCompare().includes(product.id);
  const onCompare = (e) => {
    e.preventDefault(); e.stopPropagation();
    if (!toggleCompare(product.id)) toast.error(`${COMPARE_MAX} produits au maximum dans le comparateur`);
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
      toast.error(t('products.addToCart') + ' — connexion requise');
      return;
    }

    setIsAddingToCart(true);
    try {
      await addToCart(product.id, product.min_order_quantity || 1);
      toast.success('Produit ajouté au panier');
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
        toast.success('Retiré des favoris');
      } else {
        await favoritesAPI.add(product.id);
        toast.success('Ajouté aux favoris');
      }
      // Invalider le cache pour la prochaine lecture
      invalidateFavoritesCache();
      onFavoriteToggle?.();
    } catch (error) {
      setIsFavorite(!newState); // rollback
      toast.error('Erreur');
    }
  };

  return (
    <Link
      to={`/products/${product.id}`}
      className="card-product group h-full flex flex-col bg-white border border-slate-200 rounded-xl overflow-hidden hover:shadow-lg transition-all duration-300"
      data-testid={`product-card-${product.id}`}
    >
      {/* Image */}
      <div className="relative aspect-square overflow-hidden bg-slate-100 flex-shrink-0">
        {product.images?.[0] ? (
          <img
            src={getImageUrl(product.images[0], 400)}
            alt={product.name}
            loading="lazy" decoding="async"
            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-slate-400">
            <ShoppingCart className="w-12 h-12" />
          </div>
        )}

        {/* Favorite button */}
        {canBuy && <button
          onClick={handleToggleFavorite}
          className={`absolute top-3 right-3 p-2 rounded-full bg-white/90 backdrop-blur-sm transition-all ${
            isFavorite ? 'text-red-500' : 'text-slate-600 hover:text-red-500'
          }`}
        >
          <Heart className="w-5 h-5" weight={isFavorite ? 'fill' : 'regular'} />
        </button>}

        <button type="button" onClick={onCompare} data-testid={`compare-${product.id}`}
          className={`absolute bottom-3 right-3 flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium backdrop-blur-sm ${
            compared ? 'bg-slate-900 text-white' : 'bg-white/90 text-slate-700 hover:bg-white'}`}>
          <Scales className="w-3.5 h-3.5" />{compared ? '✓' : ''} Comparer
        </button>

        {onPromo && (
          <div className="absolute bottom-3 left-3 px-2 py-0.5 bg-red-600 text-white text-xs font-bold rounded">
            −{Math.round((1 - product.effective_price / product.price) * 100)} %
          </div>
        )}

        {!product.is_available && (
          <div className="absolute top-3 left-3 px-3 py-1 bg-red-500 text-white text-xs font-bold rounded">
            Rupture
          </div>
        )}
      </div>

      {/* Content */}
      <div className="p-5 flex flex-col flex-grow">
        {product.category_name && (
          <p className="text-xs uppercase tracking-widest text-accent mb-1">
            {product.category_name}
          </p>
        )}

        <h3 className="font-heading font-semibold text-slate-900 mb-2 line-clamp-2 leading-tight flex-grow">
          {tf(product, 'name')}
        </h3>

        {product.supplier_company && (
          <p className="text-sm text-slate-500 mb-4 line-clamp-1">{localizeAnon(product.supplier_company)}</p>
        )}

        {product.rating > 0 && (
          <div className="flex items-center gap-1 mb-4">
            <Star className="w-4 h-4 text-yellow-500" weight="fill" />
            <span className="text-sm font-medium">{product.rating.toFixed(1)}</span>
            <span className="text-xs text-slate-400">({product.review_count})</span>
          </div>
        )}

        {/* Price & Buttons */}
        <div className="mt-auto pt-4 border-t border-slate-100">
          <div className="flex items-end justify-between gap-3">
            <div className="min-w-0 flex-1">
              <p className="font-heading font-bold text-xl text-primary leading-tight">
                {formatPrice(onPromo ? product.effective_price : product.price)}
              </p>
              {onPromo && <p className="text-xs text-slate-400 line-through">{formatPrice(product.price)}</p>}
              <p className="text-xs text-slate-500 truncate">
                {t('products.minOrder')} {product.min_order_quantity} {product.unit}
              </p>
              {product.delivery_city && (product.delivers_to_city ? (
                <p className="text-xs text-emerald-700 mt-0.5" title={`${formatPrice(product.delivered_total_moq)} livrés pour ${product.min_order_quantity} ${product.unit}, frais ${formatPrice(product.delivery_fee)}`}>
                  {formatPrice(product.delivered_unit_price)} livré à {product.delivery_city}{product.delivery_lead_days != null ? ` · ${product.delivery_lead_days} j` : ''}
                </p>
              ) : (
                <p className="text-xs text-slate-400 mt-0.5">Ne livre pas {product.delivery_city}</p>
              ))}
            </div>

            {canBuy && <Button
              size="sm"
              onClick={handleAddToCart}
              disabled={!product.is_available || isAddingToCart || cartLoading}
              aria-label={t('products.addToCart')}
              className="bg-accent hover:bg-accent-hover h-10 w-10 p-0 shrink-0 rounded-lg"
            >
              <ShoppingCart className="w-4 h-4" />
            </Button>}
          </div>
        </div>
      </div>
    </Link>
  );
};

export const MemoizedProductCard = React.memo(ProductCard);