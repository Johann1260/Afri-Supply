import React, { useEffect, useState } from 'react';
import { Input } from '../ui/input';
import { adminOpsAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { formatPrice } from '../../lib/utils';
import { toast } from 'sonner';

const GROUPS = [['category', 'Par famille', 'By family'], ['city', 'Par ville', 'By city'], ['month', 'Par mois', 'By month']];
const iso = (d) => d.toISOString().slice(0, 10);

/** Indicateurs détaillés (A6.2) : volume, commission, panier moyen, acheteurs, demandes de devis. */
export default function AnalyticsTab() {
  const tr = useTr();
  const [group, setGroup] = useState('category');
  const [to, setTo] = useState(iso(new Date()));
  const [from, setFrom] = useState(() => { const d = new Date(); d.setDate(d.getDate() - 90); return iso(d); });
  const [d, setD] = useState(null);
  useEffect(() => {
    adminOpsAPI.analytics({ group, date_from: from, date_to: to }).then((r) => setD(r.data))
      .catch((e) => toast.error(apiError(e, tr('Indicateurs indisponibles', 'Metrics unavailable'))));
  }, [group, from, to, tr]);
  const max = d ? Math.max(1, ...d.rows.map((r) => r.gmv)) : 1;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        {GROUPS.map(([v, fr, en]) => (
          <button key={v} onClick={() => setGroup(v)} className={`px-3 py-1.5 rounded-lg text-sm border ${group === v ? 'bg-primary text-white border-primary' : 'border-slate-200'}`}>{tr(fr, en)}</button>
        ))}
        <span className="ml-auto flex items-center gap-2 text-sm">
          <Input type="date" className="w-40" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />→
          <Input type="date" className="w-40" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
        </span>
      </div>
      {d && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            {[[tr('Volume d’affaires', 'GMV'), formatPrice(d.totals.gmv)], [tr('Commission', 'Fees'), formatPrice(d.totals.commission)],
              [tr('Commandes', 'Orders'), d.totals.orders], [tr('Acheteurs', 'Buyers'), d.totals.buyers], [tr('Demandes de devis', 'RFQs'), d.totals.rfqs]].map(([l, v]) => (
              <div key={l} className="bg-white border border-slate-200 rounded-xl p-4"><p className="text-xs text-slate-500">{l}</p><p className="font-bold text-lg">{v}</p></div>
            ))}
          </div>
          <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-xs text-slate-500"><tr>
                {[tr('Dimension', 'Dimension'), tr('Volume', 'GMV'), '%', tr('Commission', 'Fees'), tr('Commandes', 'Orders'), tr('Panier moyen', 'Avg basket'), tr('Acheteurs', 'Buyers'), tr('Devis demandés', 'RFQs')].map((h) => <th key={h} className="text-left px-3 py-2 font-medium">{h}</th>)}
              </tr></thead>
              <tbody className="divide-y">
                {d.rows.length === 0 && <tr><td colSpan={8} className="px-3 py-6 text-center text-slate-400">{tr('Aucune donnée sur la période.', 'No data for this period.')}</td></tr>}
                {d.rows.map((r) => (
                  <tr key={r.key}>
                    <td className="px-3 py-2 font-medium">{r.key}</td>
                    <td className="px-3 py-2"><div className="flex items-center gap-2"><div className="h-2 bg-primary/70 rounded" style={{ width: `${Math.max(2, 80 * r.gmv / max)}px` }} />{formatPrice(r.gmv)}</div></td>
                    <td className="px-3 py-2">{r.share} %</td><td className="px-3 py-2">{formatPrice(r.commission)}</td>
                    <td className="px-3 py-2">{r.orders}</td><td className="px-3 py-2">{formatPrice(r.avg_basket)}</td>
                    <td className="px-3 py-2">{r.buyers}</td><td className="px-3 py-2">{r.rfqs}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {group === 'category' && <p className="text-xs text-slate-500">{tr('Par famille, le volume porte sur la marchandise, hors frais de livraison.', 'By family, GMV excludes delivery fees.')}</p>}
        </>
      )}
    </div>
  );
}
