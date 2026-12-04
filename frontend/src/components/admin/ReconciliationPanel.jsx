import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { adminOpsAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { formatPrice } from '../../lib/utils';
import { toast } from 'sonner';

const KIND = {
  payment_mismatch: ['Paiement ≠ commandes', 'Payment ≠ orders'], payment_review: ['Paiement à vérifier', 'Payment to review'],
  payment_stale: ['Paiement en attente', 'Stale payment'], escrow_missing: ['Séquestre absent', 'Missing escrow'],
  escrow_mismatch: ['Séquestre ≠ commande', 'Escrow ≠ order'], escrow_overdue: ['Libération en retard', 'Release overdue'],
  payout_missing: ['Reversement absent', 'Missing payout'], refund_overdue: ['Remboursement en retard', 'Refund overdue'],
};

/** Rapprochement (A4.1, A4.2) : chaque écart reste affiché jusqu'à ce qu'un admin l'explique. */
export default function ReconciliationPanel() {
  const tr = useTr();
  const [d, setD] = useState(null);
  const [all, setAll] = useState(false);
  const [notes, setNotes] = useState({});
  const load = useCallback(() => adminOpsAPI.reconciliation(all).then((r) => setD(r.data)).catch(() => setD({ items: [], open: 0 })), [all]);
  useEffect(() => { load(); }, [load]);
  const resolve = async (key) => {
    try { await adminOpsAPI.resolve(key, notes[key].trim()); toast.success(tr('Écart expliqué', 'Gap explained')); load(); }
    catch (e) { toast.error(apiError(e, tr('Impossible', 'Failed'))); }
  };
  return (
    <section className="bg-white border border-slate-200 rounded-xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="font-bold">{tr('Rapprochement', 'Reconciliation')} {d && <span className={d.open ? 'text-red-600' : 'text-emerald-600'}>({d.open} {tr('écart(s)', 'gap(s)')}{d.open ? ` · ${formatPrice(d.open_amount)}` : ''})</span>}</h2>
        <label className="text-xs text-slate-500 flex items-center gap-1"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />{tr('Afficher les écarts expliqués', 'Show explained gaps')}</label>
      </div>
      {!d ? <p className="text-sm text-slate-400">…</p> : d.items.length === 0 ? (
        <p className="text-sm text-emerald-700">{tr('Paiements, séquestres, reversements et remboursements concordent.', 'Payments, escrow, payouts and refunds all match.')}</p>
      ) : (
        <ul className="divide-y text-sm">
          {d.items.map((i) => (
            <li key={i.key} className="py-3 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`text-xs px-2 py-0.5 rounded-full ${i.severity === 'high' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'}`}>{tr(...(KIND[i.kind] || [i.kind, i.kind]))}</span>
                {i.order_id ? <Link to={`/orders/${i.order_id}`} className="font-mono text-accent">{i.ref}</Link> : <span className="font-mono">{i.ref}</span>}
                <strong>{formatPrice(i.amount)}</strong>
              </div>
              <p className="text-slate-600">{i.detail}</p>
              {i.resolved ? <p className="text-xs text-emerald-700">✓ {i.note}</p> : (
                <div className="flex gap-2">
                  <Input placeholder={tr('Explication (ex. remboursé hors plateforme, réf. …)', 'Explanation')} value={notes[i.key] || ''} onChange={(e) => setNotes({ ...notes, [i.key]: e.target.value })} />
                  <Button size="sm" disabled={(notes[i.key] || '').trim().length < 3} onClick={() => resolve(i.key)}>{tr('Résolu', 'Resolved')}</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
