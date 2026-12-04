import React from 'react';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { Button } from '../ui/button';
import { Plus, Trash, FileText, X } from '@phosphor-icons/react';
import { useTr } from '../../lib/tr';

export const emptyExtras = () => ({
  lead_time_days: '3', norms: '', tiers: [], promo_price: '', promo_starts_at: '', promo_ends_at: '',
  had_promo: false, clear_promo: false, documents: [], newDocs: [],
});

/** Remplit l'état à partir d'un produit existant (page d'édition). */
export const extrasFromProduct = (p) => ({
  ...emptyExtras(),
  lead_time_days: String(p.lead_time_days ?? 3), norms: p.norms || '',
  tiers: (p.price_tiers || []).map((t) => ({ min_qty: String(t.min_qty), price: String(t.price) })),
  promo_price: p.promo_price != null ? String(p.promo_price) : '',
  promo_starts_at: (p.promo_starts_at || '').slice(0, 10), promo_ends_at: (p.promo_ends_at || '').slice(0, 10),
  had_promo: p.promo_price != null, documents: p.documents || [],
});

/** Ajoute les champs au FormData envoyé à /products. */
export const appendExtras = (form, x, { edit = false } = {}) => {
  form.append('lead_time_days', x.lead_time_days || '3');
  form.append('norms', x.norms || '');
  form.append('price_tiers', JSON.stringify(x.tiers.filter((t) => t.min_qty && t.price)
    .map((t) => ({ min_qty: parseInt(t.min_qty, 10), price: parseFloat(t.price) }))));
  if (x.promo_price && x.promo_ends_at) {
    form.append('promo_price', x.promo_price);
    if (x.promo_starts_at) form.append('promo_starts_at', x.promo_starts_at);
    form.append('promo_ends_at', `${x.promo_ends_at}T23:59:59`);
  } else if (edit && x.had_promo) {
    form.append('clear_promo', 'true');
  }
  if (edit) form.append('existing_documents', JSON.stringify(x.documents));
  x.newDocs.forEach((f) => form.append('documents', f));
};

/** Délai, prix dégressifs, promotion datée, normes et fiches techniques. */
const ProductExtraFields = ({ value: x, onChange, basePrice }) => {
  const tr = useTr();
  const set = (patch) => onChange({ ...x, ...patch });
  const setTier = (i, k, v) => set({ tiers: x.tiers.map((t, j) => (j === i ? { ...t, [k]: v } : t)) });
  const base = parseFloat(basePrice) || 0;

  return (
    <div className="space-y-6 border-t pt-6">
      <div className="grid sm:grid-cols-2 gap-6">
        <div>
          <Label>{tr("Délai d'expédition (jours)", 'Lead time (days)')}</Label>
          <Input type="number" min="0" max="90" value={x.lead_time_days} onChange={(e) => set({ lead_time_days: e.target.value })} />
          <p className="text-xs text-slate-500 mt-1">{tr('Après acceptation de la commande. Un retard est signalé à l\'acheteur.', 'After the order is accepted. Delays are shown to the buyer.')}</p>
        </div>
        <div>
          <Label>{tr('Normes et certifications', 'Standards & certifications')}</Label>
          <Input placeholder="NF, ISO 9001, CE…" value={x.norms} onChange={(e) => set({ norms: e.target.value })} />
        </div>
      </div>

      <div>
        <Label>{tr('Prix dégressifs par quantité', 'Volume pricing')}</Label>
        <p className="text-xs text-slate-500 mb-2">{tr('Jusqu\'à 5 paliers ; chaque palier doit être moins cher que le précédent.', 'Up to 5 tiers; each must be cheaper than the previous one.')}</p>
        {x.tiers.map((t, i) => (
          <div key={i} className="flex items-center gap-2 mb-2">
            <span className="text-sm text-slate-500 w-16">{tr('dès', 'from')}</span>
            <Input type="number" min="2" className="w-28" placeholder={tr('qté', 'qty')} value={t.min_qty} onChange={(e) => setTier(i, 'min_qty', e.target.value)} />
            <span className="text-sm text-slate-500">→</span>
            <Input type="number" min="1" className="w-36" placeholder="XAF" value={t.price} onChange={(e) => setTier(i, 'price', e.target.value)} />
            {base > 0 && parseFloat(t.price) > 0 && <span className="text-xs text-green-700">-{Math.round((1 - parseFloat(t.price) / base) * 100)} %</span>}
            <button type="button" aria-label={tr('Supprimer', 'Remove')} onClick={() => set({ tiers: x.tiers.filter((_, j) => j !== i) })} className="text-slate-400 hover:text-red-600"><Trash className="w-4 h-4" /></button>
          </div>
        ))}
        {x.tiers.length < 5 && (
          <Button type="button" variant="outline" size="sm" onClick={() => set({ tiers: [...x.tiers, { min_qty: '', price: '' }] })}>
            <Plus className="w-4 h-4 mr-1" />{tr('Ajouter un palier', 'Add a tier')}</Button>
        )}
      </div>

      <div>
        <Label>{tr('Promotion (optionnelle, 60 jours max.)', 'Promotion (optional, max 60 days)')}</Label>
        <div className="grid sm:grid-cols-3 gap-3 mt-1">
          <Input type="number" min="1" placeholder={tr('Prix promo (XAF)', 'Promo price (XAF)')} value={x.promo_price} onChange={(e) => set({ promo_price: e.target.value })} />
          <Input type="date" aria-label={tr('Début', 'Start')} value={x.promo_starts_at} onChange={(e) => set({ promo_starts_at: e.target.value })} />
          <Input type="date" aria-label={tr('Fin', 'End')} value={x.promo_ends_at} onChange={(e) => set({ promo_ends_at: e.target.value })} />
        </div>
        {x.promo_price && !x.promo_ends_at && <p className="text-xs text-orange-600 mt-1">{tr('Indiquez une date de fin.', 'Set an end date.')}</p>}
        {x.had_promo && (
          <button type="button" className="text-xs text-red-600 mt-1" onClick={() => set({ promo_price: '', promo_starts_at: '', promo_ends_at: '' })}>{tr('Arrêter la promotion', 'End the promotion')}</button>
        )}
      </div>

      <div>
        <Label>{tr('Fiches techniques (PDF, 5 max.)', 'Data sheets (PDF, max 5)')}</Label>
        <ul className="text-sm space-y-1 mt-1">
          {x.documents.map((d) => (
            <li key={d} className="flex items-center gap-2"><FileText className="w-4 h-4 text-slate-400" />
              <a href={d} target="_blank" rel="noreferrer" className="text-accent truncate flex-1">{decodeURIComponent(d.split('/').pop())}</a>
              <button type="button" aria-label={tr('Retirer', 'Remove')} onClick={() => set({ documents: x.documents.filter((y) => y !== d) })}><X className="w-4 h-4 text-slate-400" /></button></li>
          ))}
          {x.newDocs.map((f, i) => (
            <li key={`n${i}`} className="flex items-center gap-2"><FileText className="w-4 h-4 text-slate-400" /><span className="flex-1 truncate">{f.name}</span>
              <button type="button" aria-label={tr('Retirer', 'Remove')} onClick={() => set({ newDocs: x.newDocs.filter((_, j) => j !== i) })}><X className="w-4 h-4 text-slate-400" /></button></li>
          ))}
        </ul>
        {x.documents.length + x.newDocs.length < 5 && (
          <input type="file" accept="application/pdf" className="text-sm mt-2"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) set({ newDocs: [...x.newDocs, f] }); e.target.value = ''; }} />
        )}
      </div>
    </div>
  );
};

export default ProductExtraFields;
