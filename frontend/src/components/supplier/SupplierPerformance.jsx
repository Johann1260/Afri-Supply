import React, { useEffect, useState } from 'react';
import { supplierAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { toast } from 'sonner';

const LABELS = {
  acceptance_rate:   ['Commandes acceptées', 'Orders accepted', "Acceptez ou refusez chaque commande sous 48 h, même pour dire non.", 'Accept or decline each order within 48 h, even to say no.'],
  on_time_rate:      ['Expédiées à temps', 'Shipped on time', "Annoncez un délai réaliste dans vos fiches produits : il fixe la date d'expédition promise.", 'Set a realistic lead time on your listings: it sets the promised shipping date.'],
  cancel_rate:       ['Annulées par vous', 'Cancelled by you', 'Tenez vos stocks à jour pour ne pas annuler faute de marchandise.', 'Keep stock levels up to date so you never cancel for lack of goods.'],
  dispute_rate:      ['Commandes en litige', 'Orders in dispute', 'Photos au départ, description fidèle et réponse rapide aux messages évitent la plupart des litiges.', 'Photos at dispatch, accurate descriptions and quick replies avoid most disputes.'],
  rfq_response_rate: ['Demandes de devis traitées', 'Quote requests handled', 'Répondez ou déclinez chaque invitation : un refus motivé compte aussi.', 'Answer or decline every invitation: a reasoned refusal counts too.'],
  quote_win_rate:    ['Devis gagnés', 'Quotes won', 'Joignez vos certificats, tenez un délai réaliste et répondez aux questions des acheteurs.', 'Attach your certificates, keep realistic lead times and answer buyers’ questions.'],
};
const TONE = { good: 'bg-emerald-50 border-emerald-200 text-emerald-700', warn: 'bg-amber-50 border-amber-200 text-amber-700',
               bad: 'bg-red-50 border-red-200 text-red-700', none: 'bg-slate-50 border-slate-200 text-slate-500' };

/** Tableau de bord de performance du fournisseur (logigramme F6.4). */
export default function SupplierPerformance() {
  const tr = useTr();
  const [days, setDays] = useState(90);
  const [d, setD] = useState(null);
  useEffect(() => {
    supplierAPI.getPerformance(days).then((r) => setD(r.data))
      .catch((e) => toast.error(apiError(e, tr('Indicateurs indisponibles', 'Metrics unavailable'))));
  }, [days, tr]);
  if (!d) return <div className="h-40 bg-slate-100 rounded-xl animate-pulse" />;
  const fmt = (v, unit = ' %') => (v === null || v === undefined ? '—' : `${v}${unit}`);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          {d.orders} {tr('commandes', 'orders')} · {d.buyers} {tr('acheteurs', 'buyers')}
          {d.rating ? ` · ${tr('note', 'rating')} ${d.rating}/5 (${d.reviews})` : ''}
        </p>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))}
                className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm">
          {[30, 90, 180, 365].map((n) => <option key={n} value={n}>{n} {tr('derniers jours', 'last days')}</option>)}
        </select>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {d.indicators.map((i) => {
          const [fr, en, tipFr, tipEn] = LABELS[i.key];
          const tip = tr(tipFr, tipEn);
          return (
            <div key={i.key} className={`border rounded-xl p-4 ${TONE[i.level]}`}>
              <p className="text-sm font-medium">{tr(fr, en)}</p>
              <p className="text-3xl font-bold mt-1">{fmt(i.value)}</p>
              <p className="text-xs mt-1">
                {tr('Objectif', 'Target')} {i.higher_is_better ? '≥' : '≤'} {i.target} %
              </p>
              {i.level !== 'good' && i.level !== 'none' && <p className="text-xs mt-2 text-slate-600">{tip}</p>}
            </div>
          );
        })}
        <div className="border rounded-xl p-4 bg-white border-slate-200">
          <p className="text-sm font-medium">{tr('Délai médian d’acceptation', 'Median time to accept')}</p>
          <p className="text-3xl font-bold mt-1">{fmt(d.median_accept_hours, ' h')}</p>
          <p className="text-xs mt-1 text-slate-500">{tr('Acheteurs fidèles', 'Repeat buyers')} : {fmt(d.repeat_buyer_rate)}</p>
        </div>
        <div className="border rounded-xl p-4 bg-white border-slate-200">
          <p className="text-sm font-medium">{tr('Vues de vos produits', 'Product views')}</p>
          <p className="text-3xl font-bold mt-1">{d.product_views ?? '—'}</p>
          <p className="text-xs mt-1 text-slate-500">
            {d.viewed_products ?? 0} {tr('produits consultés', 'products viewed')} · {tr('commandes / vues', 'orders / views')} : {fmt(d.views_to_orders)}
          </p>
          <p className="text-xs mt-1 text-slate-500">{tr('Devis envoyés', 'Quotes sent')} : {d.quotes_sent ?? 0} · {tr('gagnés', 'won')} : {d.quotes_won ?? 0}</p>
        </div>
      </div>
      <p className="text-xs text-slate-500">
        {tr("Ces indicateurs comptent pour vos badges et pour l'ordre d'affichage de vos produits.",
            'These metrics count towards your badges and how your products are ranked.')}
      </p>
    </div>
  );
}
