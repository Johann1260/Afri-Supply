import React, { useState, useEffect, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { FileText, DownloadSimple, MagnifyingGlass, Receipt, Eye, FileCsv, X } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { ordersAPI } from '../lib/api';
import { formatPrice, formatDate } from '../lib/utils';
import { toast } from 'sonner';

const iso = (d) => d.toISOString().slice(0, 10);

// Périodes prêtes à l'emploi : ce que demande un comptable en fin de mois ou d'exercice.
function periodRange(key) {
  const now = new Date();
  const y = now.getFullYear(), m = now.getMonth();
  switch (key) {
    case 'month':     return { date_from: iso(new Date(Date.UTC(y, m, 1))), date_to: iso(now) };
    case 'lastMonth': return { date_from: iso(new Date(Date.UTC(y, m - 1, 1))), date_to: iso(new Date(Date.UTC(y, m, 0))) };
    case 'quarter':   return { date_from: iso(new Date(Date.UTC(y, Math.floor(m / 3) * 3, 1))), date_to: iso(now) };
    case 'year':      return { date_from: iso(new Date(Date.UTC(y, 0, 1))), date_to: iso(now) };
    default:          return {};
  }
}

const PERIODS = ['all', 'month', 'lastMonth', 'quarter', 'year', 'custom'];

export default function InvoicesPage() {
  const { user } = useAuth();
  const { t } = useLocale();
  const isSupplier = user?.role === 'supplier';
  const [rows, setRows]         = useState([]);
  const [loading, setLoading]   = useState(true);
  const [search, setSearch]     = useState('');
  const [period, setPeriod]     = useState('all');
  const [custom, setCustom]     = useState({ date_from: '', date_to: '' });
  const [role, setRole]         = useState('');
  const [exporting, setExporting] = useState(false);

  const params = useMemo(() => {
    const p = period === 'custom'
      ? Object.fromEntries(Object.entries(custom).filter(([, v]) => v))
      : periodRange(period);
    if (role) p.role = role;
    return p;
  }, [period, custom, role]);

  useEffect(() => {
    setLoading(true);
    ordersAPI.getInvoices(params)
      .then((r) => setRows(r.data || []))
      .catch(() => toast.error(t('common.error')))
      .finally(() => setLoading(false));
  }, [params, t]);

  const handleDownload = (orderId) => window.open(ordersAPI.getInvoice(orderId), '_blank');

  const handleExport = async () => {
    setExporting(true);
    try {
      const r = await ordersAPI.exportInvoices(params);
      const url = URL.createObjectURL(r.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `factures_${params.date_from || 'debut'}_${params.date_to || 'aujourdhui'}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error(t('common.error'));
    } finally {
      setExporting(false);
    }
  };

  const q = search.trim().toLowerCase();
  const filtered = rows.filter((o) => !q || [o.order_number, o.seller_legal_name, o.buyer_legal_name, o.seller_nui]
    .some((v) => v?.toLowerCase().includes(q)));
  const sum = (k) => filtered.reduce((s, o) => s + (Number(o[k]) || 0), 0);
  const hasFilters = period !== 'all' || role || search;

  return (
    <Layout>
      <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="flex flex-wrap items-start justify-between gap-4 mb-6">
          <div>
            <h1 className="font-heading font-black text-2xl sm:text-3xl text-slate-900 flex items-center gap-3">
              <Receipt className="w-7 h-7 text-primary" weight="duotone" />
              {t('invoices.title')}
            </h1>
            <p className="text-slate-500 text-sm mt-1">{t('invoices.subtitle')}</p>
          </div>
          <Button onClick={handleExport} disabled={exporting || filtered.length === 0} variant="outline"
                  className="gap-2" data-testid="invoices-export">
            <FileCsv className="w-4 h-4" />
            {exporting ? t('invoices.downloading') : t('invoices.export')}
          </Button>
        </div>

        {/* Filtres */}
        <div className="bg-white border border-slate-200 rounded-xl p-4 mb-6 space-y-3">
          <div className="flex flex-wrap gap-2" role="group" aria-label={t('invoices.period')}>
            {PERIODS.map((p) => (
              <button key={p} onClick={() => setPeriod(p)}
                      className={`px-3 py-1.5 rounded-full text-sm border transition-colors ${period === p
                        ? 'bg-primary text-white border-primary' : 'border-slate-200 text-slate-600 hover:border-slate-300'}`}>
                {t(`invoices.period.${p}`)}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {period === 'custom' && (
              <>
                <label className="text-sm text-slate-600 flex items-center gap-2">
                  {t('invoices.from')}
                  <input type="date" value={custom.date_from} max={custom.date_to || undefined}
                         onChange={(e) => setCustom((c) => ({ ...c, date_from: e.target.value }))}
                         className="border border-slate-200 rounded-lg px-2 py-1.5 text-sm" />
                </label>
                <label className="text-sm text-slate-600 flex items-center gap-2">
                  {t('invoices.to')}
                  <input type="date" value={custom.date_to} min={custom.date_from || undefined}
                         onChange={(e) => setCustom((c) => ({ ...c, date_to: e.target.value }))}
                         className="border border-slate-200 rounded-lg px-2 py-1.5 text-sm" />
                </label>
              </>
            )}
            {isSupplier && (
              <select value={role} onChange={(e) => setRole(e.target.value)} aria-label={t('invoices.direction')}
                      className="border border-slate-200 rounded-lg px-2 py-1.5 text-sm">
                <option value="">{t('invoices.direction.all')}</option>
                <option value="supplier">{t('invoices.direction.sale')}</option>
                <option value="buyer">{t('invoices.direction.purchase')}</option>
              </select>
            )}
            <div className="relative flex-1 min-w-[12rem]">
              <MagnifyingGlass className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t('invoices.search')}
                     className="w-full pl-9 pr-4 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:border-primary" />
            </div>
            {hasFilters && (
              <button onClick={() => { setPeriod('all'); setRole(''); setSearch(''); setCustom({ date_from: '', date_to: '' }); }}
                      className="text-sm text-slate-500 hover:text-slate-800 flex items-center gap-1">
                <X className="w-3.5 h-3.5" /> {t('invoices.clear')}
              </button>
            )}
          </div>
        </div>

        {loading ? (
          <div className="space-y-3">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="bg-white border border-slate-200 rounded-xl p-6 animate-pulse">
                <div className="h-4 bg-slate-200 rounded w-32 mb-2" />
                <div className="h-3 bg-slate-100 rounded w-48" />
              </div>
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-xl p-16 text-center">
            <FileText className="w-16 h-16 mx-auto text-slate-300 mb-4" weight="duotone" />
            <p className="font-semibold text-slate-600 text-lg">
              {hasFilters ? t('invoices.notFound') : t('invoices.empty')}
            </p>
            <p className="text-slate-400 text-sm mt-2">
              {hasFilters ? t('invoices.notFound.sub') : t('invoices.empty.sub')}
            </p>
            {!hasFilters && (
              <Link to="/products"><Button className="mt-6 bg-accent hover:bg-accent-hover">{t('dash.buyer.explore')}</Button></Link>
            )}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
              {[
                [t('invoices.count.label'), filtered.length, false],
                [t('invoices.ht'), sum('total_ht'), true],
                [t('invoices.vat'), sum('total_vat'), true],
                [t('invoices.ttc'), sum('total'), true],
              ].map(([label, v, money]) => (
                <div key={label} className="bg-primary/5 border border-primary/20 rounded-xl px-4 py-3">
                  <p className="text-xs text-slate-500">{label}</p>
                  <p className="font-bold text-primary">{money ? formatPrice(v) : v}</p>
                </div>
              ))}
            </div>

            <div className="space-y-3">
              {filtered.map((o) => {
                const sale = o.direction === 'sale';
                const counterpart = sale ? o.buyer_legal_name : o.seller_legal_name;
                return (
                  <div key={o.id} className="bg-white border border-slate-200 hover:border-slate-300 rounded-xl px-5 py-4 flex items-center gap-4 transition-colors">
                    <div className="w-10 h-10 bg-red-50 rounded-lg flex items-center justify-center flex-shrink-0">
                      <FileText className="w-5 h-5 text-red-500" weight="duotone" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <p className="font-mono font-bold text-slate-900 text-sm">{o.order_number}</p>
                        <span className={`px-2 py-0.5 text-xs font-medium rounded-full ${o.payment_status === 'paid'
                          ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'}`}>
                          {o.payment_status === 'paid' ? t('invoices.paid') : t('invoices.refunded')}
                        </span>
                        {isSupplier && (
                          <span className="px-2 py-0.5 text-xs rounded-full bg-slate-100 text-slate-600">
                            {t(sale ? 'invoices.direction.sale' : 'invoices.direction.purchase')}
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-slate-600 mt-0.5 truncate">
                        {counterpart || '—'} · {formatDate(o.created_at)}
                      </p>
                      <p className="text-xs text-slate-400 mt-0.5">
                        {o.seller_nui ? `NIU ${o.seller_nui}` : t('invoices.noNiu')}
                        {o.seller_rccm ? ` · RCCM ${o.seller_rccm}` : ''}
                      </p>
                    </div>
                    <div className="text-right flex-shrink-0 hidden sm:block">
                      <p className="font-heading font-bold text-lg text-primary">{formatPrice(o.total)}</p>
                      <p className="text-xs text-slate-400">
                        {o.total_vat > 0 ? `HT ${formatPrice(o.total_ht)} · TVA ${formatPrice(o.total_vat)}` : t('invoices.noVat')}
                      </p>
                    </div>
                    <div className="flex gap-2 flex-shrink-0">
                      <Link to={`/orders/${o.id}`} title={t('invoices.viewOrder')}
                            className="p-2 border border-slate-200 rounded-lg text-slate-400 hover:text-slate-700 hover:border-slate-300 transition-colors">
                        <Eye className="w-4 h-4" />
                      </Link>
                      <button onClick={() => handleDownload(o.id)} title={t('invoices.download')}
                              className="flex items-center gap-2 px-4 py-2 bg-primary hover:bg-primary/90 text-white rounded-lg text-sm font-medium transition-colors">
                        <DownloadSimple className="w-4 h-4" />
                        <span className="hidden sm:inline">{t('invoices.download')}</span>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>
    </Layout>
  );
}
