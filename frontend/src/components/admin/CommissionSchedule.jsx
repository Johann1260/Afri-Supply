import React, { useState } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { adminFinanceAPI } from '../../lib/api';
import { useTr, apiError, useLoc } from '../../lib/tr';
import { formatDate } from '../../lib/utils';
import { toast } from 'sonner';
import { confirmDialog } from '../ui/confirm';

const inDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };

/** Nouvelle grille de commission annoncée aux fournisseurs avec 30 jours de préavis (A6.4). */
export default function CommissionSchedule({ com, onChange }) {
  const { L } = useLoc();
  const tr = useTr();
  const [form, setForm] = useState({ default: '', date: inDays(31), note: '', cats: {} });
  if (!com) return null;
  const s = com.schedule;
  const publish = async () => {
    const categories = Object.fromEntries(Object.entries(form.cats).filter(([, v]) => v !== '').map(([k, v]) => [k, parseFloat(v)]));
    const body = { effective_date: form.date, note: form.note, categories };
    if (form.default !== '') body.default = parseFloat(form.default);
    if (!(await confirmDialog(tr('Publier cette grille ? Tous les fournisseurs seront prévenus.', 'Publish this grid? All suppliers will be notified.')))) return;
    try { await adminFinanceAPI.scheduleCommission(body); toast.success(tr('Grille publiée', 'Grid published')); onChange(); }
    catch (e) { toast.error(apiError(e, tr('Publication impossible', 'Could not publish'))); }
  };
  const cancel = async () => {
    if (!(await confirmDialog(tr('Annuler la grille annoncée ? Les fournisseurs seront prévenus.', 'Cancel the announced grid? Suppliers will be notified.'), { danger: true }))) return;
    try { await adminFinanceAPI.cancelSchedule(); toast.success(tr('Grille annulée', 'Cancelled')); onChange(); }
    catch (e) { toast.error(apiError(e, tr('Impossible', 'Failed'))); }
  };
  return (
    <div className="border-t pt-4 mt-4 space-y-3">
      <h3 className="font-semibold text-sm">{tr('Hausse de commission : grille avec préavis de 30 jours', 'Fee increase: grid with 30-day notice')}</h3>
      <p className="text-xs text-slate-500">{tr('Les baisses s’appliquent tout de suite. Une hausse est annoncée aux fournisseurs et ne s’applique qu’à la date choisie, aux commandes passées ensuite.', 'Decreases apply now. Increases are announced and apply from the chosen date.')}</p>
      {s ? (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm">
          <p><strong>{tr('Grille annoncée pour le', 'Announced for')} {formatDate(s.effective_date)}</strong>
            {s.default != null && ` · ${tr('défaut', 'default')} ${s.default} %`}
            {Object.entries(s.categories).map(([k, v]) => ` · ${s.names[k] || k} ${v ?? tr('défaut', 'default')}${v != null ? ' %' : ''}`)}</p>
          {s.note && <p className="text-xs mt-1">{s.note}</p>}
          <Button size="sm" variant="outline" className="mt-2" onClick={cancel}>{tr('Annuler cette grille', 'Cancel this grid')}</Button>
        </div>
      ) : (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2 items-center text-sm">
            <span>{tr('Taux par défaut', 'Default rate')}</span>
            <Input className="w-24" type="number" step="0.1" placeholder={`${com.default}`} value={form.default} onChange={(e) => setForm({ ...form, default: e.target.value })} />
            <span>{tr('à partir du', 'from')}</span>
            <Input className="w-40" type="date" min={inDays(30)} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
          </div>
          <details className="text-sm"><summary className="cursor-pointer text-slate-500">{tr('Taux par famille', 'Rates per family')}</summary>
            <div className="grid sm:grid-cols-2 gap-2 mt-2">
              {com.categories.map((c) => (
                <label key={c.id} className="flex items-center gap-2"><span className="flex-1 truncate">{L(c)}</span>
                  <Input className="w-24" type="number" step="0.1" placeholder={`${c.rate ?? com.default}`} value={form.cats[c.id] ?? ''}
                    onChange={(e) => setForm({ ...form, cats: { ...form.cats, [c.id]: e.target.value } })} /></label>
              ))}
            </div>
          </details>
          <Textarea rows={2} placeholder={tr('Message aux fournisseurs (raison du changement)', 'Message to suppliers')} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
          <Button size="sm" disabled={form.default === '' && !Object.values(form.cats).some((v) => v !== '')} onClick={publish}>{tr('Publier la grille', 'Publish grid')}</Button>
        </div>
      )}
    </div>
  );
}
