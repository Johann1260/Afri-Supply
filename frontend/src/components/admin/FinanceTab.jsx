import React, { useCallback, useEffect, useState } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { adminFinanceAPI, extrasAPI } from '../../lib/api';
import { useAuth } from '../../context/AuthContext';
import { useTr, apiError, useLoc } from '../../lib/tr';
import { formatPrice, formatDate } from '../../lib/utils';
import { toast } from 'sonner';
import ReconciliationPanel from './ReconciliationPanel';
import CommissionSchedule from './CommissionSchedule';
import { confirmDialog } from '../ui/confirm';

const BATCH = { draft: ['À approuver', 'To approve'], approved: ['Approuvé, à payer', 'Approved, to pay'], paid: ['Payé', 'Paid'], cancelled: ['Annulé', 'Cancelled'] };

/** Finances : commission, sommes dues, lots de reversement (deux signatures), virements entrants. */
const FinanceTab = () => {
  const { L } = useLoc();
  const tr = useTr();
  const { user } = useAuth();
  const [sum, setSum] = useState(null);
  const [com, setCom] = useState(null);
  const [due, setDue] = useState([]);
  const [batches, setBatches] = useState([]);
  const [transfers, setTransfers] = useState([]);
  const [sel, setSel] = useState({});
  const [refs, setRefs] = useState({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    adminFinanceAPI.summary().then((r) => setSum(r.data)).catch(() => {});
    adminFinanceAPI.commission().then((r) => setCom(r.data)).catch(() => {});
    adminFinanceAPI.payouts().then((r) => setDue(r.data || [])).catch(() => {});
    adminFinanceAPI.batches().then((r) => setBatches(r.data || [])).catch(() => {});
    adminFinanceAPI.pendingTransfers().then((r) => setTransfers(r.data || [])).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);

  const act = async (fn, ok) => {
    setBusy(true);
    try { await fn(); toast.success(ok); setSel({}); load(); }
    catch (e) { toast.error(apiError(e, tr('Action impossible', 'Action failed'))); }
    finally { setBusy(false); }
  };
  const chosen = Object.keys(sel).filter((k) => sel[k]);
  const chosenTotal = due.filter((p) => sel[p.id]).reduce((s, p) => s + p.net, 0);

  return (
    <div className="space-y-8">
      {sum && (
        <section className="rounded-xl border-2 border-accent/40 bg-accent/5 p-5 grid sm:grid-cols-3 gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-accent">{tr('Commission à valider', 'Commission to validate')}</p>
            <p className="font-heading font-black text-3xl text-slate-900 mt-1">{formatPrice(sum.commission_to_validate ?? 0)}</p>
            <p className="text-xs text-slate-500 mt-1">{tr('Commission des commandes passées pas encore encaissée', 'Commission on placed orders not yet earned')}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500">{tr('Commission sur toutes les commandes passées', 'Commission on all orders placed')}</p>
            <p className="font-bold text-xl text-slate-900 mt-1">{formatPrice(sum.commission_all_orders ?? 0)}</p>
            <p className="text-xs text-slate-400">{sum.orders_placed ?? 0} {tr('commandes, hors annulées et remboursées', 'orders, excluding cancelled and refunded')}</p>
          </div>
          <div>
            <p className="text-xs text-slate-500">{tr('Déjà encaissée', 'Already earned')}</p>
            <p className="font-bold text-xl text-emerald-700 mt-1">{formatPrice(sum.commission_earned ?? 0)}</p>
            <p className="text-xs text-slate-400">{tr('Reversements fournisseurs créés', 'Supplier payouts created')}</p>
          </div>
        </section>
      )}

      {sum && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[[tr('En séquestre', 'In escrow'), sum.escrowed, `${sum.escrowed_orders} ${tr('commandes', 'orders')}`],
            [tr('À reverser', 'Payouts due'), sum.payouts_due, ''],
            [tr('Commissions encaissées', 'Fees earned'), sum.commission_earned, ''],
            [tr('Remboursements à faire', 'Refunds pending'), sum.refunds_pending, '']].map(([l, v, s]) => (
            <div key={l} className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs text-slate-500">{l}</p><p className="font-bold text-lg">{formatPrice(v)}</p>{s && <p className="text-xs text-slate-400">{s}</p>}
            </div>
          ))}
        </div>
      )}

      {/* Virements bancaires entrants */}
      <section className="bg-white border border-slate-200 rounded-xl p-5">
        <h2 className="font-bold mb-3">{tr('Virements bancaires à confirmer', 'Bank transfers to confirm')} ({transfers.length})</h2>
        {transfers.length === 0 ? <p className="text-sm text-slate-400">{tr('Aucun.', 'None.')}</p> : (
          <ul className="divide-y text-sm">
            {transfers.map((t) => (
              <li key={t.id} className="py-3 flex flex-wrap items-center gap-3">
                <div className="flex-1 min-w-[200px]"><p className="font-mono">{t.reference} · <strong>{formatPrice(t.amount)}</strong></p>
                  <p className="text-xs text-slate-500">{t.buyer_name} · {tr('expire', 'expires')} {formatDate(t.expires_at)}</p></div>
                <Input className="w-48" placeholder={tr('Réf. bancaire reçue', 'Bank reference')} value={refs[t.id] || ''} onChange={(e) => setRefs({ ...refs, [t.id]: e.target.value })} />
                <Button size="sm" disabled={busy || (refs[t.id] || '').trim().length < 3}
                  onClick={() => act(() => adminFinanceAPI.confirmTransfer(t.id, refs[t.id].trim()), tr('Virement confirmé, commandes créées', 'Transfer confirmed'))}>
                  {tr('Fonds reçus', 'Funds received')}</Button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Sommes dues → lot */}
      <section className="bg-white border border-slate-200 rounded-xl p-5">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
          <h2 className="font-bold">{tr('Reversements dus aux fournisseurs', 'Payouts due to suppliers')} ({due.length})</h2>
          <Button size="sm" disabled={busy || !chosen.length} onClick={() => act(() => adminFinanceAPI.createBatch(chosen), tr('Lot créé : un autre admin doit l\'approuver', 'Batch created: another admin must approve'))}>
            {tr(`Créer un lot (${chosen.length}) · ${formatPrice(chosenTotal)}`, `Create batch (${chosen.length}) · ${formatPrice(chosenTotal)}`)}</Button>
        </div>
        {due.length === 0 ? <p className="text-sm text-slate-400">{tr('Rien à reverser.', 'Nothing due.')}</p> : (
          <div className="overflow-x-auto"><table className="w-full text-sm min-w-[640px]">
            <thead className="text-xs text-slate-500"><tr>
              <th className="text-left py-1"><input type="checkbox" checked={chosen.length === due.length} onChange={(e) => setSel(Object.fromEntries(due.map((p) => [p.id, e.target.checked])))} /></th>
              <th className="text-left">{tr('Commande', 'Order')}</th><th className="text-left">{tr('Fournisseur', 'Supplier')}</th>
              <th className="text-left">{tr('Coordonnées', 'Payout to')}</th><th className="text-right">{tr('Net', 'Net')}</th></tr></thead>
            <tbody className="divide-y">
              {due.map((p) => (
                <tr key={p.id}>
                  <td className="py-2"><input type="checkbox" checked={!!sel[p.id]} onChange={(e) => setSel({ ...sel, [p.id]: e.target.checked })} /></td>
                  <td className="font-mono text-xs">{p.order_number}</td><td>{p.supplier_name}</td>
                  <td className="text-xs">{p.payout_details ? (p.payout_details.method === 'mobile_money'
                    ? `${p.payout_details.network} ${p.payout_details.phone_number}` : `${p.payout_details.bank_name} ${p.payout_details.account_number}`)
                    : <span className="text-orange-600">{tr('non renseignées', 'missing')}</span>}</td>
                  <td className="text-right font-medium">{formatPrice(p.net)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </section>

      {/* Lots */}
      <section className="bg-white border border-slate-200 rounded-xl p-5">
        <h2 className="font-bold mb-1">{tr('Lots de reversement', 'Payout batches')}</h2>
        <p className="text-xs text-slate-500 mb-3">{tr("Un lot est préparé par un admin et approuvé par un autre avant paiement.", 'A batch is prepared by one admin and approved by another before payment.')}</p>
        {batches.length === 0 ? <p className="text-sm text-slate-400">{tr('Aucun lot.', 'No batch.')}</p> : (
          <ul className="divide-y text-sm">
            {batches.map((b) => (
              <li key={b.id} className="py-3 flex flex-wrap items-center gap-3">
                <div className="flex-1 min-w-[200px]">
                  <p><span className="font-mono text-xs">{b.id.slice(0, 8).toUpperCase()}</span> · <strong>{formatPrice(b.total)}</strong> · {b.count} {tr('versements', 'payouts')}</p>
                  <p className="text-xs text-slate-500">{tr(...(BATCH[b.status] || [b.status, b.status]))} · {formatDate(b.created_at)}{b.reference ? ` · ${b.reference}` : ''}</p>
                </div>
                {b.status === 'draft' && b.created_by !== user?.id && (
                  <Button size="sm" disabled={busy} onClick={() => act(() => adminFinanceAPI.approveBatch(b.id), tr('Lot approuvé', 'Batch approved'))}>{tr('Approuver', 'Approve')}</Button>)}
                {b.status === 'draft' && b.created_by === user?.id && <span className="text-xs text-slate-400">{tr('En attente d\'un second admin', 'Awaiting a second admin')}</span>}
                {b.status === 'approved' && (<>
                  {/* A4.6 : virements Mobile Money envoyés par l'API Notch Pay ; les virements bancaires restent manuels */}
                  <Button size="sm" variant="outline" disabled={busy}
                          onClick={async () => { if (await confirmDialog(tr('Envoyer maintenant les versements Mobile Money de ce lot ? Les fonds partent vers les fournisseurs.', 'Send the Mobile Money payouts of this batch now? Funds go out to suppliers.'))) act(() => extrasAPI.sendPayoutBatch(b.id), tr('Virements envoyés', 'Transfers sent')); }}>
                    {tr('Envoyer (Mobile Money)', 'Send (Mobile Money)')}</Button>
                  <Button size="sm" variant="outline" disabled={busy} onClick={() => act(() => extrasAPI.syncPayoutBatch(b.id), tr('Statuts mis à jour', 'Statuses updated'))}>
                    {tr('Vérifier les virements', 'Check transfers')}</Button>
                  <Input className="w-48" placeholder={tr('Réf. du paiement', 'Payment reference')} value={refs[b.id] || ''} onChange={(e) => setRefs({ ...refs, [b.id]: e.target.value })} />
                  <Button size="sm" disabled={busy || (refs[b.id] || '').trim().length < 3} onClick={() => act(() => adminFinanceAPI.markBatchPaid(b.id, refs[b.id].trim()), tr('Lot marqué payé', 'Batch marked paid'))}>{tr('Marquer payé', 'Mark paid')}</Button>
                </>)}
                {['draft', 'approved'].includes(b.status) && (
                  <Button size="sm" variant="ghost" className="text-red-600" disabled={busy} onClick={() => act(() => adminFinanceAPI.cancelBatch(b.id), tr('Lot annulé', 'Batch cancelled'))}>{tr('Annuler', 'Cancel')}</Button>)}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Commission */}
      {com && (
        <section className="bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="font-bold mb-1">{tr('Commission', 'Commission')}</h2>
          <p className="text-xs text-slate-500 mb-3">{tr("Appliquée à la marchandise des nouvelles commandes ; les commandes existantes gardent leur taux.", 'Applies to goods on new orders; existing orders keep their rate.')}</p>
          <div className="flex items-center gap-2 mb-4">
            <span className="text-sm w-40">{tr('Taux par défaut (%)', 'Default rate (%)')}</span>
            <Input type="number" step="0.1" min="0" max="50" className="w-24" defaultValue={com.default} id="com-default" />
            <Button size="sm" variant="outline" disabled={busy} onClick={async () => {
              const v = parseFloat(document.getElementById('com-default').value);
              if (!Number.isNaN(v) && await confirmDialog(tr(`Passer la commission par défaut à ${v} % ?`, `Set default commission to ${v}%?`)))
                act(() => adminFinanceAPI.setCommission(v), tr('Commission mise à jour', 'Commission updated'));
            }}>{tr('Enregistrer', 'Save')}</Button>
          </div>
          <details><summary className="text-sm cursor-pointer text-accent">{tr('Taux par famille de produits', 'Rate per product family')}</summary>
            <ul className="mt-3 space-y-2">
              {com.categories.map((c) => (
                <li key={c.id} className="flex items-center gap-2 text-sm">
                  <span className="flex-1">{L(c)}</span>
                  <Input type="number" step="0.1" min="0" max="50" className="w-24" defaultValue={c.rate ?? ''} placeholder={String(com.default)} id={`com-${c.id}`} />
                  <Button size="sm" variant="ghost" disabled={busy} onClick={() => {
                    const raw = document.getElementById(`com-${c.id}`).value;
                    act(() => adminFinanceAPI.setCategoryRate(c.id, raw === '' ? null : parseFloat(raw)), tr('Taux enregistré', 'Rate saved'));
                  }}>OK</Button>
                </li>
              ))}
            </ul>
          </details>
          <CommissionSchedule com={com} onChange={load} />
        </section>
      )}

      <ReconciliationPanel />
    </div>
  );
};

export default FinanceTab;
