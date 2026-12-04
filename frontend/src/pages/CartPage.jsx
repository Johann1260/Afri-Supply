import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Trash, Plus, Minus, ShoppingCart, ArrowRight, Clock, Truck, MapPin } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { useCart } from '../context/CartContext';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { formatPrice, getImageUrl } from '../lib/utils';
import { toast } from 'sonner';
import { cartAPI } from '../lib/api';
import { useDeliveryCity } from '../lib/deliveryCity';

const hoursLeft = (iso) => Math.max(1, Math.round((new Date(iso).getTime() - Date.now()) / 3600000));

const CartPage = () => {
  const navigate = useNavigate();
  const { cart, updateQuantity, removeFromCart, loading } = useCart();
  const { isAuthenticated } = useAuth();
  const { t, localizeAnon } = useLocale();
  const [city, setCity] = useDeliveryCity();
  // Vue regroupée par fournisseur (B3.1) : HT, TVA et frais de livraison pour la ville choisie
  const [view, setView] = useState(null);
  useEffect(() => {
    if (!isAuthenticated || cart.items.length === 0) { setView(null); return; }
    cartAPI.get(city).then((r) => setView(r.data)).catch(() => setView(null));
  }, [isAuthenticated, cart, city]);
  const groups = view?.groups?.length ? view.groups
    : [{ supplier_id: 'all', supplier_name: '', items: cart.items.map((i) => i.product_id), subtotal: cart.total }];
  const itemsById = Object.fromEntries((view?.items || cart.items).map((i) => [i.product_id, i]));
  const undeliverable = groups.filter((g) => g.delivers === false);
  const grandTotal = (view?.total ?? cart.total) + (view?.delivery_total || 0);

  const handleQuantityChange = async (productId, newQuantity) => {
    try {
      await updateQuantity(productId, newQuantity);
    } catch {
      toast.error(t('cart.update.err'));
    }
  };

  const handleRemove = async (productId) => {
    try {
      await removeFromCart(productId);
      toast.success(t('cart.remove.ok'));
    } catch {
      toast.error(t('cart.remove.err'));
    }
  };

  const handleCheckout = () => {
    if (!isAuthenticated) {
      toast.error(t('cart.login.required'));
      navigate('/login');
      return;
    }
    navigate('/checkout');
  };

  return (
    <Layout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <h1 className="section-heading mb-8">{t('cart.title')}</h1>

        {cart.items.length === 0 ? (
          <div className="text-center py-16">
            <ShoppingCart className="w-16 h-16 mx-auto text-slate-300 mb-4" />
            <h2 className="font-heading font-bold text-xl text-slate-900 mb-2">
              {t('cart.empty')}
            </h2>
            <p className="text-slate-500 mb-6">{t('cart.empty.sub')}</p>
            <Link to="/products">
              <Button className="bg-accent hover:bg-accent-hover" data-testid="continue-shopping">
                {t('cart.empty.cta')}
                <ArrowRight className="w-4 h-4 ml-2" />
              </Button>
            </Link>
          </div>
        ) : (
          <div className="grid lg:grid-cols-3 gap-8">
            {/* Items, regroupés par fournisseur */}
            <div className="lg:col-span-2 space-y-6">
              <div className="flex flex-wrap items-center gap-2 text-sm bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
                <MapPin className="w-4 h-4 text-slate-500" />
                <span className="text-slate-600">Livraison à</span>
                <input value={city} onChange={(e) => setCity(e.target.value)} placeholder="Votre ville (ex. Douala)"
                  aria-label="Ville de livraison" className="flex-1 min-w-[140px] bg-white border border-slate-200 rounded px-2 py-1" />
              </div>
              {groups.map((g) => (
                <section key={g.supplier_id} className="border border-slate-200 rounded-xl overflow-hidden" data-testid={`cart-group-${g.supplier_id}`}>
                  {g.supplier_name && (
                    <header className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 px-4 py-2 border-b border-slate-200">
                      <span className="font-semibold text-slate-800">{t('cart.seller')} : {localizeAnon(g.supplier_name)}</span>
                      {g.delivers === false ? (
                        <span className="text-xs font-medium text-red-600">Ne livre pas {city}</span>
                      ) : g.delivery_fee != null ? (
                        <span className="inline-flex items-center gap-1 text-xs text-slate-600"><Truck className="w-3.5 h-3.5" />
                          {g.delivery_fee === 0 ? 'Livraison offerte' : formatPrice(g.delivery_fee)}{g.lead_days != null ? ` · ${g.lead_days} j` : ''}</span>
                      ) : null}
                    </header>
                  )}
                  <div className="p-3 space-y-3">
                {g.items.map((pid) => itemsById[pid]).filter(Boolean).map((item) => (
                <div
                  key={item.product_id}
                  className="flex gap-4 p-4 bg-white border border-slate-200 rounded-lg"
                  data-testid={`cart-item-${item.product_id}`}
                >
                  <div className="w-24 h-24 flex-shrink-0 bg-slate-100 rounded-lg overflow-hidden">
                    {item.product_image ? (
                      <img src={getImageUrl(item.product_image, 200)} alt={item.product_name} className="w-full h-full object-cover" />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center">
                        <ShoppingCart className="w-8 h-8 text-slate-300" />
                      </div>
                    )}
                  </div>

                  <div className="flex-1 min-w-0">
                    <Link
                      to={`/products/${item.product_id}`}
                      className="font-semibold text-slate-900 hover:text-accent line-clamp-1"
                    >
                      {item.product_name}
                    </Link>
                    <p className="text-sm text-slate-500 mt-1">{t('cart.seller')}: {localizeAnon(item.supplier_name)}</p>
                    <p className="text-sm text-slate-500">{formatPrice(item.price)} / {item.unit}</p>
                    {item.reserved_until && (
                      <p className="inline-flex items-center gap-1 text-xs text-emerald-700 bg-emerald-50 rounded px-1.5 py-0.5 mt-1">
                        <Clock className="w-3 h-3" /> Prix réservé encore {hoursLeft(item.reserved_until)} h
                      </p>
                    )}

                    <div className="flex items-center gap-4 mt-3">
                      <div className="flex items-center border border-slate-200 rounded-md">
                        <button
                          onClick={() => handleQuantityChange(item.product_id, item.quantity - 1)}
                          disabled={item.quantity <= 1 || loading}
                          className="p-2 hover:bg-slate-50 disabled:opacity-50"
                          data-testid={`decrease-${item.product_id}`}
                        >
                          <Minus className="w-4 h-4" />
                        </button>
                        <span className="w-12 text-center font-medium">{item.quantity}</span>
                        <button
                          onClick={() => handleQuantityChange(item.product_id, item.quantity + 1)}
                          disabled={loading}
                          className="p-2 hover:bg-slate-50 disabled:opacity-50"
                          data-testid={`increase-${item.product_id}`}
                        >
                          <Plus className="w-4 h-4" />
                        </button>
                      </div>
                      <button
                        onClick={() => handleRemove(item.product_id)}
                        disabled={loading}
                        className="text-red-500 hover:text-red-600 p-2"
                        data-testid={`remove-${item.product_id}`}
                      >
                        <Trash className="w-5 h-5" />
                      </button>
                    </div>
                  </div>

                  <div className="text-right">
                    <p className="font-heading font-bold text-lg text-primary">
                      {formatPrice(item.subtotal)}
                    </p>
                  </div>
                </div>
              ))}
                  </div>
                  {g.total_ht != null && (
                    <footer className="flex flex-wrap justify-end gap-x-4 gap-y-1 px-4 py-2 border-t border-slate-100 text-xs text-slate-600">
                      <span>HT {formatPrice(g.total_ht)}</span>
                      <span>{g.vat_registered ? `TVA ${formatPrice(g.total_vat)}` : 'Fournisseur non assujetti à la TVA'}</span>
                      <span className="font-semibold text-slate-800">Sous-total TTC {formatPrice(g.subtotal)}</span>
                    </footer>
                  )}
                </section>
              ))}
            </div>

            {/* Summary */}
            <div className="lg:col-span-1">
              <div className="bg-white border border-slate-200 rounded-lg p-6 sticky top-24">
                <h2 className="font-heading font-bold text-lg mb-4">{t('cart.summary')}</h2>
                <div className="space-y-3 mb-6">
                  <div className="flex justify-between text-slate-600">
                    <span>{t('cart.subtotal')} ({cart.item_count} {t('cart.items')})</span>
                    <span>{formatPrice(view?.total ?? cart.total)}</span>
                  </div>
                  {view?.total_ht != null && (
                    <>
                      <div className="flex justify-between text-sm text-slate-500"><span>dont HT</span><span>{formatPrice(view.total_ht)}</span></div>
                      <div className="flex justify-between text-sm text-slate-500"><span>dont TVA</span><span>{formatPrice(view.total_vat)}</span></div>
                    </>
                  )}
                  <div className="flex justify-between text-slate-600">
                    <span>Livraison</span>
                    <span>{view?.delivery_total != null ? formatPrice(view.delivery_total) : 'Selon la ville'}</span>
                  </div>
                  {undeliverable.length > 0 && (
                    <p className="text-xs text-red-600">{undeliverable.length} fournisseur(s) ne livrent pas {city} : retirez leurs articles ou changez de ville.</p>
                  )}
                  <div className="border-t pt-3 flex justify-between font-heading font-bold text-lg">
                    <span>{t('cart.total')}</span>
                    <span className="text-primary">{formatPrice(grandTotal)}</span>
                  </div>
                </div>
                <Button
                  className="w-full bg-accent hover:bg-accent-hover"
                  onClick={handleCheckout}
                  disabled={loading}
                  data-testid="checkout-button"
                >
                  {t('cart.checkout')}
                  <ArrowRight className="w-4 h-4 ml-2" />
                </Button>
                <p className="text-xs text-slate-500 text-center mt-4">{t('cart.secure')}</p>
              </div>
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
};

export default CartPage;