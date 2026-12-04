import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../ui/button';
import { adminFinanceAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { formatDate } from '../../lib/utils';
import { toast } from 'sonner';

const REASONS = { counterfeit: ['Contrefaçon', 'Counterfeit'], misleading: ['Annonce trompeuse', 'Misleading'], prohibited: ['Produit interdit', 'Prohibited'], price: ['Prix abusif', 'Price gouging'], other: ['Autre', 'Other'] };

/** Signalements de produits : classer ou retirer le produit (motif communiqué au fournisseur). */
const ReportsTab = () => {
  const tr = useTr();
  const [items, setItems] = useState([]);
  const load = useCallback(() => adminFinanceAPI.productReports().then((r) => setItems(r.data || [])).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  const run = async (fn, ok) => { try { await fn(); toast.success(ok); load(); } catch (e) { toast.error(apiError(e, tr('Action impossible', 'Action failed'))); } };

  return (
    <div className="space-y-3">
      <h2 className="font-bold">{tr('Produits signalés', 'Reported products')} ({items.length})</h2>
      {items.length === 0 && <p className="text-sm text-slate-400">{tr('Aucun signalement ouvert.', 'No open report.')}</p>}
      {items.map((r) => (
        <div key={r.id} className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[220px]">
            <Link to={`/products/${r.product_id}`} className="font-medium hover:text-accent">{r.product_name}</Link>
            <p className="text-xs text-slate-500">{tr(...(REASONS[r.reason] || [r.reason, r.reason]))} · {formatDate(r.created_at)}</p>
            {r.details && <p className="text-sm text-slate-600 mt-1">{r.details}</p>}
          </div>
          <Button size="sm" variant="outline" onClick={() => run(() => adminFinanceAPI.dismissReport(r.id), tr('Signalement classé', 'Report dismissed'))}>{tr('Classer', 'Dismiss')}</Button>
          <Button size="sm" variant="destructive" onClick={() => {
            const reason = window.prompt(tr('Motif du retrait (envoyé au fournisseur)', 'Reason for removal (sent to supplier)'));
            if (reason && reason.trim()) run(() => adminFinanceAPI.hideProduct(r.product_id, reason.trim()), tr('Produit retiré', 'Product removed'));
          }}>{tr('Retirer le produit', 'Remove product')}</Button>
        </div>
      ))}
    </div>
  );
};

export default ReportsTab;
