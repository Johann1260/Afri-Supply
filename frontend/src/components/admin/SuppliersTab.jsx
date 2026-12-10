import React from 'react';
import { toast } from 'sonner';
import {
  Buildings, Envelope, Phone, MapPin, Calendar, FileText,
  CheckCircle, XCircle,
} from '@phosphor-icons/react';
import { useLocale } from '../../context/LocaleContext';
import { formatDate } from '../../lib/utils';
import { StatusBadge } from './shared';
import { adminAPI, extrasAPI } from '../../lib/api';
import { useTr } from '../../lib/tr';


// Les pièces KYC ne sont jamais publiques : on demande un lien à l'API au moment du clic.
// L'onglet est ouvert tout de suite (sinon le bloqueur de pop-up l'empêche après l'appel réseau).
const openDocument = async (userId, index) => {
  const win = window.open('', '_blank');
  try {
    const { data } = await adminAPI.getDocumentLink(userId, index);
    let url = data.url;
    if (!/^https?:\/\//.test(url)) {
      const res = await adminAPI.downloadDocument(url);  // stockage local : téléchargement authentifié
      url = URL.createObjectURL(res.data);
    }
    if (win) { win.opener = null; win.location.href = url; } else window.location.assign(url);
  } catch {
    win?.close();
    toast.error(localStorage.getItem('afri_locale') === 'en' ? 'Document unavailable' : 'Document indisponible');
  }
};

/** A1.3 : approbation par liste de contrôle — contrôles automatiques (NIU, RCCM, pièces, SMS)
 * + vérifications manuelles à cocher une par une. */
const KycChecklist = ({ supplierId, onVerified, onClose }) => {
  const tr = useTr();
  const [c, setC] = React.useState(null);
  const [checked, setChecked] = React.useState([]);
  const [busy, setBusy] = React.useState(false);
  React.useEffect(() => {
    extrasAPI.kycChecklist(supplierId).then((r) => setC(r.data)).catch((e) => toast.error(e.response?.data?.detail || tr('Liste indisponible', 'Checklist unavailable')));
  }, [supplierId]);
  if (!c) return <div className="text-sm text-slate-400 py-2">{tr('Chargement de la liste de contrôle…', 'Loading checklist…')}</div>;
  const autoOk = c.items.filter((i) => i.auto).every((i) => i.ok);
  const manual = c.items.filter((i) => !i.auto);
  const ready = autoOk && manual.every((i) => checked.includes(i.key));
  const submit = async () => {
    setBusy(true);
    try { await extrasAPI.verifySupplier(supplierId, checked); toast.success(tr('Fournisseur vérifié et activé', 'Supplier verified and activated')); onVerified(supplierId); }
    catch (e) { toast.error(e.response?.data?.detail || tr('Validation impossible', 'Could not approve')); }
    finally { setBusy(false); }
  };
  return (
    <div className="mt-3 border border-slate-200 rounded-lg p-3 bg-slate-50 space-y-2 w-full" data-testid="kyc-checklist">
      <p className="text-xs font-semibold text-slate-600 uppercase">{tr('Contrôles automatiques', 'Automatic checks')}</p>
      {c.items.filter((i) => i.auto).map((i) => (
        <p key={i.key} className={`text-sm flex items-center gap-2 ${i.ok ? 'text-emerald-700' : 'text-red-600'}`}>
          {i.ok ? <CheckCircle className="w-4 h-4" /> : <XCircle className="w-4 h-4" />}{i.label}
        </p>
      ))}
      <p className="text-xs font-semibold text-slate-600 uppercase pt-1">{tr('À vérifier sur les pièces', 'Check against the documents')}</p>
      {manual.map((i) => (
        <label key={i.key} className="text-sm flex items-start gap-2 cursor-pointer">
          <input type="checkbox" className="mt-1" checked={checked.includes(i.key)}
                 onChange={(e) => setChecked((x) => e.target.checked ? [...x, i.key] : x.filter((k) => k !== i.key))} />
          {i.label}
        </label>
      ))}
      {!autoOk && <p className="text-xs text-red-600">{tr('Un contrôle automatique échoue : demandez les informations manquantes au fournisseur.', 'An automatic check fails: ask the supplier for the missing information.')}</p>}
      <div className="flex gap-2 pt-1">
        <button onClick={onClose} className="px-3 py-1.5 text-sm border border-slate-200 rounded-lg">{tr('Fermer', 'Close')}</button>
        <button onClick={submit} disabled={!ready || busy}
                className="px-3 py-1.5 text-sm bg-green-600 hover:bg-green-700 text-white rounded-lg disabled:opacity-40">
          {busy ? '…' : tr('Valider le dossier et activer', 'Approve file and activate')}
        </button>
      </div>
    </div>
  );
};

const SuppliersTab = ({ suppliers, onApprove, onReject, loadingId, onBadge, onVerified }) => {
  const tr = useTr();
  const [checking, setChecking] = React.useState(null);
  const { t } = useLocale();
  const [badgingId, setBadgingId] = React.useState(null);

  const ASSIGNABLE_BADGES = React.useMemo(() => [
    { key: 'certified',         label: t('admin.suppliers.badge.certified') },
    { key: 'docs_verified',     label: t('admin.suppliers.badge.docs_verified') },
    { key: 'identity_verified', label: t('admin.suppliers.badge.identity_verified') },
  // eslint-disable-next-line react-hooks/exhaustive-deps
  ], [t]);

  const [filter, setFilter] = React.useState('pending');
  const [q, setQ] = React.useState('');
  const groups = {
    pending:  suppliers.filter(s => s.account_status === 'pending_review'),
    active:   suppliers.filter(s => s.account_status === 'active'),
    other:    suppliers.filter(s => !['pending_review', 'active'].includes(s.account_status)),
  };
  const needle = q.trim().toLowerCase();
  const shown = groups[filter].filter(s => !needle || [s.company_name, s.full_name, s.email, s.city, s.nui, s.anonymous_id]
    .some(v => v?.toLowerCase().includes(needle)));

  const handleBadge = async (supplierId, badge, action) => {
    setBadgingId(supplierId + badge);
    try { await onBadge(supplierId, badge, action); }
    finally { setBadgingId(null); }
  };

  const SupplierCard = ({ s }) => (
    <div className="bg-white border border-slate-200 rounded-xl p-4 sm:p-6">
      <div className="flex flex-col md:flex-row md:items-start gap-4">
        <div className="hidden sm:flex w-12 h-12 bg-primary/10 rounded-xl items-center justify-center flex-shrink-0">
          <Buildings className="w-6 h-6 text-primary" weight="duotone" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <div>
              <h3 className="font-bold text-slate-900 break-words">{s.company_name || s.full_name}</h3>
              {s.anonymous_id && (
                <p className="text-xs font-mono text-teal-600 mt-0.5">
                  {s.anonymous_id}
                </p>
              )}
            </div>
            <StatusBadge status={s.account_status} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 mt-2 text-xs text-slate-500 [&>span]:min-w-0 [&>span]:break-all">
            {s.email && <span className="flex items-center gap-1"><Envelope className="w-3 h-3" />{s.email}</span>}
            {s.phone && <span className="flex items-center gap-1"><Phone className="w-3 h-3" />{s.phone}</span>}
            {s.city  && <span className="flex items-center gap-1"><MapPin className="w-3 h-3" />{s.city}, {s.country}</span>}
            <span className="flex items-center gap-1"><Calendar className="w-3 h-3" />{t('admin.suppliers.registered')} {formatDate(s.created_at)}</span>
          </div>
          {s.nui && <p className="text-xs text-slate-500 mt-1">NUI: <span className="font-mono font-semibold text-slate-700">{s.nui}</span></p>}
          {s.rc_number && <p className="text-xs text-slate-500">RC: <span className="font-mono font-semibold text-slate-700">{s.rc_number}</span></p>}

          {s.company_documents?.length > 0 && (
            <div className="mt-3">
              <p className="text-xs font-semibold text-slate-600 mb-1.5">{s.company_documents.length} {s.company_documents.length !== 1 ? t('admin.suppliers.docs_submitted_pl') : t('admin.suppliers.docs_submitted')} :</p>
              <div className="flex flex-wrap gap-2">
                {s.company_documents.map((doc, i) => (
                  <a key={i} href="#" onClick={(e) => { e.preventDefault(); openDocument(s.id, i); }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-600 rounded-lg text-xs font-medium transition-colors">
                    <FileText className="w-3.5 h-3.5 text-red-500" />Document {i + 1}
                  </a>
                ))}
              </div>
            </div>
          )}

          {s.account_status === 'active' && (
            <div className="mt-3 pt-3 border-t border-slate-100">
              <p className="text-xs font-semibold text-slate-500 mb-2">{t('admin.suppliers.manual_badges')}</p>
              <div className="flex flex-wrap gap-2">
                {ASSIGNABLE_BADGES.map(({ key, label }) => {
                  const has = (s.admin_badges || []).includes(key);
                  const isLoading = badgingId === (s.id + key);
                  if (has) {
                    return (
                      <span key={key} className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-primary/10 border border-primary/30 text-primary">
                        <span>{label}</span>
                        <button disabled={isLoading} onClick={() => handleBadge(s.id, key, 'remove')}
                          className="ml-0.5 text-primary/60 hover:text-red-500 transition-colors disabled:opacity-40">
                          {isLoading ? '…' : '×'}
                        </button>
                      </span>
                    );
                  }
                  return (
                    <button key={key} disabled={isLoading} onClick={() => handleBadge(s.id, key, 'add')}
                      className="px-2.5 py-1 rounded-full text-xs font-medium border bg-slate-100 border-slate-200 text-slate-500 hover:border-primary/30 transition-all disabled:opacity-40">
                      {isLoading ? '...' : `+ ${label}`}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {s.account_status === 'pending_review' && (
          <div className="grid grid-cols-1 sm:grid-cols-3 md:flex md:flex-col lg:flex-row gap-2 flex-shrink-0 pt-1">
            <button onClick={() => onReject(s.id, 'info')} disabled={loadingId === s.id}
              className="px-4 py-2 border border-slate-200 text-slate-700 hover:bg-slate-50 rounded-lg text-sm font-medium transition-colors disabled:opacity-40">
              {tr('Demander des infos', 'Request info')}
            </button>
            <button onClick={() => onReject(s.id)} disabled={loadingId === s.id}
              className="flex items-center justify-center gap-1.5 px-4 py-2 border border-red-200 text-red-600 hover:bg-red-50 rounded-lg text-sm font-medium transition-colors disabled:opacity-40">
              <XCircle className="w-4 h-4" />{t('admin.reject')}
            </button>
            <button onClick={() => (onVerified ? setChecking(s.id) : onApprove(s.id))} disabled={loadingId === s.id}
              className="flex items-center justify-center gap-1.5 px-4 py-2 bg-green-600 hover:bg-green-700 text-white rounded-lg text-sm font-medium transition-colors disabled:opacity-40">
              <CheckCircle className="w-4 h-4" />{loadingId === s.id ? t('admin.suppliers.processing') : t('admin.approve')}
            </button>
          </div>
        )}
      </div>
      {checking === s.id && (
        <KycChecklist supplierId={s.id} onClose={() => setChecking(null)}
                      onVerified={(id) => { setChecking(null); onVerified(id); }} />
      )}
    </div>
  );

  const TABS = [
    ['pending', tr('En attente', 'Pending'), 'bg-amber-100 text-amber-700'],
    ['active',  tr('Vérifiés', 'Verified'), 'bg-green-100 text-green-700'],
    ['other',   tr('Autres', 'Other'), 'bg-slate-100 text-slate-600'],
  ];

  return (
    <div className="space-y-4">
      <div className="flex gap-2 overflow-x-auto -mx-1 px-1 pb-1" role="tablist">
        {TABS.map(([k, label, tone]) => (
          <button key={k} role="tab" aria-selected={filter === k} onClick={() => setFilter(k)}
            className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium border whitespace-nowrap transition-colors ${filter === k
              ? 'bg-slate-900 text-white border-slate-900' : 'bg-white text-slate-600 border-slate-200 hover:border-slate-300'}`}>
            {label}
            <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${filter === k ? 'bg-white/20 text-white' : tone}`}>{groups[k].length}</span>
          </button>
        ))}
      </div>
      <input value={q} onChange={e => setQ(e.target.value)} placeholder={tr('Rechercher (nom, e-mail, ville, NUI)…', 'Search (name, email, city, tax ID)…')}
        className="w-full border border-slate-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:border-primary bg-white" />

      {shown.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-12 text-center">
          <CheckCircle className="w-10 h-10 mx-auto text-green-400 mb-3" weight="fill" />
          <p className="font-semibold text-slate-600">{filter === 'pending' && !needle ? t('admin.suppliers.no_pending') : tr('Aucun fournisseur', 'No suppliers')}</p>
        </div>
      ) : shown.map(s => <SupplierCard key={s.id} s={s} />)}
    </div>
  );
};

export default SuppliersTab;
