import React, { useEffect, useState } from 'react';
import { Button } from '../ui/button';
import { Textarea } from '../ui/textarea';
import { disputesAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { formatDate } from '../../lib/utils';
import { toast } from 'sonner';

const TONE = { buyer: 'bg-blue-50 border-blue-200', supplier: 'bg-amber-50 border-amber-200', admin: 'bg-emerald-50 border-emerald-200' };

/** Médiation à trois (A5.2) : acheteur, fournisseur et AfriSupply dans le même fil. */
export default function DisputeThread({ orderId, disputeId, compact = false }) {
  const tr = useTr();
  const [d, setD] = useState(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const p = disputeId ? disputesAPI.get(disputeId) : disputesAPI.byOrder(orderId);
    p.then((r) => setD(r.data)).catch(() => setD(null));
  }, [orderId, disputeId]);
  if (!d) return null;
  const send = async () => {
    setBusy(true);
    try { const r = await disputesAPI.post(d.id, text.trim()); setD(r.data); setText(''); }
    catch (e) { toast.error(apiError(e, tr('Envoi impossible', 'Could not send'))); }
    finally { setBusy(false); }
  };
  return (
    <div className={compact ? 'space-y-2' : 'bg-white border border-slate-200 rounded-xl p-5 space-y-3'}>
      {!compact && <h3 className="font-semibold">{tr('Médiation du litige', 'Dispute mediation')} — {d.reason}</h3>}
      {d.messages.length === 0 && <p className="text-sm text-slate-400">{tr('Exposez les faits : l’autre partie et AfriSupply voient ce fil.', 'State the facts: the other party and AfriSupply see this thread.')}</p>}
      <ul className="space-y-2">
        {d.messages.map((m) => (
          <li key={m.id} className={`border rounded-lg p-2 text-sm ${TONE[m.role]}`}>
            <p className="text-xs font-semibold">{m.author} · <span className="font-normal text-slate-500">{formatDate(m.created_at)}</span></p>
            <p className="whitespace-pre-wrap">{m.content}</p>
          </li>
        ))}
      </ul>
      {d.status === 'open' ? (
        <div className="flex gap-2 items-end">
          <Textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder={tr('Votre message dans la médiation', 'Your message')} />
          <Button size="sm" disabled={busy || !text.trim()} onClick={send}>{tr('Envoyer', 'Send')}</Button>
        </div>
      ) : <p className="text-sm text-slate-600">{tr('Décision rendue', 'Decision made')} : {d.resolution || d.decision}</p>}
    </div>
  );
}
