import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle } from '@phosphor-icons/react';
import { useLocale } from '../../context/LocaleContext';
import { refundsAPI } from '../../lib/api';
import { formatPrice, formatDate } from '../../lib/utils';
import { toast } from 'sonner';

/** Sommes dues aux acheteurs : l'admin verse l'argent puis solde la ligne avec la référence. */
export default function RefundsSection() {
  const { t } = useLocale();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refs, setRefs] = useState({});
  const [busy, setBusy] = useState(null);

  const load = useCallback(() => {
    setLoading(true);
    refundsAPI.list('pending').then((r) => setItems(r.data || [])).catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, []);
  useEffect(load, [load]);

  const complete = async (id) => {
    const reference = (refs[id] || '').trim();
    if (reference.length < 3) { toast.error(t('admin.refunds.ref')); return; }
    setBusy(id);
    try {
      await refundsAPI.complete(id, reference, 'mobile_money');
      setItems((xs) => xs.filter((x) => x.id !== id));
    } catch (e) {
      toast.error(e.response?.data?.detail || t('common.error'));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <div className="flex items-center gap-3 mb-1">
        <h2 className="text-base font-bold text-slate-900 flex-1">{t('admin.refunds')}</h2>
        {items.length > 0 && (
          <span className="px-3 py-1 bg-red-100 text-red-700 text-sm font-semibold rounded-full">
            {formatPrice(items.reduce((s, x) => s + Number(x.amount), 0))}
          </span>
        )}
      </div>
      <p className="text-sm text-slate-500 mb-4">{t('admin.refunds.sub')}</p>
      {loading ? (
        <div className="bg-white border rounded-xl p-5 animate-pulse h-20" />
      ) : items.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-6 text-center text-sm text-slate-500">
          <CheckCircle className="w-6 h-6 text-emerald-500 mx-auto mb-2" weight="fill" />
          {t('admin.refunds.none')}
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((r) => (
            <div key={r.id} className="bg-white border border-slate-200 rounded-xl p-4 flex flex-col sm:flex-row sm:flex-wrap sm:items-center gap-3">
              <div className="min-w-0 sm:flex-1">
                <p className="font-semibold text-slate-900">{formatPrice(r.amount)}
                  <span className="ml-2 text-xs font-medium text-slate-500">{t(`admin.refunds.reason.${r.reason}`)}</span>
                </p>
                <p className="text-xs text-slate-500 break-words sm:truncate">
                  {r.buyer_name || r.buyer_email} · {r.order_number || r.payment_transaction_id?.slice(0, 8).toUpperCase()} · {formatDate(r.created_at)}
                </p>
                {r.details && <p className="text-xs text-slate-400 break-words sm:truncate">{r.details}</p>}
              </div>
              <input
                className="h-10 sm:h-9 w-full sm:w-48 px-2 border border-slate-200 rounded text-sm"
                placeholder={t('admin.refunds.ref')}
                aria-label={t('admin.refunds.ref')}
                value={refs[r.id] || ''}
                onChange={(e) => setRefs({ ...refs, [r.id]: e.target.value })}
              />
              <button type="button" disabled={busy === r.id} onClick={() => complete(r.id)}
                className="h-10 sm:h-9 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-sm font-semibold">
                {t('admin.refunds.done')}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
