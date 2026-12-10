import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { adminAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { formatPrice, formatDate } from '../../lib/utils';
import { toast } from 'sonner';
import DisputeThread from '../orders/DisputeThread';
import { confirmDialog } from '../ui/confirm';

/** Litiges : les plus anciens d'abord ; décision motivée (remboursement total, partiel ou versement). */
const DisputesTab = () => {
  const tr = useTr();
  const [items, setItems] = useState([]);
  const [form, setForm] = useState({});
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => adminAPI.getDisputes().then((r) => setItems(r.data || [])).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  const f = (id) => form[id] || { decision: 'refund_partial', amount: '', note: '' };
  const set = (id, k, v) => setForm({ ...form, [id]: { ...f(id), [k]: v } });

  const resolve = async (d) => {
    const x = f(d.id);
    if (x.note.trim().length < 5) { toast.error(tr('Expliquez la décision (visible des deux parties)', 'Explain the decision')); return; }
    const body = { decision: x.decision, note: x.note.trim() };
    if (x.decision === 'refund_partial') body.refund_amount = parseFloat(x.amount);
    if (!(await confirmDialog(tr('Appliquer cette décision ? Elle est définitive.', 'Apply this decision? It is final.'), { danger: true }))) return;
    setBusy(true);
    try { await adminAPI.resolveDispute(d.id, body); toast.success(tr('Litige tranché', 'Dispute resolved')); load(); }
    catch (e) { toast.error(apiError(e, tr('Décision impossible', 'Could not resolve'))); }
    finally { setBusy(false); }
  };

  const open = items.filter((d) => d.status === 'open');
  return (
    <div className="space-y-4">
      <h2 className="font-bold">{tr('Litiges ouverts', 'Open disputes')} ({open.length})</h2>
      {open.length === 0 && <p className="text-sm text-slate-400">{tr('Aucun litige ouvert.', 'No open dispute.')}</p>}
      {open.map((d) => (
        <div key={d.id} className={`bg-white border rounded-xl p-5 space-y-3 ${d.age_days > 3 ? 'border-red-300' : 'border-slate-200'}`}>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Link to={`/orders/${d.order_id}`} className="font-mono text-accent">{d.order_number}</Link>
            <span>· {formatPrice(d.order_total)}</span>
            <span className={`text-xs px-2 py-0.5 rounded-full ${d.age_days > 3 ? 'bg-red-100 text-red-700' : 'bg-slate-100'}`}>{d.age_days} {tr('jours', 'days')}</span>
            {d.reception_status && <span className="text-xs text-slate-500">{tr('réception', 'receipt')} : {d.reception_status}</span>}
          </div>
          <p className="text-sm text-slate-700">{d.reason}{d.description && d.description !== d.reason ? ` — ${d.description}` : ''}</p>
          <details className="text-sm border rounded-lg p-2">
            <summary className="cursor-pointer text-accent">{tr('Médiation à trois', 'Three-way mediation')}</summary>
            <div className="mt-2"><DisputeThread disputeId={d.id} compact /></div>
          </details>
          <div className="grid sm:grid-cols-3 gap-2">
            {[['refund_full', 'Remboursement total', 'Full refund'], ['refund_partial', 'Remboursement partiel', 'Partial refund'], ['release', 'Payer le fournisseur', 'Pay the supplier']].map(([v, fr, en]) => (
              <label key={v} className={`border rounded-lg p-2 text-sm cursor-pointer ${f(d.id).decision === v ? 'border-primary bg-primary/5' : 'border-slate-200'}`}>
                <input type="radio" className="mr-2" checked={f(d.id).decision === v} onChange={() => set(d.id, 'decision', v)} />{tr(fr, en)}
              </label>
            ))}
          </div>
          {f(d.id).decision === 'refund_partial' && (
            <Input type="number" min="1" placeholder={tr('Montant à rembourser (XAF)', 'Amount to refund (XAF)')} value={f(d.id).amount} onChange={(e) => set(d.id, 'amount', e.target.value)} />
          )}
          <Textarea rows={2} placeholder={tr('Motif de la décision (envoyé aux deux parties)', 'Reason (sent to both parties)')} value={f(d.id).note} onChange={(e) => set(d.id, 'note', e.target.value)} />
          <Button disabled={busy} onClick={() => resolve(d)}>{tr('Trancher', 'Resolve')}</Button>
        </div>
      ))}
      {items.some((d) => d.status !== 'open') && (
        <details className="text-sm"><summary className="cursor-pointer text-slate-500">{tr('Litiges clos', 'Closed disputes')}</summary>
          <ul className="mt-2 divide-y">
            {items.filter((d) => d.status !== 'open').map((d) => (
              <li key={d.id} className="py-2 text-xs text-slate-600">{d.order_number} · {d.decision || d.status}{d.refund_amount ? ` · ${formatPrice(d.refund_amount)}` : ''} · {formatDate(d.resolved_at)} — {d.admin_note}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
};

export default DisputesTab;
