import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Trash, Plus, Minus, ShoppingCart, ArrowRight, Clock, Truck, MapPin, Buildings, ShieldCheck, SealCheck, ChatText } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { useCart } from '../context/CartContext';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { useTr, useLoc } from '../lib/tr';
import { formatPrice, getImageUrl } from '../lib/utils';
import { toast } from 'sonner';
import { cartAPI } from '../lib/api';
import { useDeliveryCity } from '../lib/deliveryCity';
import { PageShell, PageBanner, Panel, CheckoutSteps } from '../components/design';

const hoursLeft = (iso) => Math.max(1, Math.round((new Date(iso).getTime() - Date.now()) / 3600000));

const CartPage = () => {
  const navigate = useNavigate();
  const { cart, updateQuantity, removeFromCart, loading } = useCart();
  const { isAuthenticated } = useAuth();
  const { t, localizeAnon } = useLocale();
  const tr = useTr();
  const { L, u } = useLoc();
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

  const empty = cart.items.length === 0;
  const steps = [tr('Panier', 'Cart'), tr('Livraison et paiement', 'Delivery and payment'), tr('Confirmation', 'Confirmation')];

  return (
    <Layout>
      <PageShell>
        <PageBanner
          crumbs={[[tr('Accueil', 'Home'), '/'], [t('cart.title')]]}
          title={t('cart.title')}
          sub={!empty && `${cart.item_count} ${t('cart.items')} · ${groups.filter((g) => g.supplier_name).length || 1} ${tr('fournisseur(s)', 'supplier(s)')}`}
        >
          {!empty && <CheckoutSteps step={1} labels={steps} />}
        </PageBanner>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {empty ? (
            <Panel className="mt-4 text-center py-14 px-6">
              <span className="mx-auto mb-3 w-14 h-14 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><ShoppingCart size={26} /></span>
              <h2 className="font-heading font-bold text-xl text-slate-900">{t('cart.empty')}</h2>
              <p className="text-slate-500 mt-1">{t('cart.empty.sub')}</p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">
                <Link to="/products" data-testid="continue-shopping"
                  className="inline-flex items-center gap-1.5 rounded-full bg-accent hover:bg-accent-hover text-white px-5 h-10 text-sm font-semibold">
                  {t('cart.empty.cta')} <ArrowRight size={16} />
                </Link>
                <Link to="/rfq" className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 hover:border-slate-900 bg-white text-slate-800 px-5 h-10 text-sm font-semibold">
                  <ChatText size={16} /> {tr('Demander un devis', 'Request a quote')}
                </Link>
              </div>
            </Panel>
          ) : (
            <div className="mt-4 grid lg:grid-cols-[1fr_22rem] gap-4 lg:gap-6 items-start">
              {/* Articles, regroupés par fournisseur */}
              <div className="space-y-4 min-w-0">
                <Panel className="flex flex-wrap items-center gap-2 text-sm px-4 py-3">
                  <MapPin size={18} weight="duotone" className="text-primary" />
                  <span className="text-slate-600">{tr('Livraison à', 'Deliver to')}</span>
                  <input value={city} onChange={(e) => setCity(e.target.value)} placeholder={tr('Votre ville (ex. Douala)', 'Your city (e.g. Douala)')}
                    aria-label={tr('Ville de livraison', 'Delivery city')}
                    className="flex-1 min-w-[140px] h-9 rounded-full border border-slate-300 bg-white px-3 focus:outline-none focus:ring-2 focus:ring-accent/40" />
                </Panel>

                {groups.map((g) => (
                  <Panel key={g.supplier_id} className="overflow-hidden" data-testid={`cart-group-${g.supplier_id}`}>
                    {g.supplier_name && (
                      <header className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-slate-100">
                        <span className="inline-flex items-center gap-2 min-w-0">
                          <Buildings size={18} className="text-slate-500 shrink-0" />
                          <span className="font-semibold text-slate-900 truncate">{localizeAnon(g.supplier_name)}</span>
                          <SealCheck size={15} weight="fill" className="text-sky-600 shrink-0" />
                        </span>
                        {g.delivers === false ? (
                          <span className="text-xs font-medium text-red-600 bg-red-50 rounded-full px-2.5 py-0.5">{tr('Ne livre pas', 'Does not deliver to')} {city}</span>
                        ) : g.delivery_fee != null ? (
                          <span className="inline-flex items-center gap-1 text-xs text-slate-600 bg-slate-50 rounded-full px-2.5 py-0.5"><Truck size={14} />
                            {g.delivery_fee === 0 ? tr('Livraison offerte', 'Free delivery') : formatPrice(g.delivery_fee)}{g.lead_days != null ? ` · ${g.lead_days} j` : ''}</span>
                        ) : null}
                      </header>
                    )}
                    <ul className="divide-y divide-slate-100">
                      {g.items.map((pid) => itemsById[pid]).filter(Boolean).map((item) => (
                        <li key={item.product_id} className="flex gap-3 sm:gap-4 p-4" data-testid={`cart-item-${item.product_id}`}>
                          <Link to={`/products/${item.product_id}`} className="w-20 h-20 sm:w-24 sm:h-24 shrink-0 bg-slate-100 rounded-lg overflow-hidden">
                            {item.product_image ? (
                              <img src={getImageUrl(item.product_image, 200)} alt={L(item, 'product_name')} className="w-full h-full object-cover" />
                            ) : (
                              <span className="w-full h-full flex items-center justify-center"><ShoppingCart className="w-8 h-8 text-slate-300" /></span>
                            )}
                          </Link>

                          <div className="flex-1 min-w-0">
                            <div className="flex items-start justify-between gap-3">
                              <Link to={`/products/${item.product_id}`} className="text-[15px] font-semibold text-slate-900 hover:text-accent line-clamp-2">
                                {L(item, 'product_name')}
                              </Link>
                              <p className="font-heading font-bold text-base sm:text-lg text-slate-900 whitespace-nowrap">{formatPrice(item.subtotal)}</p>
                            </div>
                            <p className="text-sm text-slate-500 mt-0.5">{formatPrice(item.price)} / {u(item.unit)}</p>
                            {!g.supplier_name && <p className="text-xs text-slate-500">{t('cart.seller')} : {localizeAnon(item.supplier_name)}</p>}
                            {item.reserved_until && (
                              <p className="inline-flex items-center gap-1 text-xs text-emerald-700 bg-emerald-50 rounded-full px-2 py-0.5 mt-1">
                                <Clock className="w-3 h-3" /> {tr('Prix réservé encore', 'Price held for')} {hoursLeft(item.reserved_until)} h
                              </p>
                            )}

                            <div className="flex items-center gap-3 mt-3">
                              <div className="inline-flex items-center rounded-full border border-slate-300 bg-white">
                                <button type="button" onClick={() => handleQuantityChange(item.product_id, item.quantity - 1)}
                                  disabled={item.quantity <= 1 || loading} aria-label={tr('Diminuer', 'Decrease')}
                                  className="w-9 h-9 flex items-center justify-center rounded-l-full hover:bg-slate-50 disabled:opacity-40"
                                  data-testid={`decrease-${item.product_id}`}>
                                  <Minus className="w-4 h-4" />
                                </button>
                                <span className="w-12 text-center font-semibold text-sm">{item.quantity}</span>
                                <button type="button" onClick={() => handleQuantityChange(item.product_id, item.quantity + 1)}
                                  disabled={loading} aria-label={tr('Augmenter', 'Increase')}
                                  className="w-9 h-9 flex items-center justify-center rounded-r-full hover:bg-slate-50 disabled:opacity-40"
                                  data-testid={`increase-${item.product_id}`}>
                                  <Plus className="w-4 h-4" />
                                </button>
                              </div>
                              <button type="button" onClick={() => handleRemove(item.product_id)} disabled={loading}
                                className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-red-600 px-2 h-9"
                                data-testid={`remove-${item.product_id}`}>
                                <Trash className="w-4 h-4" /> <span className="hidden sm:inline">{tr('Retirer', 'Remove')}</span>
                              </button>
                            </div>
                          </div>
                        </li>
                      ))}
                    </ul>
                    {g.total_ht != null && (
                      <footer className="flex flex-wrap justify-end gap-x-4 gap-y-1 px-4 py-2.5 bg-slate-50 border-t border-slate-100 text-xs text-slate-600">
                        <span>HT {formatPrice(g.total_ht)}</span>
                        <span>{g.vat_registered ? `TVA ${formatPrice(g.total_vat)}` : tr('Fournisseur non assujetti à la TVA', 'Supplier not VAT-registered')}</span>
                        <span className="font-semibold text-slate-800">{tr('Sous-total TTC', 'Subtotal incl. VAT')} {formatPrice(g.subtotal)}</span>
                      </footer>
                    )}
                  </Panel>
                ))}

                <Link to="/products" className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:text-accent">
                  ← {tr('Continuer mes achats', 'Continue shopping')}
                </Link>
              </div>

              {/* Récapitulatif */}
              <aside className="lg:sticky lg:top-[128px]">
                <Panel className="p-5">
                  <h2 className="font-heading font-bold text-lg text-slate-900 mb-4">{t('cart.summary')}</h2>
                  <div className="space-y-2.5 text-sm">
                    <div className="flex justify-between text-slate-600">
                      <span>{t('cart.subtotal')} ({cart.item_count} {t('cart.items')})</span>
                      <span>{formatPrice(view?.total ?? cart.total)}</span>
                    </div>
                    {view?.total_ht != null && (
                      <>
                        <div className="flex justify-between text-xs text-slate-500"><span>{tr('dont HT', 'of which excl. VAT')}</span><span>{formatPrice(view.total_ht)}</span></div>
                        <div className="flex justify-between text-xs text-slate-500"><span>{tr('dont TVA', 'of which VAT')}</span><span>{formatPrice(view.total_vat)}</span></div>
                      </>
                    )}
                    <div className="flex justify-between text-slate-600">
                      <span>{tr('Livraison', 'Delivery')}</span>
                      <span>{view?.delivery_total != null ? formatPrice(view.delivery_total) : tr('Selon la ville', 'Depends on city')}</span>
                    </div>
                    {undeliverable.length > 0 && (
                      <p className="text-xs text-red-600 bg-red-50 rounded-lg p-2">
                        {undeliverable.length} {tr(`fournisseur(s) ne livrent pas ${city} : retirez leurs articles ou changez de ville.`, `supplier(s) do not deliver to ${city}: remove their items or change city.`)}
                      </p>
                    )}
                    <div className="border-t border-slate-100 pt-3 flex justify-between items-baseline">
                      <span className="font-semibold text-slate-900">{t('cart.total')}</span>
                      <span className="font-heading font-black text-2xl text-slate-900">{formatPrice(grandTotal)}</span>
                    </div>
                  </div>
                  <button type="button" onClick={handleCheckout} disabled={loading} data-testid="checkout-button"
                    className="mt-5 w-full h-12 rounded-full bg-accent hover:bg-accent-hover disabled:opacity-60 text-white font-semibold inline-flex items-center justify-center gap-2 transition-colors">
                    {t('cart.checkout')} <ArrowRight size={18} />
                  </button>
                  <p className="text-xs text-slate-500 text-center mt-3">{t('cart.secure')}</p>
                </Panel>
                <Panel className="mt-3 p-4 space-y-3">
                  {[[ShieldCheck, tr('Paiement protégé', 'Protected payment'), tr('Le fournisseur est payé après la livraison', 'Supplier paid after delivery')],
                    [SealCheck, tr('Fournisseurs vérifiés', 'Verified suppliers'), tr('Identité et entreprise contrôlées', 'Identity and business checked')],
                    [Truck, tr('Suivi de livraison', 'Delivery tracking'), tr('Chaque fournisseur livre séparément', 'Each supplier ships separately')]].map(([Icon, t1, t2]) => (
                    <div key={t1} className="flex items-center gap-3">
                      <Icon size={24} weight="duotone" className="text-primary shrink-0" />
                      <div><p className="text-sm font-semibold text-slate-900">{t1}</p><p className="text-xs text-slate-500">{t2}</p></div>
                    </div>
                  ))}
                </Panel>
              </aside>
            </div>
          )}
        </div>
      </PageShell>
    </Layout>
  );
};

export default CartPage;
