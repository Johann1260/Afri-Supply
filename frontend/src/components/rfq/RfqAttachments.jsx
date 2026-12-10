import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Paperclip, Trash, CheckCircle } from '@phosphor-icons/react';
import { Button } from '../ui/button';
import { extrasAPI, sourcingAPI } from '../../lib/api';
import { useAuth } from '../../context/AuthContext';
import { useTr, apiError } from '../../lib/tr';
import { toast } from 'sonner';

/** B5.5 : plans et cahiers des charges d'une demande. L'acheteur les dépose, l'équipe AfriSupply les relit
 * (un fichier peut porter des coordonnées) avant que les fournisseurs y aient accès. */
const RfqAttachments = ({ rfqId, buyerId }) => {
  const tr = useTr();
  const { user } = useAuth();
  const [d, setD] = useState(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);
  const isAdmin = user?.user_type === 'admin';
  const isOwner = user?.id && String(user.id) === String(buyerId);

  const load = useCallback(() => {
    extrasAPI.rfqAttachments(rfqId).then((r) => setD(r.data)).catch(() => setD(null));
  }, [rfqId]);
  useEffect(() => { if (user) load(); }, [load, user]);

  const run = async (fn, ok) => {
    setBusy(true);
    try { await fn(); if (ok) toast.success(ok); load(); }
    catch (e) { toast.error(apiError(e, tr('Action impossible', 'Action failed'))); }
    finally { setBusy(false); }
  };
  const upload = (e) => {
    const f = e.target.files?.[0]; e.target.value = '';
    if (f) run(() => extrasAPI.addRfqAttachment(rfqId, f), tr('Fichier ajouté : il sera visible des fournisseurs après relecture par l\'équipe.', 'File added: suppliers will see it once the team has reviewed it.'));
  };
  const open = async (i, name) => {
    try {
      const r = await extrasAPI.rfqAttachment(rfqId, i);
      const url = URL.createObjectURL(r.data); const a = document.createElement('a');
      a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url);
    } catch { toast.error(tr('Fichier indisponible', 'File unavailable')); }
  };

  if (!d || (!isOwner && !isAdmin && !d.attachments?.length && !d.pending_review)) return null;
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-3" data-testid="rfq-attachments">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="font-semibold text-sm">{tr('Plans et cahiers des charges', 'Drawings and specifications')}</h2>
        {(isOwner || isAdmin) && d.attachments?.length > 0 && (
          <span className={`text-xs px-2 py-0.5 rounded-full ${d.approved ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'}`}>
            {d.approved ? tr('Validés par AfriSupply', 'Approved by AfriSupply') : tr('En relecture par l\'équipe', 'Under review by the team')}
          </span>
        )}
      </div>
      {d.attachments?.length > 0 ? (
        <ul className="space-y-1">
          {d.attachments.map((a) => (
            <li key={a.index} className="flex items-center gap-2 text-sm">
              <button type="button" className="inline-flex items-center gap-1 text-primary underline" onClick={() => open(a.index, a.name)}>
                <Paperclip className="w-4 h-4" />{a.name}
              </button>
              {(isOwner || isAdmin) && (
                <button type="button" className="ml-auto text-slate-400 hover:text-red-500" disabled={busy}
                        onClick={() => run(() => extrasAPI.removeRfqAttachment(rfqId, a.index), tr('Fichier retiré', 'File removed'))} aria-label={tr('Retirer', 'Remove')}>
                  <Trash className="w-4 h-4" />
                </button>
              )}
            </li>
          ))}
        </ul>
      ) : d.pending_review ? (
        <p className="text-sm text-slate-500">{tr('Des documents ont été joints ; ils seront visibles après relecture par l\'équipe AfriSupply.', 'Documents were attached; they will be visible after the AfriSupply team reviews them.')}</p>
      ) : (
        <p className="text-sm text-slate-500">{tr('Aucun fichier joint.', 'No file attached.')}</p>
      )}
      <div className="flex gap-2 flex-wrap">
        {isOwner && (
          <>
            <input ref={fileRef} type="file" accept="application/pdf,image/jpeg,image/png" className="hidden" onChange={upload} />
            <Button size="sm" variant="outline" disabled={busy} onClick={() => fileRef.current?.click()}>
              <Paperclip className="w-4 h-4 mr-1" />Joindre un plan (PDF, photo)
            </Button>
          </>
        )}
        {isAdmin && d.attachments?.length > 0 && !d.approved && (
          <Button size="sm" disabled={busy} className="bg-emerald-600 hover:bg-emerald-700"
                  onClick={() => run(() => sourcingAPI.adminUpdate(rfqId, { approve_attachments: true }), tr('Pièces jointes validées', 'Attachments approved'))}>
            <CheckCircle className="w-4 h-4 mr-1" />Valider (aucune coordonnée)
          </Button>
        )}
      </div>
    </div>
  );
};

export default RfqAttachments;
