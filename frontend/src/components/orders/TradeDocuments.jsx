import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Certificate, FileArrowUp, Trash, Spinner } from '@phosphor-icons/react';
import { toast } from 'sonner';
import { documentsAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { Button } from '../ui/button';

const KINDS = { certificate: ['Certificat', 'Certificate'], datasheet: ['Fiche technique', 'Datasheet'],
  invoice: ['Facture', 'Invoice'], other: ['Autre', 'Other'] };

/** Certificats et fiches joints à une commande (F5.4) ou à un devis (F4.5). Le fournisseur dépose,
 *  l'acheteur consulte ; les fichiers restent privés et s'ouvrent par un lien de courte durée. */
const TradeDocuments = ({ target, id, canUpload = false, compact = false }) => {
  const tr = useTr();
  const [docs, setDocs] = useState(null);
  const [kind, setKind] = useState('certificate');
  const [busy, setBusy] = useState(false);
  const input = useRef(null);
  const load = useCallback(async () => {
    try {
      const r = target === 'order' ? await documentsAPI.forOrder(id) : await documentsAPI.forQuotation(id);
      setDocs(r.data);
    } catch { setDocs([]); }
  }, [target, id]);
  useEffect(() => { load(); }, [load]);

  const upload = async (file) => {
    if (!file) return;
    setBusy(true);
    try {
      if (target === 'order') await documentsAPI.attachOrder(id, file, kind);
      else await documentsAPI.attachQuotation(id, file, kind);
      toast.success(tr('Document joint', 'Document attached'));
      load();
    } catch (e) { toast.error(apiError(e, tr('Envoi impossible', 'Upload failed'))); }
    finally { setBusy(false); if (input.current) input.current.value = ''; }
  };
  const open = async (doc) => {
    try {
      const r = await documentsAPI.file(doc.id);
      if (r.data?.type === 'application/json') {
        const { url } = JSON.parse(await r.data.text());
        window.open(url, '_blank', 'noopener');
      } else {
        const url = URL.createObjectURL(r.data);
        window.open(url, '_blank', 'noopener');
        setTimeout(() => URL.revokeObjectURL(url), 60000);
      }
    } catch { toast.error(tr('Document indisponible', 'Document unavailable')); }
  };
  const remove = async (doc) => {
    try { await documentsAPI.remove(doc.id); load(); }
    catch (e) { toast.error(apiError(e, tr('Suppression impossible', 'Could not remove'))); }
  };

  if (docs === null) return null;
  if (!docs.length && !canUpload) return null;
  return (
    <div className={compact ? 'mt-2' : 'bg-white border border-slate-200 rounded-lg p-5'} data-testid={`docs-${target}`}>
      {!compact && (
        <h3 className="font-heading font-bold mb-3 flex items-center gap-2">
          <Certificate className="w-5 h-5 text-primary" /> {tr('Certificats et documents', 'Certificates and documents')}
        </h3>
      )}
      {docs.length > 0 ? (
        <ul className="space-y-1.5">
          {docs.map((d) => (
            <li key={d.id} className="flex items-center gap-2 text-sm">
              <span className="text-xs px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">{tr(...(KINDS[d.kind] || KINDS.other))}</span>
              <button type="button" className="text-primary hover:underline truncate" onClick={() => open(d)}>{d.name}</button>
              {canUpload && (
                <button type="button" className="ml-auto text-slate-400 hover:text-red-600" onClick={() => remove(d)}
                        aria-label={tr('Retirer', 'Remove')}><Trash className="w-4 h-4" /></button>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-500">{tr('Aucun document joint.', 'No document attached.')}</p>
      )}
      {canUpload && (
        <div className="flex flex-wrap items-center gap-2 mt-3">
          <select value={kind} onChange={(e) => setKind(e.target.value)}
                  className="h-9 rounded-md border border-slate-200 px-2 text-sm" aria-label={tr('Type', 'Type')}>
            {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{tr(...v)}</option>)}
          </select>
          <input ref={input} type="file" accept=".pdf,.png,.jpg,.jpeg" className="hidden"
                 onChange={(e) => upload(e.target.files?.[0])} />
          <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => input.current?.click()}>
            {busy ? <Spinner className="w-4 h-4 animate-spin mr-1" /> : <FileArrowUp className="w-4 h-4 mr-1" />}
            {tr('Joindre (PDF, image, 10 Mo)', 'Attach (PDF, image, 10 MB)')}
          </Button>
        </div>
      )}
    </div>
  );
};

export default TradeDocuments;
