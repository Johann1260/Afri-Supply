import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { 
  CreditCard, 
  ShieldCheck,
  CheckCircle,
  XCircle,
  Spinner,
  DeviceMobile,
  Bank,
  MapPin
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Textarea } from '../components/ui/textarea';
import { 
  Select, 
  SelectContent, 
  SelectItem, 
  SelectTrigger, 
  SelectValue 
} from '../components/ui/select';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '../components/ui/dialog';
import { useCart } from '../context/CartContext';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { paymentAPI, mobileMoneyAPI, deliveryAPI, checkoutAPI, ordersAPI, addressesAPI } from '../lib/api';
import { useTr, useLoc, apiError } from '../lib/tr';
import { formatPrice, getImageUrl } from '../lib/utils';
import { toast } from 'sonner';
import { PageShell, PageBanner, CheckoutSteps } from '../components/design';

// P1 FIX: liste des pays CEMAC pour le sélecteur d'adresse
const CEMAC_COUNTRIES = ['Cameroun']; // marchés ouverts : ajouter un pays quand livraison et paiement y sont actifs

const CheckoutPage = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { cart, refreshCart } = useCart();
  const { user, isAuthenticated } = useAuth();
  const { t } = useLocale();
  const tr = useTr();
  const { L, u } = useLoc();
  const [loading, setLoading] = useState(false);
  const [paymentStatus, setPaymentStatus] = useState(null);
  const [orderIds, setOrderIds] = useState([]);
  const [mobileMoneyDialogOpen, setMobileMoneyDialogOpen] = useState(false);
  // Mapper pays CEMAC → code ISO pour Mobile Money
  const COUNTRY_CODES = {
    'Cameroun': 'CM', 'Gabon': 'GA', 'Congo': 'CG',
    'Tchad': 'TD', 'Guinée Équatoriale': 'GQ', 'Centrafrique': 'CF',
  };
  const [mobileMoneyData, setMobileMoneyData] = useState({
    phone_number: user?.phone || '',
    network: 'MTN',
    country_code: COUNTRY_CODES[user?.country] || 'CM',
  });
  const [mobileMoneyTransaction, setMobileMoneyTransaction] = useState(null);
  
  // P1 FIX: ajout des champs d'adresse de livraison (shipping_address, shipping_city, shipping_country)
  const [formData, setFormData] = useState({
    shipping_address: '',
    shipping_city: user?.city || '',
    shipping_country: user?.country || '',
    payment_method: '',
    notes: '',
    delivery_date: '',
    delivery_window: '',
  });
  // Carnet d'adresses (B3.3) : l'adresse par défaut pré-remplit le formulaire
  const [addresses, setAddresses] = useState([]);
  const [saveAddress, setSaveAddress] = useState(false);
  const applyAddress = (a) => a && setFormData((f) => ({ ...f, shipping_address: a.address,
    shipping_city: a.city, shipping_country: CEMAC_COUNTRIES.includes(a.country) ? a.country : f.shipping_country }));
  useEffect(() => {
    if (!isAuthenticated) return;
    addressesAPI.list().then((r) => {
      setAddresses(r.data || []);
      const d = (r.data || []).find((a) => a.is_default);
      if (d) setFormData((f) => (f.shipping_address ? f : { ...f, shipping_address: d.address, shipping_city: d.city }));
    }).catch(() => {});
  }, [isAuthenticated]);
  const minDate = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  const maxDate = new Date(Date.now() + 60 * 86400000).toISOString().slice(0, 10);

  const sessionId = searchParams.get('session_id');
  // Paiement d'une commande issue d'un devis (?order=…) au lieu du panier
  const payOrderId = searchParams.get('order');
  const [payOrder, setPayOrder] = useState(null);
  useEffect(() => {
    if (!payOrderId) return;
    ordersAPI.getById(payOrderId).then((r) => {
      setPayOrder(r.data);
      setFormData((f) => ({ ...f, shipping_city: f.shipping_city || r.data.shipping_city || '',
        shipping_address: f.shipping_address || r.data.shipping_address || '' }));
    }).catch(() => { toast.error(tr('Commande introuvable', 'Order not found')); navigate('/dashboard'); });
  }, [payOrderId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Moyens de paiement réellement disponibles (configurés côté serveur)
  const [methods, setMethods] = useState(null);
  useEffect(() => { checkoutAPI.methods().then((r) => setMethods(r.data)).catch(() => setMethods({ mobile_money_manual: true })); }, []);
  const [npTx, setNpTx] = useState(null);          // paiement Notch Pay en attente
  const [bankTx, setBankTx] = useState(null);      // virement en attente

  // Livraison chiffrée avant le paiement : le serveur calcule le montant exact pour la ville.
  const [cities, setCities] = useState([]);
  const [quote, setQuote] = useState(null);
  const [quoting, setQuoting] = useState(false);
  useEffect(() => {
    deliveryAPI.cities().then((r) => setCities(r.data?.cities || [])).catch(() => {});
  }, []);
  const cartKey = cart.items.map((i) => `${i.product_id}:${i.quantity}`).join(',');
  useEffect(() => {
    const city = formData.shipping_city.trim();
    if (!city || !isAuthenticated || payOrderId) { setQuote(null); return undefined; }
    setQuoting(true);
    const timer = setTimeout(() => {
      paymentAPI.getQuote(city)
        .then((r) => setQuote(r.data))
        .catch(() => setQuote(null))
        .finally(() => setQuoting(false));
    }, 350);
    return () => clearTimeout(timer);
  }, [formData.shipping_city, cartKey, isAuthenticated]);
  const undeliverable = !payOrderId && quote && !quote.deliverable;

  useEffect(() => {
    if (sessionId) {
      checkPaymentStatus(sessionId);
    }
  }, [sessionId]);

  const _pollTimerRef = useRef(null);

  // Cleanup polling on unmount
  useEffect(() => () => { if (_pollTimerRef.current) clearTimeout(_pollTimerRef.current); }, []);

  const checkPaymentStatus = async (sid) => {
    setPaymentStatus('checking');
    let attempts = 0;
    const MAX_ATTEMPTS = 12;  // 12 × backoff ≈ ~45s max

    const poll = async () => {
      try {
        const res = await paymentAPI.getCheckoutStatus(sid);
        const { payment_status, status, order_ids } = res.data;

        if (payment_status === 'paid') {
          setOrderIds(order_ids || []);
          setPaymentStatus('success');
          refreshCart();
          return;
        }
        if (status === 'expired') {
          setPaymentStatus('failed');
          return;
        }

        attempts++;
        if (attempts < MAX_ATTEMPTS) {
          // Backoff exponentiel plafonné à 5s — adapté faible bande passante africaine
          const delay = Math.min(1000 * Math.pow(1.4, attempts), 5000);
          _pollTimerRef.current = setTimeout(poll, delay);
        } else {
          setPaymentStatus('pending');  // webhook Stripe delayed — afficher message attente
        }
      } catch {
        setPaymentStatus('failed');
      }
    };

    poll();
  };

  useEffect(() => {
    if (!isAuthenticated) {
      navigate('/login');
    }
  }, [isAuthenticated, navigate]);

  useEffect(() => {
    if (cart.items.length === 0 && !sessionId && !payOrderId && paymentStatus === null) {
      navigate('/cart');
    }
  }, [cart.items.length, sessionId, payOrderId, paymentStatus, navigate]);

  const total = payOrder ? payOrder.total : (quote?.deliverable ? quote.total : cart.total);
  const available = methods ? [
    methods.notchpay && 'notchpay',
    !methods.notchpay && methods.mobile_money_manual && 'mobile_money',
    methods.bank_transfer && total >= (methods.bank_transfer_min_xaf || 0) && 'bank_transfer',
    methods.card && 'stripe',
  ].filter(Boolean) : [];
  useEffect(() => {
    if (available.length && !available.includes(formData.payment_method)) {
      setFormData((f) => ({ ...f, payment_method: available[0] }));
    }
  }, [available.join(',')]); // eslint-disable-line react-hooks/exhaustive-deps

  // Notch Pay : on interroge le serveur jusqu'à la confirmation de l'opérateur (≈ 3 min max)
  const pollNotchPay = (txId, attempt = 0) => {
    _pollTimerRef.current = setTimeout(async () => {
      try {
        const r = await checkoutAPI.notchpayStatus(txId);
        if (r.data.order_ids?.length) {
          setOrderIds(r.data.order_ids); setNpTx(null); setMobileMoneyDialogOpen(false);
          setPaymentStatus('success'); refreshCart(); return;
        }
        if (['failed', 'expired', 'cancelled'].includes(r.data.status)) {
          setNpTx((x) => x && { ...x, failed: true }); return;
        }
      } catch { /* réseau instable : on réessaie */ }
      if (attempt < 45) pollNotchPay(txId, attempt + 1);
      else setNpTx((x) => x && { ...x, timeout: true });
    }, 4000);
  };
  const paymentBase = () => {
    if (saveAddress && !addresses.some((a) => a.address === formData.shipping_address && a.city === formData.shipping_city)) {
      addressesAPI.create({ label: formData.shipping_city || tr('Adresse', 'Address'), address: formData.shipping_address,
        city: formData.shipping_city, country: formData.shipping_country || 'Cameroun' }).catch(() => {});
    }
    return {
      shipping_address: formData.shipping_address, shipping_city: formData.shipping_city,
      shipping_country: formData.shipping_country, notes: formData.notes,
      ...(formData.delivery_date ? { delivery_date: formData.delivery_date } : {}),
      ...(formData.delivery_window ? { delivery_window: formData.delivery_window } : {}),
      ...(payOrderId ? { order_id: payOrderId } : {}),
    };
  };
  const handleNotchPay = async () => {
    setLoading(true);
    try {
      const phone = mobileMoneyData.phone_number.replace(/[\s-]/g, '');
      const normalized = phone.startsWith('+') ? phone : (phone.startsWith('237') ? `+${phone}` : `+237${phone}`);
      const r = await checkoutAPI.notchpay({ ...paymentBase(), phone_number: normalized,
        network: mobileMoneyData.network === 'Orange' ? 'Orange' : 'MTN' });
      setNpTx(r.data); pollNotchPay(r.data.transaction_id);
    } catch (e) { toast.error(apiError(e, t('checkout.momo.error'))); }
    finally { setLoading(false); }
  };
  const handleBankTransfer = async () => {
    setLoading(true);
    try { const r = await checkoutAPI.bankTransfer(paymentBase()); setBankTx(r.data); }
    catch (e) { toast.error(apiError(e, t('checkout.order.error'))); }
    finally { setLoading(false); }
  };

  // P1 FIX: validation des champs d'adresse avant soumission
  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!formData.shipping_address.trim()) {
      toast.error(t('checkout.err.address'));
      return;
    }
    if (!formData.shipping_city.trim()) {
      toast.error(t('checkout.err.city'));
      return;
    }
    if (!formData.shipping_country) {
      toast.error(t('checkout.err.country'));
      return;
    }
    if (!payOrderId && (!quote || undeliverable)) {
      toast.error(undeliverable
        ? t('delivery.unavailable').replace('{products}', quote.undeliverable.join(', '))
        : t('delivery.chooseCity'));
      return;
    }

    setLoading(true);

    try {
      // Orders are now created server-side after payment confirmation (webhook/mobile confirm)
      const checkoutExtra = paymentBase();
      if (formData.payment_method === 'bank_transfer') {
        setLoading(false);
        await handleBankTransfer();
      } else if (formData.payment_method === 'mobile_money' || formData.payment_method === 'notchpay') {
        setMobileMoneyDialogOpen(true);
        setLoading(false);
      } else {
        const res = await paymentAPI.createCheckoutSession({ origin_url: window.location.origin, ...checkoutExtra });
        window.location.href = res.data.url;
      }
    } catch (error) {
      toast.error(error.response?.data?.detail || t('checkout.order.error'));
      setLoading(false);
    }
  };

  const handleMobileMoneyPayment = async () => {
    if (!mobileMoneyData.phone_number) {
      toast.error(t('checkout.momo.phone.required'));
      return;
    }

    setLoading(true);
    try {
      const res = await mobileMoneyAPI.createPayment({ ...mobileMoneyData, ...paymentBase() });
      setMobileMoneyTransaction(res.data);
      toast.success(t('common.sent'));
    } catch (error) {
      toast.error(error.response?.data?.detail || t('checkout.momo.error'));
    } finally {
      setLoading(false);
    }
  };

  // La confirmation Mobile Money est faite par l'admin uniquement (require_admin).
  // Le buyer ferme juste le dialog et attend la validation (24-48h).
  const handleCloseMobileMoneyPending = () => {
    setMobileMoneyDialogOpen(false);
    toast.success(t('checkout.pending.msg'));
    navigate('/dashboard');
  };

  // Payment status screens
  if (paymentStatus === 'checking') {
    return (
      <Layout>
        <div className="bg-slate-100/70 min-h-[60vh] py-12 px-4"><div className="max-w-md mx-auto bg-white rounded-xl border border-slate-200 px-6 py-10 text-center">
          <Spinner className="w-12 h-12 mx-auto text-accent animate-spin mb-4" />
          <h1 className="font-heading font-bold text-2xl mb-2">{t('checkout.checking')}</h1>
          <p className="text-slate-500">{t('checkout.please.wait')}</p>
        </div></div>
      </Layout>
    );
  }

  if (paymentStatus === 'success') {
    return (
      <Layout>
        <div className="bg-slate-100/70 min-h-[60vh] py-12 px-4"><div className="max-w-md mx-auto bg-white rounded-xl border border-slate-200 px-6 py-10 text-center">
          <div className="w-20 h-20 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-6">
            <CheckCircle className="w-10 h-10 text-green-600" weight="fill" />
          </div>
          <h1 className="font-heading font-bold text-2xl mb-2">{t('checkout.success.title')}</h1>
          <p className="text-slate-500 mb-6">
            {t('checkout.success.sub')}
          </p>
          <div className="flex flex-col gap-3">
            {orderIds.length > 0 ? (
              orderIds.map((oid) => (
                <Button key={oid} onClick={() => navigate(`/orders/${oid}`)}
                  className="bg-accent hover:bg-accent-hover" data-testid="view-order">
                  {tr('Voir ma commande', 'View my order')}
                </Button>
              ))
            ) : (
              <Button onClick={() => navigate('/dashboard')}
                className="bg-accent hover:bg-accent-hover" data-testid="view-orders">
                {tr('Voir mes commandes', 'View my orders')}
              </Button>
            )}
          </div>
        </div></div>
      </Layout>
    );
  }

  if (paymentStatus === 'failed') {
    return (
      <Layout>
        <div className="bg-slate-100/70 min-h-[60vh] py-12 px-4"><div className="max-w-md mx-auto bg-white rounded-xl border border-slate-200 px-6 py-10 text-center">
          <div className="w-20 h-20 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-6">
            <XCircle className="w-10 h-10 text-red-600" weight="fill" />
          </div>
          <h1 className="font-heading font-bold text-2xl mb-2">{t('checkout.failed.title')}</h1>
          <p className="text-slate-500 mb-6">
            {t('checkout.failed.sub')}
          </p>
          <Button 
            onClick={() => navigate('/cart')}
            className="bg-accent hover:bg-accent-hover"
          >
            {tr('Retour au panier', 'Back to cart')}
          </Button>
        </div></div>
      </Layout>
    );
  }

  if (cart.items.length === 0 && !sessionId && !payOrderId && paymentStatus === null) return null;
  if (payOrderId && !payOrder) return null;

  return (
    <Layout>
      <PageShell>
      <PageBanner
        crumbs={[[tr('Accueil', 'Home'), '/'], ...(payOrder ? [] : [[t('cart.title'), '/cart']]), [t('checkout.title')]]}
        title={t('checkout.title')}
        sub={tr('Adresse, moyen de paiement, puis validation. Le paiement reste bloqué jusqu’à la livraison.', 'Address, payment method, then confirm. Payment is held until delivery.')}
      >
        <CheckoutSteps step={2} labels={[tr('Panier', 'Cart'), tr('Livraison et paiement', 'Delivery and payment'), tr('Confirmation', 'Confirmation')]} />
      </PageBanner>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="mt-4 grid lg:grid-cols-[1fr_22rem] gap-4 lg:gap-6 items-start">
          {/* Checkout form */}
          <div className="min-w-0">
            <form onSubmit={handleSubmit} className="space-y-4">

              {/* P1 FIX: Adresse de livraison */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 sm:p-6">
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-10 h-10 bg-accent/10 rounded-full flex items-center justify-center">
                    <MapPin className="w-5 h-5 text-accent" weight="duotone" />
                  </div>
                  <h2 className="font-heading font-bold text-lg">{t('checkout.address')}</h2>
                </div>

                <div className="space-y-4">
                  {addresses.length > 0 && (
                    <div>
                      <Label htmlFor="saved_address">{tr('Mes adresses', 'My addresses')}</Label>
                      <select id="saved_address" data-testid="saved-address"
                        className="mt-1 w-full h-10 rounded-md border border-slate-200 px-3 text-sm bg-white"
                        value={addresses.find((a) => a.address === formData.shipping_address && a.city === formData.shipping_city)?.id || ''}
                        onChange={(e) => applyAddress(addresses.find((a) => a.id === e.target.value))}>
                        <option value="">{tr('Nouvelle adresse…', 'New address…')}</option>
                        {addresses.map((a) => <option key={a.id} value={a.id}>{a.label} — {a.address}, {a.city}</option>)}
                      </select>
                    </div>
                  )}
                  <div>
                    <Label htmlFor="shipping_address">{t('checkout.address.street')} *</Label>
                    <Input
                      id="shipping_address"
                      value={formData.shipping_address}
                      onChange={(e) => setFormData({ ...formData, shipping_address: e.target.value })}
                      placeholder={tr('Rue, quartier, numéro...', 'Street, district, number...')}
                      required
                      data-testid="shipping-address"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <Label htmlFor="shipping_city">{t('checkout.address.city')} *</Label>
                      <Input
                        id="shipping_city"
                        list="checkout-cities"
                        autoComplete="address-level2"
                        value={formData.shipping_city}
                        onChange={(e) => setFormData({ ...formData, shipping_city: e.target.value })}
                        placeholder="Douala"
                        required
                        data-testid="shipping-city"
                      />
                      <datalist id="checkout-cities">
                        {cities.map((c) => <option key={c} value={c} />)}
                      </datalist>
                    </div>
                    <div>
                      <Label htmlFor="shipping_country">{t('checkout.address.country')} *</Label>
                      <Select
                        value={formData.shipping_country}
                        onValueChange={(val) => setFormData({ ...formData, shipping_country: val })}
                      >
                        <SelectTrigger data-testid="shipping-country">
                          <SelectValue {...{placeholder: t('checkout.country.ph')}} />
                        </SelectTrigger>
                        <SelectContent>
                          {CEMAC_COUNTRIES.map((c) => (
                            <SelectItem key={c} value={c}>{c}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                  {!addresses.some((a) => a.address === formData.shipping_address && a.city === formData.shipping_city) && (
                    <label className="flex items-center gap-2 text-sm text-slate-600">
                      <input type="checkbox" checked={saveAddress} onChange={(e) => setSaveAddress(e.target.checked)} />
                      {tr('Enregistrer cette adresse dans mon carnet', 'Save this address to my address book')}
                    </label>
                  )}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-slate-100">
                    <div>
                      <Label htmlFor="delivery_date">{tr('Livraison souhaitée le (facultatif)', 'Preferred delivery date (optional)')}</Label>
                      <Input id="delivery_date" type="date" min={minDate} max={maxDate} data-testid="delivery-date"
                        value={formData.delivery_date}
                        onChange={(e) => setFormData({ ...formData, delivery_date: e.target.value })} />
                    </div>
                    <div>
                      <Label htmlFor="delivery_window">{tr('Créneau', 'Time window')}</Label>
                      <select id="delivery_window" data-testid="delivery-window"
                        className="mt-1 w-full h-10 rounded-md border border-slate-200 px-3 text-sm bg-white"
                        value={formData.delivery_window}
                        onChange={(e) => setFormData({ ...formData, delivery_window: e.target.value })}>
                        <option value="">{tr('Indifférent', 'Any time')}</option>
                        <option value="morning">{tr('Matin (8 h – 12 h)', 'Morning (8am – 12pm)')}</option>
                        <option value="afternoon">{tr('Après-midi (12 h – 17 h)', 'Afternoon (12pm – 5pm)')}</option>
                        <option value="evening">{tr('Soir (17 h – 20 h)', 'Evening (5pm – 8pm)')}</option>
                      </select>
                    </div>
                  </div>
                </div>
              </div>

              {/* Payment method */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 sm:p-6">
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-10 h-10 bg-accent/10 rounded-full flex items-center justify-center">
                    <CreditCard className="w-5 h-5 text-accent" weight="duotone" />
                  </div>
                  <h2 className="font-heading font-bold text-lg">{t('checkout.payment')}</h2>
                </div>

                <div className="space-y-3">
                  {!methods && <Spinner className="w-5 h-5 animate-spin text-slate-400" />}
                  {available.map((m) => {
                    const META = {
                      notchpay: [DeviceMobile, 'MTN Mobile Money / Orange Money', tr('Validez sur votre téléphone, confirmation immédiate', 'Approve on your phone, instant confirmation')],
                      mobile_money: [DeviceMobile, t('checkout.mobile'), t('checkout.mobile.sub')],
                      bank_transfer: [Bank, tr('Virement bancaire', 'Bank transfer'), tr(`Stock réservé ${methods.bank_transfer_hold_hours} h, commande validée à réception des fonds`, `Stock held ${methods.bank_transfer_hold_hours}h, order confirmed when funds arrive`)],
                      stripe: [CreditCard, t('checkout.card'), t('checkout.card.sub')],
                    };
                    const [Icon, title, sub] = META[m];
                    return (
                      <label key={m} className={`flex items-center gap-4 p-4 border rounded-xl cursor-pointer transition-colors ${
                        formData.payment_method === m ? 'border-accent bg-accent/5 ring-1 ring-accent/30' : 'border-slate-200 hover:border-slate-300'}`}>
                        <input type="radio" name="payment_method" value={m} checked={formData.payment_method === m}
                          onChange={(e) => setFormData({ ...formData, payment_method: e.target.value })} className="w-4 h-4 text-accent" />
                        <Icon className="w-6 h-6 text-slate-600" />
                        <div><p className="font-medium">{title}</p><p className="text-sm text-slate-500">{sub}</p></div>
                      </label>
                    );
                  })}
                  {methods?.bank_transfer && total < methods.bank_transfer_min_xaf && (
                    <p className="text-xs text-slate-400">{tr(`Virement bancaire possible à partir de ${formatPrice(methods.bank_transfer_min_xaf)}.`, `Bank transfer available from ${formatPrice(methods.bank_transfer_min_xaf)}.`)}</p>
                  )}
                </div>
              </div>

              {/* Notes */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 sm:p-6">
                <Label htmlFor="notes">{t('checkout.notes')}</Label>
                <Textarea
                  id="notes"
                  value={formData.notes}
                  onChange={(e) => setFormData({ ...formData, notes: e.target.value })}
                  placeholder={t('checkout.notes.ph')}
                  data-testid="order-notes"
                />
              </div>

              <Button 
                type="submit"
                size="lg"
                className="w-full h-12 rounded-full text-base bg-accent hover:bg-accent-hover"
                disabled={loading || !formData.payment_method || (!payOrderId && (quoting || !quote || undeliverable))}
                data-testid="submit-order"
              >
                {loading ? t('checkout.processing') : t('checkout.submit')}
              </Button>
            </form>
          </div>

          {/* Order summary */}
          <aside className="lg:sticky lg:top-[128px]">
            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h2 className="font-heading font-bold text-lg mb-4">{t('cart.summary')}</h2>
              
              <div className="space-y-3 mb-4 max-h-64 overflow-y-auto">
                {(payOrder ? payOrder.items : cart.items).map((item) => (
                  <div key={item.product_id} className="flex gap-3">
                    <div className="w-12 h-12 bg-slate-100 rounded overflow-hidden flex-shrink-0">
                      {item.product_image && (
                        <img src={getImageUrl(item.product_image, 200)} alt="" className="w-full h-full object-cover" />
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium line-clamp-1">{L(item, 'product_name')}</p>
                      <p className="text-xs text-slate-500">x{item.quantity}</p>
                    </div>
                    <p className="text-sm font-medium">{formatPrice(item.subtotal)}</p>
                  </div>
                ))}
              </div>

              <div className="border-t pt-4 space-y-2">
                <div className="flex justify-between text-sm text-slate-600">
                  <span>{t('cart.subtotal')}</span>
                  <span>{formatPrice(payOrder ? payOrder.subtotal : (quote?.subtotal ?? cart.total))}</span>
                </div>
                <div className="flex justify-between text-sm text-slate-600" data-testid="delivery-fee">
                  <span>{t('delivery.fee')}{quote?.city && !undeliverable ? ` (${quote.city})` : ''}</span>
                  {payOrder ? (
                    <span>{formatPrice(payOrder.delivery_fee)}</span>
                  ) : quoting ? (
                    <Spinner className="w-4 h-4 animate-spin text-slate-400" />
                  ) : quote?.deliverable ? (
                    <span>{formatPrice(quote.delivery_total)}</span>
                  ) : (
                    <span className="text-xs italic text-slate-500">{t('delivery.chooseCity')}</span>
                  )}
                </div>
                {quote?.deliverable && quote.groups.length > 1 && (
                  <ul className="text-xs text-slate-500 space-y-1 pl-2">
                    {quote.groups.map((g) => (
                      <li key={g.supplier_id} className="flex justify-between gap-2">
                        <span className="line-clamp-1">{g.products.join(', ')}</span>
                        <span className="whitespace-nowrap">{formatPrice(g.delivery_fee)}</span>
                      </li>
                    ))}
                  </ul>
                )}
                {undeliverable && (
                  <p className="text-xs text-red-600 bg-red-50 rounded p-2" role="alert" data-testid="undeliverable">
                    {t('delivery.unavailable').replace('{products}', quote.undeliverable.join(', '))}
                  </p>
                )}

                {/* Protection acheteur : incluse sur toutes les commandes (séquestre jusqu'à la livraison) */}
                <div className="flex items-start gap-2 bg-blue-50 rounded-lg p-3 mt-2">
                  <ShieldCheck className="w-4 h-4 mt-0.5 text-blue-700 flex-shrink-0" />
                  <div>
                    <span className="text-sm font-medium text-blue-800 block">{t('ta.title')}</span>
                    <span className="text-xs text-blue-600 block mt-0.5">{t('ta.desc')}</span>
                  </div>
                </div>

                <div className="border-t pt-2 flex justify-between font-heading font-bold text-lg">
                  <span>{t('cart.total')}</span>
                  <span className="font-heading font-black text-2xl text-slate-900">{formatPrice(total)}</span>
                </div>
              </div>

              <div className="flex items-center justify-center gap-4 mt-6 pt-4 border-t">
                <div className="flex items-center gap-2 text-slate-500">
                  <ShieldCheck className="w-5 h-5" />
                  <span className="text-xs">{t('checkout.secure')}</span>
                </div>
              </div>
            </div>
          </aside>
        </div>
      </div>
      </PageShell>

      {/* Mobile Money Dialog */}
      <Dialog open={mobileMoneyDialogOpen} onOpenChange={setMobileMoneyDialogOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{t('checkout.momo.title')}</DialogTitle>
            <DialogDescription>
              {mobileMoneyTransaction 
                ? t('checkout.momo.desc.pending')
                : t('checkout.momo.desc.init')}
            </DialogDescription>
          </DialogHeader>
          
          {formData.payment_method === 'notchpay' && npTx ? (
            <div className="space-y-4 pt-4 text-center">
              {npTx.failed || npTx.timeout ? (
                <>
                  <XCircle className="w-12 h-12 mx-auto text-red-500" weight="fill" />
                  <p className="text-sm text-slate-600">{npTx.failed
                    ? tr("Le paiement n'a pas abouti (refusé ou expiré). Vous n'avez pas été débité.", 'The payment did not go through. You were not charged.')
                    : tr("Pas encore de confirmation de l'opérateur. Si vous avez validé, la commande apparaîtra sous peu dans votre tableau de bord.", 'No confirmation yet. If you approved it, the order will appear in your dashboard shortly.')}</p>
                  <Button className="w-full" onClick={() => setNpTx(null)}>{tr('Réessayer', 'Try again')}</Button>
                </>
              ) : (
                <>
                  <Spinner className="w-12 h-12 mx-auto text-accent animate-spin" />
                  <p className="font-semibold">{tr('Validez sur votre téléphone', 'Approve on your phone')}</p>
                  <p className="text-sm text-slate-600">{npTx.message}</p>
                  <p className="text-xl font-bold text-primary">{formatPrice(npTx.amount)}</p>
                  <p className="text-xs text-slate-400">{tr('Cette page se met à jour toute seule.', 'This page updates by itself.')}</p>
                </>
              )}
            </div>
          ) : formData.payment_method === 'notchpay' ? (
            <div className="space-y-4 pt-4">
              <div className="grid grid-cols-2 gap-2">
                {['MTN', 'Orange'].map((n) => (
                  <button key={n} type="button" onClick={() => setMobileMoneyData({ ...mobileMoneyData, network: n })}
                    className={`border rounded-lg p-3 text-sm font-medium ${mobileMoneyData.network === n ? 'border-accent bg-accent/5' : 'border-slate-200'}`}>
                    {n === 'MTN' ? 'MTN MoMo' : 'Orange Money'}</button>
                ))}
              </div>
              <div>
                <Label>{t('checkout.momo.phone.label')}</Label>
                <Input value={mobileMoneyData.phone_number} inputMode="tel" placeholder="6XX XXX XXX"
                  onChange={(e) => setMobileMoneyData({ ...mobileMoneyData, phone_number: e.target.value })} />
              </div>
              <div className="bg-slate-50 rounded-lg p-4">
                <p className="text-sm text-slate-600">{t('checkout.momo.amount')}</p>
                <p className="text-2xl font-heading font-bold text-primary">{formatPrice(total)}</p>
              </div>
              <Button className="w-full bg-accent hover:bg-accent-hover" onClick={handleNotchPay}
                disabled={loading || mobileMoneyData.phone_number.replace(/\D/g, '').length < 9}>
                {loading ? t('checkout.momo.sending') : tr('Recevoir la demande de paiement', 'Send payment request')}</Button>
            </div>
          ) : !mobileMoneyTransaction ? (
            <div className="space-y-4 pt-4">
              <div>
                <Label>{t('checkout.momo.operator')}</Label>
                <Select 
                  value={mobileMoneyData.network} 
                  onValueChange={(val) => setMobileMoneyData({ ...mobileMoneyData, network: val })}
                >
                  <SelectTrigger data-testid="mobile-money-network">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="MTN">MTN Mobile Money</SelectItem>
                    <SelectItem value="Orange">Orange Money</SelectItem>
                    <SelectItem value="Airtel">Airtel Money</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>{t('checkout.momo.phone.label')}</Label>
                <Input
                  value={mobileMoneyData.phone_number}
                  onChange={(e) => setMobileMoneyData({ ...mobileMoneyData, phone_number: e.target.value })}
                  placeholder="+237 6XX XXX XXX"
                  data-testid="mobile-money-phone"
                />
              </div>
              <div className="bg-slate-50 rounded-lg p-4">
                <p className="text-sm text-slate-600">{t('checkout.momo.amount')}</p>
                <p className="text-2xl font-heading font-bold text-primary">{formatPrice(total)}</p>
              </div>
              <Button 
                className="w-full bg-accent hover:bg-accent-hover"
                onClick={handleMobileMoneyPayment}
                disabled={loading}
                data-testid="initiate-mobile-money"
              >
                {loading ? t('checkout.momo.sending') : t('checkout.momo.init')}
              </Button>
            </div>
          ) : (
            <div className="space-y-4 pt-4">
              <div className="bg-yellow-50 border border-yellow-200 rounded-lg p-4">
                <p className="font-semibold text-yellow-800 mb-2">{t('checkout.momo.instructions')}</p>
                <p className="text-sm text-yellow-700">{mobileMoneyTransaction.payment_instruction}</p>
              </div>
              <div className="bg-slate-50 rounded-lg p-4 text-center">
                <p className="text-sm text-slate-600">{t('checkout.momo.ref')}</p>
                <p className="font-mono text-sm font-bold">{mobileMoneyTransaction.transaction_id.slice(0, 8).toUpperCase()}</p>
                <p className="text-sm text-slate-600 mt-2">{t('checkout.momo.amount.label')}</p>
                <p className="text-xl font-bold text-primary">{formatPrice(mobileMoneyTransaction.amount)}</p>
              </div>
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 text-center">
                <p className="text-sm font-semibold text-blue-800 mb-1">{t('checkout.momo.waiting.title')}</p>
                <p className="text-xs text-blue-700">
                  {t('checkout.momo.waiting.desc')}
                </p>
              </div>
              <Button
                className="w-full bg-accent hover:bg-accent-hover"
                onClick={handleCloseMobileMoneyPending}
                data-testid="close-mobile-money-pending"
              >
                {tr('Compris, retour au tableau de bord', 'Got it, back to dashboard')}
              </Button>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Virement bancaire */}
      <Dialog open={!!bankTx} onOpenChange={(o) => { if (!o) { setBankTx(null); navigate('/dashboard'); } }}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{tr('Instructions de virement', 'Transfer instructions')}</DialogTitle>
            <DialogDescription>{tr('Le stock est réservé. La commande part chez le fournisseur dès réception des fonds.', 'Stock is reserved. The order goes to the supplier once funds arrive.')}</DialogDescription>
          </DialogHeader>
          {bankTx && (
            <div className="space-y-3 text-sm">
              <div className="bg-slate-50 rounded-lg p-4 space-y-1">
                <p><span className="text-slate-500">{tr('Banque', 'Bank')} :</span> {bankTx.bank.name}</p>
                <p><span className="text-slate-500">{tr('Titulaire', 'Account holder')} :</span> {bankTx.bank.holder}</p>
                <p><span className="text-slate-500">{tr('Compte', 'Account')} :</span> <span className="font-mono">{bankTx.bank.account_number}</span></p>
                {bankTx.bank.swift && <p><span className="text-slate-500">SWIFT :</span> {bankTx.bank.swift}</p>}
              </div>
              <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
                <p className="text-amber-800">{tr('Montant exact', 'Exact amount')} : <strong>{formatPrice(bankTx.amount)}</strong></p>
                <p className="text-amber-800">{tr('Référence à indiquer', 'Reference to use')} : <strong className="font-mono">{bankTx.reference}</strong></p>
                {bankTx.expires_at && <p className="text-xs text-amber-700 mt-1">{tr('Réservation valable jusqu\'au', 'Reservation valid until')} {new Date(bankTx.expires_at).toLocaleString()}</p>}
              </div>
              <Button className="w-full" onClick={() => { setBankTx(null); navigate('/dashboard'); }}>{tr('Compris', 'Got it')}</Button>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </Layout>
  );
};

export default CheckoutPage;