import { useEffect, useState } from 'react';
import * as AlertDialog from '@radix-ui/react-alert-dialog';
import { WarningCircle, Question } from '@phosphor-icons/react';

// Boîte de confirmation aux couleurs d'AfriSupply, à la place du window.confirm du navigateur.
//   if (!(await confirmDialog(tr('Supprimer ce produit ? Action irréversible.', '…'), { danger: true }))) return;
// Le texte avant le premier « ? » devient le titre, le reste l'explication.

let open = null;

export function confirmDialog(message, { danger = false, confirmLabel, cancelLabel } = {}) {
  if (!open) return Promise.resolve(window.confirm(message)); // hôte absent : repli navigateur
  return new Promise((resolve) => open({ message: String(message), danger, confirmLabel, cancelLabel, resolve }));
}

const split = (msg) => {
  const i = msg.indexOf('?');
  if (i === -1 || i === msg.length - 1) return [msg.trim(), ''];
  return [msg.slice(0, i + 1).trim(), msg.slice(i + 1).trim()];
};

export function ConfirmHost() {
  const [req, setReq] = useState(null);
  useEffect(() => { open = setReq; return () => { open = null; }; }, []);

  const en = (document.documentElement.lang || '').startsWith('en');
  const close = (ok) => { req?.resolve(ok); setReq(null); };
  const [title, body] = req ? split(req.message) : ['', ''];
  const Icon = req?.danger ? WarningCircle : Question;

  return (
    <AlertDialog.Root open={!!req} onOpenChange={(o) => { if (!o) close(false); }}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-[100] bg-primary/40 backdrop-blur-sm data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <AlertDialog.Content
          className="fixed z-[101] left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-[calc(100%-2rem)] max-w-md rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95">
          <div className={`h-1 ${req?.danger ? 'bg-red-500' : 'bg-accent'}`} />
          <div className="p-6 flex gap-4">
            <span className={`shrink-0 w-11 h-11 rounded-full flex items-center justify-center ${req?.danger ? 'bg-red-50 text-red-600' : 'bg-accent/10 text-accent'}`}>
              <Icon className="w-6 h-6" weight="duotone" />
            </span>
            <div className="min-w-0">
              <AlertDialog.Title className="font-heading font-bold text-lg text-slate-900 leading-snug">{title}</AlertDialog.Title>
              <AlertDialog.Description className={`text-sm text-slate-500 mt-1.5 ${body ? '' : 'sr-only'}`}>
                {body || title}
              </AlertDialog.Description>
            </div>
          </div>
          <div className="px-6 pb-6 flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <button className="h-11 px-5 rounded-xl border border-slate-200 text-slate-700 font-medium hover:bg-slate-50 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-slate-300">
                {req?.cancelLabel || (en ? 'Cancel' : 'Annuler')}
              </button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <button onClick={(e) => { e.preventDefault(); close(true); }}
                className={`h-11 px-5 rounded-xl text-white font-semibold transition-colors outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-accent/50 ${req?.danger ? 'bg-red-600 hover:bg-red-700' : 'bg-accent hover:bg-accent-hover'}`}>
                {req?.confirmLabel || (en ? 'Confirm' : 'Confirmer')}
              </button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
