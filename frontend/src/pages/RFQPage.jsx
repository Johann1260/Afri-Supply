import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  FileText, Plus, ArrowRight, MagnifyingGlass, Globe, Lock,
  ClockCountdown, CheckCircle, XCircle, Spinner, Tag, Buildings
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Textarea } from '../components/ui/textarea';
import { Badge } from '../components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { useLoc } from '../lib/tr';
import { rfqAPI, quotationsAPI, productsAPI, categoriesAPI } from '../lib/api';
import { formatPrice } from '../lib/utils';
import { toast } from 'sonner';
import LotRFQCreate from '../components/rfq/LotRFQCreate';
import { PageShell, PageBanner, Panel } from '../components/design';

// ── Status meta (labels resolved via t() at render time) ─────────────────────
const STATUS_KEYS = {
  open:      { tKey: 'rfq.status.open',      color: 'bg-blue-100 text-blue-800' },
  comparing: { tKey: 'rfq.status.comparing', color: 'bg-yellow-100 text-yellow-800' },
  accepted:  { tKey: 'rfq.status.accepted',  color: 'bg-green-100 text-green-800' },
  ordered:   { tKey: 'rfq.status.ordered',   color: 'bg-purple-100 text-purple-800' },
  cancelled: { tKey: 'rfq.status.cancelled', color: 'bg-red-100 text-red-800' },
  closed:    { tKey: 'rfq.status.closed',    color: 'bg-gray-100 text-gray-700' },
};

function StatusBadge({ status }) {
  const { t } = useLocale();
  const m = STATUS_KEYS[status] || { tKey: null, color: 'bg-gray-100 text-gray-700' };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${m.color}`}>
      {m.tKey ? t(m.tKey) : status}
    </span>
  );
}

// ── RFQ card ──────────────────────────────────────────────────────────────────
function RFQCard({ rfq, onView, isBuyer, isSupplier, onSubmitQuote }) {
  const { t } = useLocale();
  const { u } = useLoc();
  const isPublic = rfq.rfq_type === 'public';
  return (
    <article className="bg-white rounded-xl border border-slate-200 hover:border-accent/50 hover:shadow-md transition cursor-pointer" onClick={() => onView(rfq.id)}>
      <div className="p-4 space-y-2.5">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            {isPublic
              ? <Globe size={16} className="text-sky-600 shrink-0" />
              : <Lock size={16} className="text-slate-400 shrink-0" />}
            <span className="font-heading font-bold text-[15px] text-slate-900 truncate">
              {rfq.title || rfq.product_name || rfq.rfq_number}
            </span>
          </div>
          <StatusBadge status={rfq.status} />
        </div>

        <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500 bg-slate-50 rounded-lg px-3 py-2">
          <span>{t('rfq.qty')} : <strong className="text-gray-800">{rfq.quantity} {u(rfq.unit || 'unités', rfq.quantity)}</strong></span>
          {rfq.target_price && <span>{t('rfq.budget')} : <strong className="text-gray-800">{formatPrice(rfq.target_price)}</strong></span>}
          {rfq.quote_count > 0 && <span>{t('rfq.quote')} : <strong className="text-blue-600">{rfq.quote_count}</strong></span>}
          {rfq.best_price && <span>{t('rfq.bestPrice')} : <strong className="text-green-600">{formatPrice(rfq.best_price)}</strong></span>}
        </div>

        <div className="flex items-center justify-between pt-1">
          <span className="text-xs text-gray-400">{rfq.rfq_number}</span>
          <div className="flex gap-2" onClick={e => e.stopPropagation()}>
            {isSupplier && rfq.status === 'open' && (
              <button type="button" onClick={() => (rfq.unit === 'lot' ? onView(rfq.id) : onSubmitQuote(rfq))}
                className="rounded-full bg-accent hover:bg-accent-hover text-white text-xs font-semibold px-3.5 h-8">
                {t('rfq.submitQuote')}
              </button>
            )}
            <button type="button" onClick={() => onView(rfq.id)}
              className="inline-flex items-center gap-1 rounded-full border border-slate-300 hover:border-slate-900 text-xs font-semibold text-slate-800 px-3.5 h-8">
              {t('rfq.view')} <ArrowRight size={13} />
            </button>
          </div>
        </div>
      </div>
    </article>
  );
}

// ── QuotationModal (supplier submit) ─────────────────────────────────────────
function QuotationModal({ rfq, open, onClose, onSuccess }) {
  const { t } = useLocale();
  const { u } = useLoc();
  const [form, setForm] = useState({
    unit_price: '', quantity: rfq?.quantity || 1,
    currency: 'XAF', delivery_time_days: 14,
    validity_days: 30, moq: '', conditions: '', notes: '',
  });
  const [submitting, setSubmitting] = useState(false);

  const set = (k, v) => setForm(p => ({ ...p, [k]: v }));

  async function handleSubmit(e) {
    e.preventDefault();
    if (!form.unit_price) return toast.error(t('rfq.unitRequired'));
    setSubmitting(true);
    try {
      await quotationsAPI.submit(rfq.id, {
        ...form,
        unit_price: parseFloat(form.unit_price),
        quantity: parseInt(form.quantity),
        moq: form.moq ? parseInt(form.moq) : undefined,
      });
      toast.success(t('rfq.submitted.ok'));
      onSuccess();
      onClose();
    } catch (err) {
      toast.error(err.response?.data?.detail || t('rfq.submitError'));
    } finally {
      setSubmitting(false);
    }
  }

  if (!rfq) return null;
  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>{t('rfq.quoteDialog')}</DialogTitle>
        </DialogHeader>
        <p className="text-sm text-gray-500 -mt-2">
          {rfq.title || rfq.product_name} — {rfq.quantity} {u(rfq.unit || 'unités', rfq.quantity)}
        </p>
        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>{t('rfq.unitPriceLabel')} *</Label>
              <Input type="number" min="1" value={form.unit_price}
                onChange={e => set('unit_price', e.target.value)} required />
            </div>
            <div>
              <Label>{t('rfq.quantityLabel')}</Label>
              <Input type="number" min="1" value={form.quantity}
                onChange={e => set('quantity', e.target.value)} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>{t('rfq.deliveryLabel')}</Label>
              <Input type="number" min="1" value={form.delivery_time_days}
                onChange={e => set('delivery_time_days', parseInt(e.target.value))} />
            </div>
            <div>
              <Label>{t('rfq.validityLabel')}</Label>
              <Input type="number" min="1" value={form.validity_days}
                onChange={e => set('validity_days', parseInt(e.target.value))} />
            </div>
          </div>
          <div>
            <Label>{t('rfq.moqLabel')}</Label>
            <Input type="number" min="1" placeholder={t('rfq.moqPh')} value={form.moq}
              onChange={e => set('moq', e.target.value)} />
          </div>
          <div>
            <Label>{t('rfq.conditionsLabel')}</Label>
            <Textarea rows={2} placeholder={t('rfq.conditionsPh')} value={form.conditions}
              onChange={e => set('conditions', e.target.value)} />
          </div>
          <div>
            <Label>{t('rfq.notes')}</Label>
            <Textarea rows={2} placeholder={t('rfq.notesPh')} value={form.notes}
              onChange={e => set('notes', e.target.value)} />
          </div>
          {form.unit_price && (
            <div className="bg-blue-50 rounded p-2 text-sm">
              {t('rfq.totalEstimate')} : <strong>{formatPrice(parseFloat(form.unit_price || 0) * parseInt(form.quantity || 0))}</strong>
            </div>
          )}
          <div className="flex gap-2 pt-1">
            <Button type="button" variant="outline" className="flex-1" onClick={onClose}>{t('common.cancel')}</Button>
            <Button type="submit" className="flex-1" disabled={submitting}>
              {submitting ? <Spinner size={16} className="animate-spin mr-1" /> : null}
              {t('rfq.quote.submit')}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// ── CreateRFQModal ────────────────────────────────────────────────────────────
function CreateRFQModal({ open, onClose, onSuccess }) {
  const { t } = useLocale();
  const { L } = useLoc();
  const [rfqType, setRfqType] = useState('public');
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    title: '', description: '', category_id: '',
    product_id: '', quantity: 1, unit: 'unité',
    target_price: '', delivery_location: '',
    delivery_deadline: '', specifications: '',
  });

  const set = (k, v) => setForm(p => ({ ...p, [k]: v }));

  useEffect(() => {
    if (!open) return;
    Promise.allSettled([
      productsAPI.getAll({ limit: 200 }),
      categoriesAPI.getAll(),
    ]).then(([p, c]) => {
      if (p.status === 'fulfilled') setProducts(p.value.data?.items || p.value.data || []);
      if (c.status === 'fulfilled') setCategories(c.value.data || []);
    }).catch(() => {});
  }, [open]);

  async function handleSubmit(e) {
    e.preventDefault();
    if (rfqType === 'private' && !form.product_id) return toast.error(t('rfq.productLabel'));
    if (rfqType === 'public' && !form.title) return toast.error(t('rfq.titleLabel'));
    if (!form.quantity || form.quantity < 1) return toast.error(t('rfq.quantityLabel'));
    if (!form.delivery_location) return toast.error(t('rfq.location'));

    setSubmitting(true);
    try {
      const payload = {
        quantity: parseInt(form.quantity),
        delivery_location: form.delivery_location,
        target_price: form.target_price ? parseFloat(form.target_price) : undefined,
        delivery_deadline: form.delivery_deadline || undefined,
        specifications: form.specifications || undefined,
      };
      if (rfqType === 'public') {
        await rfqAPI.createPublic({ ...payload, title: form.title, description: form.description, unit: form.unit, category_id: form.category_id || undefined });
      } else {
        await rfqAPI.create({ ...payload, product_id: form.product_id });
      }
      toast.success(t('rfq.published.ok'));
      onSuccess();
      onClose();
    } catch (err) {
      toast.error(err.response?.data?.detail || t('common.error'));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('rfq.newDialog')}</DialogTitle>
        </DialogHeader>

        {/* Type selector */}
        <div className="flex gap-2 p-1 bg-gray-100 rounded-lg">
          {[
            ['public', t('rfq.publicType'), t('rfq.publicTypeSub')],
            ['private', t('rfq.privateType'), t('rfq.privateTypeSub')],
          ].map(([v, label, sub]) => (
            <button key={v} type="button"
              className={`flex-1 py-2 px-3 rounded-md text-sm transition-colors ${rfqType === v ? 'bg-white shadow font-medium' : 'text-gray-500'}`}
              onClick={() => setRfqType(v)}>
              {label}
              <div className="text-xs font-normal text-gray-400">{sub}</div>
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          {rfqType === 'public' ? (
            <>
              <div>
                <Label>{t('rfq.titleLabel')} *</Label>
                <Input placeholder={t('rfq.titlePh')} value={form.title}
                  onChange={e => set('title', e.target.value)} required />
              </div>
              <div>
                <Label>{t('rfq.descLabel')}</Label>
                <Textarea rows={3} placeholder={t('rfq.descPh')}
                  value={form.description} onChange={e => set('description', e.target.value)} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label>{t('rfq.unitLabel')}</Label>
                  <Input placeholder={t('rfq.unitPh')} value={form.unit}
                    onChange={e => set('unit', e.target.value)} />
                </div>
                <div>
                  <Label>{t('rfq.categoryLabel')}</Label>
                  <Select value={form.category_id} onValueChange={v => set('category_id', v)}>
                    <SelectTrigger><SelectValue placeholder={t('rfq.categoryPh')} /></SelectTrigger>
                    <SelectContent>
                      {categories.map(c => (
                        <SelectItem key={c.id} value={c.id}>{L(c)}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>
            </>
          ) : (
            <div>
              <Label>{t('rfq.productLabel')} *</Label>
              <Select value={form.product_id} onValueChange={v => set('product_id', v)}>
                <SelectTrigger><SelectValue placeholder={t('rfq.productPh')} /></SelectTrigger>
                <SelectContent>
                  {products.map(p => (
                    <SelectItem key={p.id} value={p.id}>{L(p)}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>{t('rfq.quantityLabel')} *</Label>
              <Input type="number" min="1" value={form.quantity}
                onChange={e => set('quantity', e.target.value)} required />
            </div>
            <div>
              <Label>{t('rfq.budgetLabel')}</Label>
              <Input type="number" min="0" placeholder={t('rfq.moqPh')} value={form.target_price}
                onChange={e => set('target_price', e.target.value)} />
            </div>
          </div>

          <div>
            <Label>{t('rfq.location')} *</Label>
            <Input placeholder={t('rfq.locationPh')} value={form.delivery_location}
              onChange={e => set('delivery_location', e.target.value)} required />
          </div>

          <div>
            <Label>{t('rfq.deadlineLabel')}</Label>
            <Input type="date" value={form.delivery_deadline}
              onChange={e => set('delivery_deadline', e.target.value)} />
          </div>

          <div>
            <Label>{t('rfq.specsLabel')}</Label>
            <Textarea rows={2} placeholder={t('rfq.specsPh')}
              value={form.specifications} onChange={e => set('specifications', e.target.value)} />
          </div>

          <div className="flex gap-2 pt-1">
            <Button type="button" variant="outline" className="flex-1" onClick={onClose}>{t('common.cancel')}</Button>
            <Button type="submit" className="flex-1" disabled={submitting}>
              {submitting ? <Spinner size={16} className="animate-spin mr-1" /> : null}
              {t('rfq.publish')}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────
export default function RFQPage() {
  const navigate = useNavigate();
  const { user, isBuyer, isSupplier, isAdmin } = useAuth();
  const { t, locale } = useLocale();

  const [rfqs, setRfqs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);

  const [showCreate, setShowCreate] = useState(false);
  const [showLots, setShowLots] = useState(() => new URLSearchParams(window.location.search).get('draft') === '1');
  const [quoteTarget, setQuoteTarget] = useState(null);

  const LIMIT = 20;

  const fetchRfqs = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page, limit: LIMIT, ...(statusFilter && { status: statusFilter }) };
      let res;
      if (isSupplier) {
        res = await rfqAPI.getPublic(params);
      } else {
        res = await rfqAPI.getMine(params);
      }
      const data = res.data;
      setRfqs(Array.isArray(data) ? data : (data.items ?? []));
      setTotal(data.total ?? 0);
    } catch {
      toast.error(t('common.error'));
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, isSupplier]);

  useEffect(() => { if (user) fetchRfqs(); else setLoading(false); }, [fetchRfqs, user]);

  const filtered = rfqs.filter(r => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (r.title || r.product_name || r.rfq_number || '').toLowerCase().includes(q);
  });

  const totalPages = Math.ceil(total / LIMIT);

  const tr = (fr, en) => (locale === 'en' ? en : fr);
  const chip = (on) => `shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs sm:text-sm transition-colors ${on ? 'bg-slate-900 border-slate-900 text-white' : 'bg-white border-slate-200 text-slate-700 hover:border-accent hover:text-accent'}`;
  const title = !user ? tr('Demande de devis', 'Request a quote') : isSupplier ? t('rfq.publicTitle') : t('rfq.myTitle');

  return (
    <Layout>
      <PageShell>
        <PageBanner
          crumbs={[[tr('Accueil', 'Home'), '/'], [title]]}
          title={title}
          sub={!user
            ? tr('Décrivez votre besoin, des fournisseurs vérifiés vous envoient leurs offres.', 'Describe your need, verified suppliers send you their offers.')
            : isSupplier ? t('rfq.publicSub') : t('rfq.mySub')}
          aside={isBuyer && (
            <div className="flex gap-2 flex-wrap">
              <button type="button" onClick={() => setShowLots(true)}
                className="inline-flex items-center gap-1.5 rounded-full bg-accent hover:bg-accent-hover text-white text-sm font-semibold h-10 px-5 transition-colors">
                <Plus size={16} /> {tr('Demande par lots / sourcing', 'Multi-lot request / sourcing')}
              </button>
              <button type="button" onClick={() => setShowCreate(true)}
                className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 hover:border-slate-900 bg-white text-slate-800 text-sm font-semibold h-10 px-5 transition-colors">
                <Plus size={16} /> {t('rfq.newRequest')}
              </button>
            </div>
          )}
        />
        <LotRFQCreate open={showLots} onClose={() => setShowLots(false)} />

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Visiteur : explication et formulaire, sans liste */}
          {!user && (
            <>
              <section className="mt-4 rounded-xl overflow-hidden bg-primary text-white grid lg:grid-cols-[1fr_22rem]">
                <div className="p-6 sm:p-8">
                  <p className="text-accent-light text-xs font-semibold uppercase tracking-wider">{tr('Comment ça marche', 'How it works')}</p>
                  <h2 className="font-heading font-black text-2xl sm:text-3xl mt-1">{tr('Un besoin, plusieurs offres', 'One need, several offers')}</h2>
                  <ol className="mt-5 grid sm:grid-cols-3 gap-4">
                    {[
                      ['1', tr('Décrivez votre besoin', 'Describe your need'), tr('Produit, quantité, ville de livraison. Sans compte.', 'Product, quantity, delivery city. No account needed.')],
                      ['2', tr('Recevez des offres', 'Receive offers'), tr('Des fournisseurs vérifiés répondent avec prix et délai.', 'Verified suppliers reply with price and lead time.')],
                      ['3', tr('Comparez et commandez', 'Compare and order'), tr('Paiement bloqué jusqu’à la livraison.', 'Payment held until delivery.')],
                    ].map(([n, h, s]) => (
                      <li key={n} className="flex gap-3">
                        <span className="w-8 h-8 shrink-0 rounded-full bg-accent text-white font-bold flex items-center justify-center">{n}</span>
                        <span><span className="block font-semibold">{h}</span><span className="block text-sm text-white/70">{s}</span></span>
                      </li>
                    ))}
                  </ol>
                </div>
                <div className="bg-white text-slate-900 p-5 sm:p-6 lg:m-4 lg:rounded-xl flex flex-col justify-center">
                  <p className="font-bold">{tr('Commencez maintenant', 'Start now')}</p>
                  <p className="text-sm text-slate-500 mt-1">{tr('Un produit ou plusieurs lots, en quelques minutes.', 'One product or several lots, in a few minutes.')}</p>
                  <button type="button" onClick={() => setShowLots(true)}
                    className="mt-4 w-full h-11 rounded-md bg-accent hover:bg-accent-hover text-white font-semibold text-sm inline-flex items-center justify-center gap-1.5 transition-colors">
                    <Plus size={18} /> {tr('Commencer ma demande', 'Start my request')}
                  </button>
                  <p className="text-[11px] text-slate-500 text-center mt-2">
                    {tr('Votre brouillon est conservé. Un compte n’est demandé que pour publier.', 'Your draft is kept. An account is only asked to publish.')}
                  </p>
                </div>
              </section>
              <div className="mt-4 bg-white rounded-xl border border-slate-200 grid sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-slate-100">
                {[[Buildings, tr('Fournisseurs vérifiés', 'Verified suppliers'), tr('Identité et entreprise contrôlées', 'Identity and business checked')],
                  [Tag, tr('Prix comparables', 'Comparable prices'), tr('Offres côte à côte, prix livré compris', 'Offers side by side, delivery included')],
                  [CheckCircle, tr('Paiement protégé', 'Protected payment'), tr('Le fournisseur est payé après la livraison', 'Supplier paid after delivery')]].map(([Icon, t1, t2]) => (
                  <div key={t1} className="flex items-center gap-3 p-4">
                    <Icon size={28} weight="duotone" className="text-primary shrink-0" />
                    <div><p className="text-sm font-semibold text-slate-900">{t1}</p><p className="text-xs text-slate-500">{t2}</p></div>
                  </div>
                ))}
              </div>
            </>
          )}

          {user && (<>
          {/* Barre : recherche et statuts */}
          <Panel className="mt-4 mb-3 px-3 sm:px-4 py-2.5 flex flex-wrap items-center gap-2">
            <div className="relative w-full sm:w-64">
              <MagnifyingGlass size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input className="w-full h-9 rounded-full border border-slate-300 bg-white pl-9 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-accent/40"
                placeholder={t('common.search') + '...'} value={search} onChange={e => setSearch(e.target.value)} />
            </div>
            <div className="w-full sm:w-auto sm:flex-1 min-w-0 flex gap-1.5 overflow-x-auto no-scrollbar">
              <button type="button" className={chip(!statusFilter)} onClick={() => { setStatusFilter(''); setPage(1); }}>{t('rfq.allStatuses')}</button>
              {Object.entries(STATUS_KEYS).map(([k, v]) => (
                <button key={k} type="button" className={chip(statusFilter === k)} onClick={() => { setStatusFilter(k); setPage(1); }}>{t(v.tKey)}</button>
              ))}
            </div>
          </Panel>

          {/* List */}
          {loading ? (
            <div className="grid gap-3 sm:grid-cols-2">
              {[...Array(4)].map((_, i) => <div key={i} className="h-36 bg-white rounded-xl border border-slate-200 animate-pulse" />)}
            </div>
          ) : filtered.length === 0 ? (
            <Panel className="text-center py-14 px-6">
              <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><FileText size={22} /></span>
              <p className="font-heading font-bold text-lg text-slate-900">{t('rfq.none')}</p>
              {isBuyer && (
                <button type="button" onClick={() => setShowLots(true)}
                  className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-accent hover:bg-accent-hover text-white px-5 h-10 text-sm font-semibold">
                  <Plus size={16} /> {t('rfq.create')}
                </button>
              )}
            </Panel>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {filtered.map(rfq => (
                <RFQCard key={rfq.id} rfq={rfq}
                  isBuyer={isBuyer} isSupplier={isSupplier}
                  onView={id => navigate(`/rfq/${id}`)}
                  onSubmitQuote={r => setQuoteTarget(r)}
                />
              ))}
            </div>
          )}

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-center gap-3 pt-4">
              <button type="button" disabled={page === 1} onClick={() => setPage(p => p - 1)}
                className="rounded-full border border-slate-300 bg-white px-4 h-9 text-sm font-medium disabled:opacity-40">{t('rfq.prev')}</button>
              <span className="text-sm text-slate-500">{page} / {totalPages}</span>
              <button type="button" disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}
                className="rounded-full border border-slate-300 bg-white px-4 h-9 text-sm font-medium disabled:opacity-40">{t('rfq.next')}</button>
            </div>
          )}
          </>)}
        </div>
      </PageShell>

      {/* Modals */}
      <CreateRFQModal open={showCreate} onClose={() => setShowCreate(false)} onSuccess={fetchRfqs} />
      <QuotationModal rfq={quoteTarget} open={!!quoteTarget} onClose={() => setQuoteTarget(null)} onSuccess={fetchRfqs} />
    </Layout>
  );
}
