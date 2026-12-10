import React, { useState } from 'react';
import { Flag, Clock, FileText, Seal } from '@phosphor-icons/react';
import { Button } from '../ui/button';
import { Textarea } from '../ui/textarea';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '../ui/dialog';
import { reviewsV2API, extrasAPI } from '../../lib/api';
import { useAuth } from '../../context/AuthContext';
import { useTr, useLoc, apiError } from '../../lib/tr';
import { formatPrice, formatDate } from '../../lib/utils';
import { toast } from 'sonner';

const promoActive = (p) => {
  if (p.promo_price == null || !p.promo_ends_at) return false;
  const now = Date.now();
  return (!p.promo_starts_at || new Date(p.promo_starts_at).getTime() <= now) && new Date(p.promo_ends_at).getTime() > now;
};

/** Même règle que le serveur (services/pricing.py) : promo active, sinon meilleur palier, sinon prix de base. */
export const unitPriceFor = (p, qty) => {
  if (promoActive(p)) return Number(p.promo_price);
  let best = Number(p.price);
  (p.price_tiers || []).forEach((t) => { if (qty >= t.min_qty && Number(t.price) < best) best = Number(t.price); });
  return best;
};

/** Bloc prix : promotion, paliers dégressifs côte à côte, délai, normes et fiches techniques. */
export const PriceBlock = ({ product: p, quantity, t, onPick }) => {
  const { tr, u: unitOf } = useLoc();
  const promo = promoActive(p);
  const unit = unitPriceFor(p, quantity);
  const u = unitOf(p.unit || 'unité');
  // Paliers : le prix de base dès la quantité minimale, puis chaque palier du fournisseur
  const tiers = [{ min_qty: p.min_order_quantity || 1, price: Number(p.price) },
    ...(p.price_tiers || []).map((x) => ({ min_qty: Number(x.min_qty), price: Number(x.price) }))]
    .sort((x, y) => x.min_qty - y.min_qty);
  let active = 0;
  tiers.forEach((x, i) => { if (quantity >= x.min_qty) active = i; });
  const showTiers = !promo && tiers.length > 1;
  return (
    <div className="mb-5 space-y-3">
      <div className="rounded-xl bg-gradient-to-br from-orange-50 to-rose-50/60 border border-orange-100 p-4">
        {showTiers ? (
          <div className={`grid gap-1 sm:gap-2 grid-cols-1 ${tiers.length >= 4 ? 'sm:grid-cols-4' : tiers.length === 3 ? 'sm:grid-cols-3' : 'sm:grid-cols-2'}`} data-testid="price-tiers">
            {tiers.map((x, i) => {
              const next = tiers[i + 1];
              const range = next ? `${x.min_qty} – ${next.min_qty - 1} ${u}` : `≥ ${x.min_qty} ${u}`;
              const on = i === active;
              return (
                <button key={x.min_qty} type="button" disabled={!onPick} onClick={() => onPick?.(x.min_qty)}
                  title={onPick ? tr(`Commander ${x.min_qty} ${u}`, `Order ${x.min_qty} ${u}`) : undefined}
                  className={`text-left flex sm:block items-baseline justify-between gap-3 rounded-lg px-3 py-1.5 sm:py-2 transition-colors disabled:cursor-default ${on ? 'bg-white shadow-sm ring-1 ring-accent/40' : onPick ? 'hover:bg-white/70' : ''}`}>
                  <span className="block text-xs text-slate-500">{range}</span>
                  <span className={`block font-heading font-bold leading-tight whitespace-nowrap ${on ? 'text-accent text-xl sm:text-2xl' : 'text-slate-900 text-base sm:text-xl'}`}>{formatPrice(x.price)}</span>
                </button>
              );
            })}
          </div>
        ) : (
          <div>
            {promo && <span className="inline-block text-xs font-bold bg-accent text-white px-2 py-0.5 rounded mb-1.5">
              {tr('Promo', 'Sale')} −{Math.round((1 - p.promo_price / p.price) * 100)} % · {tr("jusqu'au", 'until')} {formatDate(p.promo_ends_at)}</span>}
            <p className="font-heading font-bold text-3xl text-accent leading-tight">
              {formatPrice(unit)}
              <span className="text-sm font-normal text-slate-500"> / {u}</span>
              {unit < Number(p.price) && <span className="ml-2 text-base font-normal text-slate-400 line-through">{formatPrice(p.price)}</span>}
            </p>
          </div>
        )}
        <p className="text-xs text-slate-600 mt-2">
          {t('products.minOrder')} <strong>{p.min_order_quantity} {u}</strong>
          {showTiers && <> · {tr('prix unitaire selon la quantité commandée', 'unit price depends on quantity')}</>}
        </p>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-600">
        <span className="inline-flex items-center gap-1"><Clock className="w-4 h-4 text-slate-400" />{tr(`Expédié sous ${p.lead_time_days ?? 3} j après acceptation`, `Ships within ${p.lead_time_days ?? 3} days of acceptance`)}</span>
        {p.norms && <span className="inline-flex items-center gap-1"><Seal className="w-4 h-4 text-slate-400" />{p.norms}</span>}
      </div>
      {(p.documents || []).length > 0 && (
        <ul className="text-sm space-y-1">
          {p.documents.map((d) => (
            <li key={d}><a href={d} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent hover:underline">
              <FileText className="w-4 h-4" />{decodeURIComponent(d.split('/').pop())}</a></li>
          ))}
        </ul>
      )}
    </div>
  );
};

const REASONS = [['counterfeit', 'Contrefaçon', 'Counterfeit'], ['misleading', 'Annonce trompeuse', 'Misleading listing'],
  ['prohibited', 'Produit interdit', 'Prohibited item'], ['price', 'Prix abusif', 'Price gouging'], ['other', 'Autre', 'Other']];

/** Signaler une annonce (connecté uniquement). */
export const ReportProduct = ({ productId }) => {
  const tr = useTr();
  const { isAuthenticated } = useAuth();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('misleading');
  const [details, setDetails] = useState('');
  const [busy, setBusy] = useState(false);
  if (!isAuthenticated) return null;
  const send = async () => {
    setBusy(true);
    try { await reviewsV2API.reportProduct(productId, { reason, details: details.trim() }); toast.success(tr('Merci, notre équipe va vérifier.', 'Thanks, our team will review it.')); setOpen(false); }
    catch (e) { toast.error(apiError(e, tr('Signalement impossible', 'Could not report'))); }
    finally { setBusy(false); }
  };
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-red-600">
        <Flag className="w-3.5 h-3.5" />{tr('Signaler cette annonce', 'Report this listing')}</button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>{tr('Signaler cette annonce', 'Report this listing')}</DialogTitle>
            <DialogDescription>{tr('Le fournisseur ne voit pas qui a signalé.', 'The supplier does not see who reported.')}</DialogDescription></DialogHeader>
          <div className="space-y-2">
            {REASONS.map(([v, fr, en]) => (
              <label key={v} className="flex items-center gap-2 text-sm"><input type="radio" checked={reason === v} onChange={() => setReason(v)} />{tr(fr, en)}</label>
            ))}
            <Textarea rows={3} placeholder={tr('Détails (facultatif)', 'Details (optional)')} value={details} onChange={(e) => setDetails(e.target.value)} />
            <Button className="w-full" disabled={busy} onClick={send}>{tr('Envoyer', 'Send')}</Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
};

const CRIT = { quality: ['Qualité', 'Quality'], conformity: ['Conformité', 'As described'], delay: ['Délai', 'Timeliness'], communication: ['Communication', 'Communication'] };

/** Détail d'un avis : critères et réponse publique du fournisseur (qui peut répondre une fois). */
export const ReviewExtras = ({ review, onReplied }) => {
  const tr = useTr();
  const { user } = useAuth();
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const crit = Object.entries(review.criteria || {});
  const canReply = user?.id && String(review.supplier_id) === String(user.id) && !review.supplier_reply;
  const send = async () => {
    setBusy(true);
    try { const r = await reviewsV2API.reply(review.id, text.trim()); onReplied?.(r.data); setText(''); }
    catch (e) { toast.error(apiError(e, tr('Réponse impossible', 'Could not reply'))); }
    finally { setBusy(false); }
  };
  // U.19 : signaler un avis (propos injurieux, faux avis, coordonnées…) à l'équipe
  const canReport = user?.id && String(review.user_id) !== String(user.id);
  const report = async () => {
    const reason = window.prompt(tr('Pourquoi signalez-vous cet avis ? (faux avis, propos injurieux…)', 'Why are you reporting this review?'), tr('Faux avis', 'Fake review'));
    if (!reason || reason.trim().length < 2) return;
    try { await extrasAPI.report({ kind: 'review', target_id: review.id, reason: reason.trim().slice(0, 80) }); toast.success(tr("Merci, l'équipe AfriSupply va examiner cet avis.", 'Thanks, the team will review it.')); }
    catch (e) { toast.error(apiError(e, tr('Signalement impossible', 'Could not report'))); }
  };
  return (
    <>
      {canReport && (
        <button type="button" onClick={report} className="text-xs text-slate-400 hover:text-red-500 underline float-right" data-testid="report-review">
          {tr('Signaler', 'Report')}
        </button>
      )}
      {crit.length > 0 && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 mb-2">
          {crit.map(([k, v]) => <span key={k}>{tr(...(CRIT[k] || [k, k]))} : <strong className="text-slate-700">{v}/5</strong></span>)}
        </div>
      )}
      {review.supplier_reply && (
        <div className="mt-3 ml-4 pl-3 border-l-2 border-primary/30 text-sm">
          <p className="text-xs font-semibold text-slate-500">{tr('Réponse du fournisseur', 'Supplier reply')}</p>
          <p className="text-slate-600">{review.supplier_reply}</p>
        </div>
      )}
      {canReply && (
        <div className="mt-3 flex gap-2">
          <Textarea rows={2} placeholder={tr('Répondre publiquement (une seule fois)', 'Reply publicly (once)')} value={text} onChange={(e) => setText(e.target.value)} />
          <Button size="sm" disabled={busy || text.trim().length < 2} onClick={send}>{tr('Répondre', 'Reply')}</Button>
        </div>
      )}
    </>
  );
};
