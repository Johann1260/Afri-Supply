import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
  CaretLeft, Package, Truck, CheckCircle, Clock, XCircle,
  CreditCard, MapPin, FileText, Receipt, MapTrifold
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { ordersAPI } from '../lib/api';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { formatPrice, formatDate, getStatusColor, getStatusLabel, getImageUrl } from '../lib/utils';
import { toast } from 'sonner';
import OrderActions from '../components/orders/OrderActions';
import DisputeThread from '../components/orders/DisputeThread';
import TradeDocuments from '../components/orders/TradeDocuments';
import { useTr, useLoc } from '../lib/tr';

const ORDER_STEPS = ['pending','confirmed','processing','quality_check','shipped','in_transit','delivered','completed'];

const StatusTimeline = ({ currentStatus }) => {
  const idx = ORDER_STEPS.indexOf(currentStatus);
  const cancelled = currentStatus === 'cancelled';
  return (
    <div className="overflow-x-auto -mx-2 px-2 pb-1">
    <div className="flex items-center gap-0 w-full min-w-[520px]">
      {ORDER_STEPS.map((step, i) => {
        const done   = !cancelled && i <= idx;
        const active = !cancelled && i === idx;
        return (
          <React.Fragment key={step}>
            <div className="flex flex-col items-center flex-shrink-0">
              <div className={`w-8 h-8 rounded-full flex items-center justify-center border-2 transition-colors ${
                cancelled ? 'border-slate-200 bg-white text-slate-300' :
                done ? (active ? 'border-accent bg-accent text-white' : 'border-green-500 bg-green-500 text-white') :
                'border-slate-200 bg-white text-slate-300'
              }`}>
                {done && !active
                  ? <CheckCircle weight="fill" className="w-4 h-4" />
                  : <span className="text-xs font-medium">{i + 1}</span>}
              </div>
              <p className={`text-xs mt-1 font-medium text-center w-16 ${
                active ? 'text-accent' : done ? 'text-green-600' : 'text-slate-400'
              }`}>{getStatusLabel(step)}</p>
            </div>
            {i < ORDER_STEPS.length - 1 && (
              <div className={`flex-1 h-0.5 mb-4 transition-colors ${
                !cancelled && i < idx ? 'bg-green-500' : 'bg-slate-200'
              }`} />
            )}
          </React.Fragment>
        );
      })}
    </div>
    </div>
  );
};

// ── Tracking timeline ──────────────────────────────────────────────────────────
const TRACKING_ICONS = {
  preparing:  { icon: Package,      color: 'text-blue-500',   bg: 'bg-blue-50' },
  ready:      { icon: CheckCircle,  color: 'text-green-500',  bg: 'bg-green-50' },
  shipped:    { icon: Truck,        color: 'text-primary',    bg: 'bg-primary/10' },
  in_transit: { icon: MapTrifold,   color: 'text-amber-500',  bg: 'bg-amber-50' },
  delivered:  { icon: CheckCircle,  color: 'text-green-600',  bg: 'bg-green-100' },
  issue:      { icon: XCircle,      color: 'text-red-500',    bg: 'bg-red-50' },
};

const TRACKING_LABEL_KEYS = {
  preparing:  'tracking.preparing',
  ready:      'tracking.ready',
  shipped:    'tracking.shipped',
  in_transit: 'tracking.in_transit',
  delivered:  'tracking.delivered',
  issue:      'tracking.issue',
};

const TrackingTimeline = ({ events }) => {
  const { t } = useLocale();
  if (!events || events.length === 0) return (
    <p className="text-sm text-slate-400 italic">{t('tracking.empty')}</p>
  );
  return (
    <div className="relative">
      <div className="absolute left-5 top-0 bottom-0 w-0.5 bg-slate-100" />
      <div className="space-y-4">
        {events.map((event, i) => {
          const cfg = TRACKING_ICONS[event.status] || { icon: Clock, color: 'text-slate-400', bg: 'bg-slate-100' };
          const Icon = cfg.icon;
          return (
            <div key={event.id || i} className="flex gap-4 relative">
              <div className={`w-10 h-10 rounded-full flex items-center justify-center flex-shrink-0 z-10 ${cfg.bg}`}>
                <Icon className={`w-5 h-5 ${cfg.color}`} weight={i === 0 ? 'fill' : 'regular'} />
              </div>
              <div className="flex-1 pb-4">
                <p className={`font-semibold text-sm ${i === 0 ? 'text-slate-900' : 'text-slate-600'}`}>
                  {TRACKING_LABEL_KEYS[event.status] ? t(TRACKING_LABEL_KEYS[event.status]) : event.status}
                </p>
                {event.location && <p className="text-xs text-slate-500 flex items-center gap-1 mt-0.5"><MapPin className="w-3 h-3" />{event.location}</p>}
                {event.note && <p className="text-xs text-slate-400 mt-1">{event.note}</p>}
                <p className="text-xs text-slate-400 mt-1">{formatDate(event.created_at)}</p>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

// ── Page principale ────────────────────────────────────────────────────────────
const OrderDetailPage = () => {
  const { t, localizeAnon } = useLocale();
  const tr = useTr();
  const { L, u } = useLoc();
  const { id }   = useParams();
  const navigate  = useNavigate();
  const { user }  = useAuth();

  const [order, setOrder]     = useState(null);
  const [tracking, setTracking] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = React.useCallback(async () => {
      try {
        const [orderRes, trackingRes] = await Promise.allSettled([
          ordersAPI.getById(id),
          ordersAPI.getTracking(id),
        ]);
        if (orderRes.status === 'fulfilled') setOrder(orderRes.value.data);
        else { toast.error(t('orders.notFound')); navigate('/dashboard'); }
        if (trackingRes.status === 'fulfilled') setTracking(trackingRes.value.data || []);
      } finally { setLoading(false); }
  }, [id, navigate]);
  useEffect(() => { load(); }, [load]);
  const reload = load;

  if (loading) return (
    <Layout>
      <div className="max-w-4xl mx-auto px-4 py-12 animate-pulse space-y-4">
        <div className="h-6 bg-slate-200 rounded w-1/3" />
        <div className="h-40 bg-slate-200 rounded" />
        <div className="h-40 bg-slate-200 rounded" />
      </div>
    </Layout>
  );

  if (!order) return null;

  const isCancelled = order.status === 'cancelled';
  const isMyOrder   = order.buyer_id === user?.id;

  return (
    <Layout>
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <button onClick={() => navigate('/dashboard')}
          className="flex items-center gap-2 text-slate-600 hover:text-primary mb-6 transition-colors">
          <CaretLeft className="w-5 h-5" />{t('orders.detail.back')}
        </button>

        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8">
          <div>
            <p className="text-sm text-slate-500 font-mono">{order.order_number}</p>
            <h1 className="font-heading font-black text-2xl sm:text-3xl text-slate-900 mt-1">{t('orders.detail.title')}</h1>
            <p className="text-sm text-slate-500 mt-1">{t('orders.detail.placedOn')} {formatDate(order.created_at)}</p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`px-4 py-1.5 rounded-full text-sm font-semibold ${getStatusColor(order.status)}`}>
              {getStatusLabel(order.status)}
            </span>
            <span className={`px-4 py-1.5 rounded-full text-sm font-semibold ${getStatusColor(order.payment_status)}`}>
              {order.payment_status === 'paid' ? t('payment.status.paid') : t('payment.status.pending')}
            </span>
          </div>
        </div>

        {/* Timeline statut */}
        {!isCancelled && (
          <div className="bg-white border border-slate-200 rounded-xl p-6 mb-6">
            <h2 className="font-semibold text-base mb-6 text-slate-700">{t('orders.detail.tracking')}</h2>
            <StatusTimeline currentStatus={order.status} />
          </div>
        )}

        {isCancelled && (
          <div className="bg-red-50 border border-red-200 rounded-xl p-5 mb-6 flex items-center gap-3">
            <XCircle className="w-6 h-6 text-red-500 flex-shrink-0" weight="fill" />
            <p className="text-red-700 font-medium">{t('orders.detail.cancelled')}</p>
          </div>
        )}

        <div className="grid lg:grid-cols-3 gap-6">
          {/* Articles + Tracking */}
          <div className="lg:col-span-2 space-y-4">
            {/* Articles */}
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
              <div className="px-6 py-4 border-b border-slate-100">
                <h2 className="font-semibold text-base text-slate-700">{t('orders.detail.items')} ({order.items?.length || 0})</h2>
              </div>
              <div className="divide-y divide-slate-100">
                {(order.items || []).map((item, i) => (
                  <div key={i} className="flex gap-4 p-5">
                    <div className="w-16 h-16 bg-slate-100 rounded-lg flex-shrink-0 overflow-hidden">
                      {item.product_image
                        ? <img src={getImageUrl(item.product_image, 200)} alt={L(item, 'product_name')} className="w-full h-full object-cover" />
                        : <div className="w-full h-full flex items-center justify-center"><Package className="w-7 h-7 text-slate-300" /></div>}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <Link to={`/products/${item.product_id}`} className="font-medium text-slate-900 hover:text-accent line-clamp-1">
                          {L(item, 'product_name')}
                        </Link>
                        {order.payment_status === 'paid' && (
                          <a href={ordersAPI.getInvoice(order.id)} target="_blank" rel="noopener noreferrer"
                            className="flex items-center gap-1 text-xs text-red-500 hover:text-red-700 border border-red-200 rounded px-1.5 py-0.5 hover:bg-red-50 transition-colors">
                            <Receipt className="w-3 h-3" />Facture
                          </a>
                        )}
                      </div>
                      <p className="text-sm text-slate-500 mt-0.5">
                        {formatPrice(item.price)} / {u(item.unit)} × {item.quantity}
                      </p>
                    </div>
                    <p className="font-heading font-bold text-slate-900 flex-shrink-0">{formatPrice(item.subtotal)}</p>
                  </div>
                ))}
              </div>
            </div>

            {/* Tracking livraison */}
            <div className="bg-white border border-slate-200 rounded-xl p-6">
              <h2 className="font-semibold text-base text-slate-700 mb-4 flex items-center gap-2">
                <Truck className="w-4 h-4" />{t('orders.detail.delivery')}
              </h2>
              <TrackingTimeline events={tracking} />
            </div>

            {/* Notes */}
            {order.notes && (
              <div className="bg-white border border-slate-200 rounded-xl p-5">
                <div className="flex items-center gap-2 mb-2">
                  <FileText className="w-4 h-4 text-slate-400" />
                  <h2 className="font-semibold text-sm text-slate-700">{t('orders.detail.notes.title')}</h2>
                </div>
                <p className="text-sm text-slate-600">{order.notes}</p>
              </div>
            )}
          </div>

          {/* Sidebar récapitulatif */}
          <div className="space-y-4">
            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h2 className="font-semibold text-base mb-4 text-slate-700">{t('orders.detail.summary')}</h2>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between text-slate-600">
                  <span>{t('orders.detail.subtotal')}</span>
                  <span>{formatPrice(order.subtotal)}</span>
                </div>
                {(order.delivery_fee > 0 || !isMyOrder) && (
                  <div className="flex justify-between text-slate-600">
                    <span>{t('delivery.fee')}</span>
                    <span>{order.delivery_fee > 0 ? formatPrice(order.delivery_fee) : t('delivery.discuss')}</span>
                  </div>
                )}
                <div className="border-t pt-2 flex justify-between font-heading font-bold text-base">
                  <span>{t('orders.detail.total')}</span>
                  <span className="text-primary">{formatPrice(order.total)}</span>
                </div>
              </div>
              {/* Télécharger facture */}
              {order.payment_status === 'paid' && isMyOrder && (
                <a href={ordersAPI.getInvoice(order.id)} target="_blank" rel="noopener noreferrer"
                  className="mt-4 w-full flex items-center justify-center gap-2 px-4 py-2 border border-primary text-primary hover:bg-primary hover:text-white rounded-lg text-sm font-medium transition-colors">
                  <Receipt className="w-4 h-4" />Télécharger la facture PDF
                </a>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex items-center gap-2 mb-3">
                <Truck className="w-4 h-4 text-slate-400" />
                <h2 className="font-semibold text-sm text-slate-700">{t('orders.detail.supplier')}</h2>
              </div>
              <p className="text-sm font-medium text-slate-900">{localizeAnon(order.supplier_name)}</p>
              <Link to={`/messages/${order.supplier_id}?order=${order.id}`} className="text-xs text-accent hover:underline mt-1 block">
                {t('orders.detail.contact')}
              </Link>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex items-center gap-2 mb-3">
                <CreditCard className="w-4 h-4 text-slate-400" />
                <h2 className="font-semibold text-sm text-slate-700">{t('orders.detail.payment')}</h2>
              </div>
              <p className="text-sm text-slate-600 capitalize">
                {{ stripe: t('payment.method.card'), notchpay: 'Mobile Money', bank_transfer: tr('Virement bancaire', 'Bank transfer'), rfq: tr('Devis', 'Quote') }[order.payment_method] || t('payment.method.momo')}
              </p>
              <span className={`inline-block mt-1 px-2 py-0.5 rounded-full text-xs font-medium ${getStatusColor(order.payment_status)}`}>
                {order.payment_status === 'paid' ? t('payment.status.paid') : t('payment.status.pending')}
              </span>
            </div>

            {order.trade_assurance && (
              <div className={`border rounded-xl p-4 ${order.ta_status === 'held' ? 'bg-blue-50 border-blue-200' : order.ta_status === 'released' ? 'bg-green-50 border-green-200' : 'bg-orange-50 border-orange-200'}`}>
                <h2 className="font-semibold text-sm">{t('ta.title')}</h2>
                <p className="text-xs text-slate-600 mt-1">
                  {order.ta_status === 'held'
                    ? tr("Le paiement est bloqué chez AfriSupply jusqu'à la réception conforme.", 'Payment is held by AfriSupply until the goods are received.')
                    : order.ta_status === 'released' ? tr('Paiement versé au fournisseur.', 'Payment released to the supplier.')
                    : getStatusLabel(order.ta_status)}
                </p>
              </div>
            )}

            {(order.carrier || order.tracking_number) && (
              <div className="bg-white border border-slate-200 rounded-xl p-4 text-sm">
                <p className="text-slate-500 text-xs">{tr('Transporteur', 'Carrier')}</p>
                <p className="font-medium">{order.carrier}{order.tracking_number ? ` · ${order.tracking_number}` : ''}</p>
              </div>
            )}

            {(order.cancel_reason || order.refunded_amount > 0 || (order.reception_status && order.reception_status !== 'conforming')) && (
              <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 text-xs text-slate-600 space-y-1">
                {order.cancel_reason && <p>{tr("Motif d'annulation", 'Cancellation reason')} : {order.cancel_reason}</p>}
                {order.refunded_amount > 0 && <p>{tr('Remboursé', 'Refunded')} : <strong>{formatPrice(order.refunded_amount)}</strong></p>}
                {order.reception_status && order.reception_status !== 'conforming' && (
                  <p>{tr('Réclamation à la réception', 'Claim at receipt')} : {order.reception_note}</p>)}
              </div>
            )}

            {(order.delivery_date || order.prepared_at) && (
              <div className="bg-white border border-slate-200 rounded-xl p-4 text-sm text-slate-700 space-y-1">
                {order.delivery_date && (
                  <p>{tr('Livraison souhaitée', 'Requested delivery')} : <strong>{formatDate(order.delivery_date)}</strong>
                    {order.delivery_window && ` · ${tr(...({ morning: ['matin', 'morning'], afternoon: ['après-midi', 'afternoon'], evening: ['soir', 'evening'] }[order.delivery_window] || ['', '']))}`}</p>
                )}
                {order.prepared_at && <p className="text-emerald-700">{tr('Préparée le', 'Prepared on')} {formatDate(order.prepared_at)}</p>}
              </div>
            )}

            <OrderActions order={order} isBuyer={isMyOrder} onChanged={reload} />

            {order.payment_status === 'paid' && (
              <TradeDocuments target="order" id={order.id}
                canUpload={!isMyOrder && !['cancelled', 'refunded'].includes(order.status)} />
            )}

            {(order.status === 'disputed' || order.ta_status === 'disputed' || order.reception_status === 'partial' || order.reception_status === 'non_conforming') && (
              <DisputeThread orderId={order.id} />
            )}

            {/* Frais de livraison : seulement sur une commande issue d'un devis et pas encore payée */}
            {!isMyOrder && order.payment_status === 'pending' && order.status === 'pending' && (
              <div className="bg-white border border-slate-200 rounded-xl p-4">
                <label className="text-xs text-slate-500 block mb-1">{t('order.actions.feeLabel')}</label>
                <div className="flex gap-2">
                  <input type="number" min="0" defaultValue={order.delivery_fee || 0} id={`fee-${order.id}`}
                    className="flex-1 h-8 px-2 border border-slate-200 rounded text-sm" />
                  <Button size="sm" variant="outline" className="text-xs h-8" onClick={async () => {
                    const fee = parseFloat(document.getElementById(`fee-${order.id}`).value) || 0;
                    try { await ordersAPI.setDeliveryFee(order.id, fee); toast.success(t('order.actions.feeUpdated')); reload(); }
                    catch (e) { toast.error(e.response?.data?.detail || t('dispute.error')); }
                  }}>{t('order.actions.setFee')}</Button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

    </Layout>
  );
};

export default OrderDetailPage;