import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Star, Key, Warning } from '@phosphor-icons/react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '../ui/dialog';
import { orderFlowAPI, ordersAPI, reviewsV2API, supplierAPI } from '../../lib/api';
import { useTr, apiError, useLoc } from '../../lib/tr';
import { formatDate, formatPrice } from '../../lib/utils';
import { toast } from 'sonner';

const CRITERIA = [
  ['quality', 'Qualité', 'Quality'],
  ['conformity', 'Conformité à la commande', 'Matches the order'],
  ['delay', 'Respect des délais', 'On time'],
  ['communication', 'Communication', 'Communication'],
];

const Stars = ({ value, onChange }) => (
  <div className="flex gap-1">
    {[1, 2, 3, 4, 5].map((s) => (
      <button key={s} type="button" onClick={() => onChange(s)} aria-label={`${s}/5`}>
        <Star className={`w-6 h-6 ${s <= value ? 'text-yellow-500' : 'text-slate-200'}`} weight={s <= value ? 'fill' : 'regular'} />
      </button>
    ))}
  </div>
);

/**
 * Boutons d'action d'une commande. Le serveur décide de ce qui est possible (order.actions) :
 * l'interface n'affiche que ces boutons, chacun ouvrant un formulaire court.
 */
const OrderActions = ({ order, isBuyer, onChanged }) => {
  const { L } = useLoc();
  const tr = useTr();
  const navigate = useNavigate();
  const actions = order.actions || [];
  const [dialog, setDialog] = useState(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({});
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const open = (name, init = {}) => { setForm(init); setDialog(name); };

  const run = async (fn, okMsg) => {
    setBusy(true);
    try {
      const r = await fn();
      if (okMsg) toast.success(typeof okMsg === 'function' ? okMsg(r) : okMsg);
      setDialog(null);
      onChanged?.();
    } catch (e) {
      toast.error(apiError(e, tr('Action impossible', 'Action failed')));
    } finally { setBusy(false); }
  };

  const submitReview = () => run(async () => {
    const criteria = Object.fromEntries(CRITERIA.map(([k]) => [k, form[k]]));
    const items = (order.items || []).filter((i) => i.product_id);
    if (items.length) {
      for (const it of items) {
        try {
          await reviewsV2API.create({ order_id: order.id, product_id: it.product_id, criteria, comment: form.comment || '' });
        } catch (e) { if (e?.response?.status !== 400) throw e; } // déjà noté : on continue
      }
    } else {
      const avg = Math.round(Object.values(criteria).reduce((a, b) => a + b, 0) / 4);
      await supplierAPI.rateSupplier(order.supplier_id, {
        supplier_id: order.supplier_id, order_id: order.id, rating: avg,
        communication_rating: criteria.communication, quality_rating: criteria.quality,
        delivery_rating: criteria.delay, comment: form.comment || '',
      });
    }
  }, tr('Merci pour votre avis !', 'Thanks for your review!'));

  const reviewReady = CRITERIA.every(([k]) => form[k] > 0);
  const showCode = isBuyer && order.delivery_code;

  if (!actions.length && !showCode && !order.is_late) return null;

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
      <h2 className="font-semibold text-sm text-slate-700">{tr('Que faire maintenant ?', 'What next?')}</h2>

      {order.is_late && (
        <p className="text-xs text-orange-700 bg-orange-50 border border-orange-200 rounded-lg p-2 flex gap-2">
          <Warning className="w-4 h-4 flex-shrink-0" />
          {isBuyer
            ? tr("L'expédition est en retard : vous pouvez annuler et être remboursé.", 'Shipment is late: you may cancel for a refund.')
            : tr(`Expédition attendue avant le ${formatDate(order.ship_by)}.`, `Shipment was due by ${formatDate(order.ship_by)}.`)}
        </p>
      )}

      {showCode && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
          <p className="text-xs text-amber-800 flex items-center gap-1.5 font-medium"><Key className="w-4 h-4" />
            {tr('Code de réception', 'Delivery code')}</p>
          <p className="font-mono text-2xl font-bold tracking-[0.3em] text-amber-900 mt-1">{order.delivery_code}</p>
          <p className="text-xs text-amber-700 mt-1">
            {tr("Donnez-le au livreur seulement après avoir vérifié la marchandise. Ne le communiquez jamais par téléphone ou message.",
                'Give it to the courier only after checking the goods. Never share it by phone or message.')}
          </p>
        </div>
      )}

      {!isBuyer && order.supplier_net != null && order.status === 'pending' && (
        <p className="text-xs text-slate-500">
          {tr('Vous recevrez', 'You will receive')} <strong>{formatPrice(order.supplier_net)}</strong>{' '}
          {tr(`(commission AfriSupply ${order.commission_rate} % déduite)`, `(AfriSupply ${order.commission_rate}% fee deducted)`)}
        </p>
      )}

      <div className="space-y-2">
        {actions.includes('pay') && (
          <Button className="w-full bg-accent hover:bg-accent-hover" onClick={() => navigate(`/checkout?order=${order.id}`)}>
            {tr('Payer cette commande', 'Pay this order')}
          </Button>
        )}
        {actions.includes('accept') && (
          <Button className="w-full" disabled={busy}
            onClick={() => run(() => orderFlowAPI.accept(order.id), tr('Commande acceptée', 'Order accepted'))}>
            {tr('Accepter la commande', 'Accept order')}
          </Button>
        )}
        {actions.includes('prepared') && (
          <Button className="w-full" variant="outline" disabled={busy}
            onClick={() => run(() => ordersAPI.markPrepared(order.id), tr('Acheteur prévenu : commande prête', 'Buyer notified: order ready'))}>
            {tr('Signaler la commande préparée', 'Mark order as prepared')}
          </Button>
        )}
        {actions.includes('ship') && (
          <Button className="w-full" onClick={() => open('ship', { carrier: '', tracking_number: '' })}>
            {tr('Marquer comme expédiée', 'Mark as shipped')}
          </Button>
        )}
        {actions.includes('deliver') && (
          <Button className="w-full bg-green-600 hover:bg-green-700 text-white" onClick={() => open('deliver', { code: '' })}>
            {tr('Livrer (code du client)', 'Deliver (customer code)')}
          </Button>
        )}
        {actions.includes('receive') && (
          <Button className="w-full bg-green-600 hover:bg-green-700 text-white" onClick={() => open('receive', { status: 'conforming', note: '' })}>
            {tr('Confirmer la réception', 'Confirm receipt')}
          </Button>
        )}
        {actions.includes('review') && (
          <Button variant="outline" className="w-full" onClick={() => open('review', { comment: '' })}>
            <Star className="w-4 h-4 mr-1.5" />{tr('Noter le fournisseur', 'Rate the supplier')}
          </Button>
        )}
        {actions.includes('reorder') && (
          <Button variant="outline" className="w-full" disabled={busy}
            onClick={() => run(async () => {
              const r = await orderFlowAPI.reorder(order.id);
              if (r.data.unavailable?.length) toast.message(tr('Indisponibles : ', 'Unavailable: ') + r.data.unavailable.join(', '));
              if (r.data.added?.length) navigate('/cart');
              return r;
            }, (r) => tr(`${r.data.added.length} article(s) ajouté(s) au panier`, `${r.data.added.length} item(s) added to cart`))}>
            {tr('Commander à nouveau', 'Order again')}
          </Button>
        )}
        {actions.includes('stockout') && (
          <Button variant="outline" className="w-full text-xs"
            onClick={() => open('stockout', Object.fromEntries((order.items || []).filter((i) => i.product_id).map((i) => [i.product_id, i.quantity])))}>
            {tr('Signaler une rupture partielle', 'Report a partial stock-out')}
          </Button>
        )}
        {actions.includes('cancel') && (
          <Button variant="outline" className="w-full text-red-600 border-red-200 hover:bg-red-50 text-xs" onClick={() => open('cancel', { reason: '' })}>
            {tr('Annuler la commande', 'Cancel order')}
          </Button>
        )}
      </div>

      {/* Expédition */}
      <Dialog open={dialog === 'ship'} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{tr('Expédition', 'Shipment')}</DialogTitle>
            <DialogDescription>{tr("L'acheteur est prévenu et reçoit son code de réception.", 'The buyer is notified and gets the delivery code.')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div><Label>{tr('Transporteur', 'Carrier')}</Label>
              <Input className="mt-1" value={form.carrier || ''} onChange={(e) => set('carrier', e.target.value)}
                placeholder={tr('Ex. Express Union, livraison propre…', 'e.g. own vehicle, courier…')} /></div>
            <div><Label>{tr('N° de suivi (facultatif)', 'Tracking number (optional)')}</Label>
              <Input className="mt-1" value={form.tracking_number || ''} onChange={(e) => set('tracking_number', e.target.value)} /></div>
            <Button className="w-full" disabled={busy || (form.carrier || '').trim().length < 2}
              onClick={() => run(() => orderFlowAPI.ship(order.id, { carrier: form.carrier.trim(), tracking_number: form.tracking_number?.trim() || null }),
                tr('Commande expédiée', 'Order shipped'))}>{tr('Confirmer', 'Confirm')}</Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Livraison par code */}
      <Dialog open={dialog === 'deliver'} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{tr('Code de réception', 'Delivery code')}</DialogTitle>
            <DialogDescription>{tr("Le client vous donne ce code à 6 chiffres quand il a vérifié la marchandise.", 'The customer gives you this 6-digit code once the goods are checked.')}</DialogDescription>
          </DialogHeader>
          <Input inputMode="numeric" maxLength={6} className="text-center font-mono text-2xl tracking-[0.4em]"
            value={form.code || ''} onChange={(e) => set('code', e.target.value.replace(/\D/g, ''))} />
          <Button className="w-full" disabled={busy || (form.code || '').length !== 6}
            onClick={() => run(() => orderFlowAPI.deliver(order.id, form.code), tr('Livraison enregistrée', 'Delivery recorded'))}>
            {tr('Valider la livraison', 'Confirm delivery')}</Button>
        </DialogContent>
      </Dialog>

      {/* Réception */}
      <Dialog open={dialog === 'receive'} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{tr('Réception de la marchandise', 'Receiving the goods')}</DialogTitle>
            <DialogDescription>{tr("Si tout est conforme, le fournisseur est payé. Sinon, l'équipe AfriSupply arbitre et vous rembourse ce qui est dû.", 'If everything matches, the supplier gets paid. Otherwise AfriSupply mediates and refunds what is due.')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            {[['conforming', 'Tout est conforme', 'Everything matches'],
              ['partial', 'Livraison incomplète', 'Partly delivered'],
              ['non_conforming', 'Non conforme (qualité, produit différent…)', 'Not as ordered']].map(([v, fr, en]) => (
              <label key={v} className={`flex items-center gap-2 border rounded-lg p-3 cursor-pointer text-sm ${form.status === v ? 'border-primary bg-primary/5' : 'border-slate-200'}`}>
                <input type="radio" name="rcv" checked={form.status === v} onChange={() => set('status', v)} />{tr(fr, en)}
              </label>
            ))}
            {form.status !== 'conforming' && (
              <Textarea rows={3} value={form.note || ''} onChange={(e) => set('note', e.target.value)}
                placeholder={tr('Décrivez le problème (quantités manquantes, défauts…)', 'Describe the issue')} />
            )}
            <Button className="w-full" disabled={busy || (form.status !== 'conforming' && (form.note || '').trim().length < 5)}
              onClick={() => run(() => orderFlowAPI.receive(order.id, form.status, form.note?.trim() || null),
                form.status === 'conforming' ? tr('Merci ! Le fournisseur va être payé.', 'Thanks! The supplier will be paid.')
                  : tr("Réclamation ouverte : l'équipe revient vers vous.", 'Claim opened: the team will get back to you.'))}>
              {tr('Envoyer', 'Submit')}</Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Rupture partielle */}
      <Dialog open={dialog === 'stockout'} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{tr('Rupture partielle', 'Partial stock-out')}</DialogTitle>
            <DialogDescription>{tr("Indiquez les quantités que vous pouvez réellement livrer. L'acheteur est remboursé de la différence.", 'Enter the quantities you can actually deliver. The buyer is refunded the difference.')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            {(order.items || []).filter((i) => i.product_id).map((i) => (
              <div key={i.product_id} className="flex items-center justify-between gap-3 text-sm">
                <span className="flex-1 truncate">{L(i, 'product_name')} <span className="text-slate-400">/ {i.quantity}</span></span>
                <Input type="number" min={0} max={i.quantity} className="w-24" value={form[i.product_id] ?? i.quantity}
                  onChange={(e) => set(i.product_id, Math.max(0, Math.min(i.quantity, parseInt(e.target.value || '0', 10))))} />
              </div>
            ))}
            <Button className="w-full" disabled={busy}
              onClick={() => run(() => orderFlowAPI.stockout(order.id, (order.items || []).filter((i) => i.product_id)
                .map((i) => ({ product_id: i.product_id, available_quantity: form[i.product_id] ?? i.quantity }))),
                tr('Quantités mises à jour, acheteur remboursé de la différence', 'Quantities updated, buyer refunded'))}>
              {tr('Confirmer', 'Confirm')}</Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Annulation */}
      <Dialog open={dialog === 'cancel'} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{tr('Annuler la commande', 'Cancel order')}</DialogTitle>
            <DialogDescription>{order.payment_status === 'paid'
              ? tr("Le montant payé est remboursé intégralement.", 'The amount paid is fully refunded.')
              : tr("Aucun paiement n'a été fait.", 'No payment was made.')}</DialogDescription>
          </DialogHeader>
          <Textarea rows={3} value={form.reason || ''} onChange={(e) => set('reason', e.target.value)}
            placeholder={tr("Motif de l'annulation", 'Reason for cancelling')} />
          <Button variant="destructive" className="w-full" disabled={busy || (form.reason || '').trim().length < 3}
            onClick={() => run(() => orderFlowAPI.cancel(order.id, form.reason.trim()), tr('Commande annulée', 'Order cancelled'))}>
            {tr("Confirmer l'annulation", 'Confirm cancellation')}</Button>
        </DialogContent>
      </Dialog>

      {/* Avis */}
      <Dialog open={dialog === 'review'} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{tr('Votre avis', 'Your review')}</DialogTitle>
            <DialogDescription>{tr('Votre note aide les autres acheteurs à choisir.', 'Your rating helps other buyers choose.')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            {CRITERIA.map(([k, fr, en]) => (
              <div key={k} className="flex items-center justify-between gap-3">
                <span className="text-sm text-slate-600">{tr(fr, en)}</span>
                <Stars value={form[k] || 0} onChange={(v) => set(k, v)} />
              </div>
            ))}
            <Textarea rows={3} value={form.comment || ''} onChange={(e) => set('comment', e.target.value)}
              placeholder={tr('Commentaire (facultatif)', 'Comment (optional)')} />
            <Button className="w-full bg-accent hover:bg-accent-hover" disabled={busy || !reviewReady} onClick={submitReview}>
              {tr("Publier l'avis", 'Post review')}</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default OrderActions;
