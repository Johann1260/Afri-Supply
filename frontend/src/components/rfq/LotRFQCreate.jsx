import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash } from '@phosphor-icons/react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '../ui/dialog';
import { categoriesAPI, sourcingAPI, productsAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { toast } from 'sonner';
import { useAuth } from '../../context/AuthContext';

/* Un lot regroupe plusieurs produits (ex. « Lot Acier » : fer à béton, IPE, tôles…).
   Chaque produit devient une ligne chiffrée par les fournisseurs ; le nom du lot l'accompagne. */
const emptyItem = () => ({ title: '', quantity: '', unit: 'UN', grade: '', specifications: '', certificates: '' });
const emptyLot = (name = '') => ({ name, items: [emptyItem()] });
const UNITS = ['UN', 'kg', 't', 'm', 'm²', 'm³', 'ml', 'L', 'sac', 'barre', 'rouleau', 'lot'];
// Lots proposés par famille : la construction métallique d'abord, d'autres familles ensuite
const LOT_PRESETS = {
  metal: [['Lot Acier', 'Steel lot'], ['Lot Boulonnerie', 'Bolts & fasteners lot'], ['Lot EPI / EPC', 'PPE lot'],
    ['Lot Soudure et consommables', 'Welding & consumables lot'], ['Lot Peinture et traitement', 'Paint & coating lot']],
  btp: [['Lot Gros œuvre', 'Structural works lot'], ['Lot Ferraillage', 'Rebar lot'], ['Lot Plomberie', 'Plumbing lot'],
    ['Lot Électricité', 'Electrical lot'], ['Lot EPI / EPC', 'PPE lot']],
};
const presetKey = (name = '') => (/m[ée]tal/i.test(name) ? 'metal' : /btp|b[âa]timent|construction/i.test(name) ? 'btp' : null);
const DRAFT_KEY = 'afs_rfq_draft_v2'; // C1.4 / U.12 : brouillon conservé dans le navigateur, même sans compte
const blank = () => ({ title: '', description: '', category_id: '', delivery_location: '', delivery_deadline: '', closes_in_days: 7, mode: 'standard', lots: [emptyLot()] });
// Ouvre le formulaire avec un intitulé déjà saisi (bandeau d'accueil, onglet « Demander des devis »)
export const startRfqDraft = (title = '') => {
  try { localStorage.setItem(DRAFT_KEY, JSON.stringify({ ...blank(), title })); } catch { /* quota */ }
};
const loadDraft = () => { try { const d = JSON.parse(localStorage.getItem(DRAFT_KEY)); return d && Array.isArray(d.lots) && d.lots.every((l) => Array.isArray(l.items)) ? { ...blank(), ...d } : null; } catch { return null; } };

/** Nouvelle demande de devis par lots : ouverte, express (fournisseurs qualifiés invités) ou accompagnée. */
const LotRFQCreate = ({ open, onClose }) => {
  const tr = useTr();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [cats, setCats] = useState([]);
  const [busy, setBusy] = useState(false);
  const [f, setF] = useState(() => loadDraft() || blank());
  const [hadDraft] = useState(() => !!loadDraft());
  const [names, setNames] = useState([]);
  useEffect(() => { if (open) categoriesAPI.getAll().then((r) => setCats(r.data || [])).catch(() => {}); }, [open]);
  // Brouillon : enregistré à chaque modification
  useEffect(() => { if (open) { try { localStorage.setItem(DRAFT_KEY, JSON.stringify(f)); } catch { /* quota */ } } }, [f, open]);
  const resetDraft = () => { localStorage.removeItem(DRAFT_KEY); setF(blank()); };
  // B5.1 : désignations proposées depuis le catalogue
  const suggest = (q) => {
    if (!q || q.trim().length < 3) return;
    productsAPI.getAll({ search: q.trim(), limit: 8 }).then((r) => setNames([...new Set((r.data || []).map((p) => p.name))])).catch(() => {});
  };

  const setLotName = (i, v) => setF((x) => ({ ...x, lots: x.lots.map((l, j) => (j === i ? { ...l, name: v } : l)) }));
  const setItem = (i, k, key, v) => setF((x) => ({ ...x, lots: x.lots.map((l, j) => (j !== i ? l
    : { ...l, items: l.items.map((it, m) => (m === k ? { ...it, [key]: v } : it)) })) }));
  const addItem = (i) => setF((x) => ({ ...x, lots: x.lots.map((l, j) => (j === i ? { ...l, items: [...l.items, emptyItem()] } : l)) }));
  const removeItem = (i, k) => setF((x) => ({ ...x, lots: x.lots.map((l, j) => (j === i ? { ...l, items: l.items.filter((_, m) => m !== k) } : l)) }));
  const addLot = (name = '') => setF((x) => {
    // Le premier lot encore vide prend le nom choisi plutôt que d'ajouter un lot de plus
    const empty = x.lots.findIndex((l) => !l.name && l.items.every((it) => !it.title));
    if (name && empty >= 0) return { ...x, lots: x.lots.map((l, j) => (j === empty ? { ...l, name } : l)) };
    return { ...x, lots: [...x.lots, emptyLot(name)] };
  });
  const itemCount = f.lots.reduce((s, l) => s + l.items.length, 0);
  const cat = cats.find((c) => c.id === f.category_id);
  const presets = LOT_PRESETS[presetKey(cat?.name)] || LOT_PRESETS.metal;
  const filled = (it) => it.title.trim().length >= 2 && parseInt(it.quantity, 10) > 0;
  const valid = f.title.trim().length >= 3 && f.delivery_location.trim().length >= 2 && (f.mode !== 'express' || f.category_id)
    && f.lots.every((l) => l.items.length > 0 && l.items.every(filled)) && itemCount <= 200;

  const submit = async () => {
    if (!user) {  // sans compte : le brouillon reste, on revient ici après connexion
      try { localStorage.setItem(DRAFT_KEY, JSON.stringify(f)); sessionStorage.setItem('afri_return_to', '/rfq?draft=1'); } catch { /* ignore */ }
      toast.info(tr('Connectez-vous ou créez un compte acheteur pour publier : votre brouillon est conservé.', 'Sign in to publish: your draft is kept.'));
      onClose(); navigate('/login'); return;
    }
    setBusy(true);
    try {
      const r = await sourcingAPI.create({
        title: f.title.trim(), description: f.description.trim(), category_id: f.category_id || null,
        delivery_location: f.delivery_location.trim(), delivery_deadline: f.delivery_deadline || null,
        closes_in_days: parseInt(f.closes_in_days, 10) || 7, mode: f.mode,
        lots: f.lots.flatMap((l, i) => l.items.map((it) => ({ title: it.title.trim(), quantity: parseInt(it.quantity, 10),
          unit: it.unit || 'UN', specifications: (it.specifications || '').trim() || null, target_price: null,
          grade: (it.grade || '').trim() || null, group: l.name.trim() || tr(`Lot ${i + 1}`, `Lot ${i + 1}`),
          certificates: (it.certificates || '').split(',').map((c) => c.trim()).filter(Boolean) }))),
      });
      localStorage.removeItem(DRAFT_KEY);
      toast.success(f.mode === 'express' && r.data.invited
        ? tr(`${r.data.invited} fournisseurs qualifiés invités`, `${r.data.invited} qualified suppliers invited`)
        : tr('Demande publiée', 'Request published'));
      onClose(); navigate(`/rfq/${r.data.id}`);
    } catch (e) { toast.error(apiError(e, tr('Publication impossible', 'Could not publish'))); }
    finally { setBusy(false); }
  };

  const MODES = [
    ['standard', tr('Ouverte', 'Open'), tr('Tous les fournisseurs de la famille peuvent répondre.', 'All suppliers in the family can answer.')],
    ['express', tr('Express', 'Express'), tr('5 à 8 fournisseurs les mieux notés sont invités directement.', 'The 5–8 best-rated suppliers are invited directly.')],
    ['accompanied', tr('Accompagnée', 'Assisted'), tr("Un chargé de sourcing AfriSupply trouve les fournisseurs pour vous (besoins complexes, grosses quantités).", 'An AfriSupply officer finds suppliers for you (complex needs, large volumes).')],
  ];

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{tr('Demande de devis par lots', 'Multi-lot quote request')}</DialogTitle>
          <DialogDescription>{tr("Un projet, plusieurs articles : chaque fournisseur chiffre les lots qu'il sait fournir.", 'One project, several items: each supplier prices the lots they can supply.')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {hadDraft && (
            <div className="flex items-center justify-between text-xs bg-amber-50 border border-amber-200 rounded-md px-3 py-2">
              <span>{tr("Brouillon repris là où vous l'aviez laissé.", 'Draft restored.')}</span>
              <button type="button" className="underline" onClick={resetDraft}>{tr('Recommencer', 'Start over')}</button>
            </div>
          )}
          <datalist id="rfq-lot-names">{names.map((n) => <option key={n} value={n} />)}</datalist>
          <div className="grid sm:grid-cols-3 gap-2">
            {MODES.map(([v, t, sub]) => (
              <button key={v} type="button" onClick={() => setF({ ...f, mode: v })}
                className={`text-left border rounded-lg p-3 ${f.mode === v ? 'border-accent bg-accent/5' : 'border-slate-200'}`}>
                <p className="font-medium text-sm">{t}</p><p className="text-xs text-slate-500 mt-1">{sub}</p>
              </button>
            ))}
          </div>
          <div><Label>{tr('Intitulé du projet', 'Project title')}</Label><Input className="mt-1" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder={tr('Ex. Construction école Bafoussam', 'e.g. School construction')} /></div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div><Label>{tr('Famille de produits', 'Product family')}{f.mode === 'express' ? ' *' : ''}</Label>
              <select className="mt-1 w-full h-10 border border-slate-200 rounded-md px-2 text-sm" value={f.category_id} onChange={(e) => setF({ ...f, category_id: e.target.value })}>
                <option value="">{tr('— Toutes —', '— Any —')}</option>
                {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select></div>
            <div><Label>{tr('Lieu de livraison', 'Delivery place')}</Label><Input className="mt-1" value={f.delivery_location} onChange={(e) => setF({ ...f, delivery_location: e.target.value })} placeholder="Douala, Akwa" /></div>
            <div><Label>{tr('Livraison souhaitée avant le', 'Deliver by')}</Label><Input type="date" className="mt-1" value={f.delivery_deadline} onChange={(e) => setF({ ...f, delivery_deadline: e.target.value })} /></div>
            <div><Label>{tr('Réponses acceptées pendant (jours)', 'Open for (days)')}</Label><Input type="number" min="1" max="60" className="mt-1" value={f.closes_in_days} onChange={(e) => setF({ ...f, closes_in_days: e.target.value })} /></div>
          </div>
          <div><Label>{tr('Contexte (facultatif)', 'Context (optional)')}</Label><Textarea rows={2} className="mt-1" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>

          <div className="space-y-3">
            <div>
              <Label>{tr('Lots', 'Lots')}</Label>
              <p className="text-xs text-slate-500 mt-0.5">{tr('Regroupez vos produits par lot. Chaque fournisseur chiffre les lignes qu’il sait fournir.', 'Group your products into lots. Each supplier prices the lines they can supply.')}</p>
              <div className="flex flex-wrap gap-1.5 mt-2">
                {presets.map(([fr, en]) => (
                  <button key={fr} type="button" onClick={() => addLot(tr(fr, en))}
                    className="inline-flex items-center gap-1 rounded-full border border-slate-200 hover:border-accent hover:text-accent px-2.5 h-7 text-xs text-slate-700">
                    <Plus className="w-3 h-3" />{tr(fr, en)}</button>
                ))}
              </div>
            </div>
            {f.lots.map((l, i) => (
              <div key={i} className="border border-slate-200 rounded-lg overflow-hidden">
                <div className="flex items-center gap-2 bg-slate-50 px-3 py-2 border-b border-slate-200">
                  <Input className="h-9 font-semibold bg-white" value={l.name} onChange={(e) => setLotName(i, e.target.value)}
                    placeholder={tr(`Nom du lot ${i + 1} (ex. Lot Acier)`, `Lot ${i + 1} name (e.g. Steel lot)`)} />
                  {f.lots.length > 1 && <Button type="button" variant="ghost" size="icon" aria-label={tr('Supprimer le lot', 'Remove lot')}
                    onClick={() => setF({ ...f, lots: f.lots.filter((_, j) => j !== i) })}><Trash className="w-4 h-4" /></Button>}
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[760px] text-xs">
                    <thead className="text-slate-500 bg-white"><tr className="border-b border-slate-100">
                      <th className="px-2 py-2 text-left w-10">{tr('Item', 'Item')}</th>
                      <th className="px-2 py-2 text-left">{tr('Désignation produit', 'Product description')}</th>
                      <th className="px-2 py-2 text-left w-20">{tr('Quantité', 'Quantity')}</th>
                      <th className="px-2 py-2 text-left w-20">{tr('Unité', 'Unit')}</th>
                      <th className="px-2 py-2 text-left w-24">{tr('Nuance', 'Grade')}</th>
                      <th className="px-2 py-2 text-left">{tr('Spécifications', 'Specifications')}</th>
                      <th className="px-2 py-2 text-left">{tr('Certificats attendus', 'Required certificates')}</th>
                      <th className="w-8" />
                    </tr></thead>
                    <tbody>
                      {l.items.map((it, k) => (
                        <tr key={k} className="border-b border-slate-100 last:border-0 align-top">
                          <td className="px-2 py-1.5 text-slate-500 font-medium pt-3.5">{k + 1}</td>
                          <td className="px-1 py-1.5"><Input list="rfq-lot-names" className="h-9 text-xs" value={it.title}
                            onChange={(e) => { setItem(i, k, 'title', e.target.value); suggest(e.target.value); }}
                            placeholder={tr('Ex. Fer à béton D12, longueur 6 m', 'e.g. Rebar D12, 6 m long')} /></td>
                          <td className="px-1 py-1.5"><Input type="number" min="1" className="h-9 text-xs" value={it.quantity} onChange={(e) => setItem(i, k, 'quantity', e.target.value)} /></td>
                          <td className="px-1 py-1.5"><Input list="rfq-units" className="h-9 text-xs" value={it.unit} onChange={(e) => setItem(i, k, 'unit', e.target.value)} /></td>
                          <td className="px-1 py-1.5"><Input className="h-9 text-xs" value={it.grade} onChange={(e) => setItem(i, k, 'grade', e.target.value)} placeholder="S235JR" /></td>
                          <td className="px-1 py-1.5"><Input className="h-9 text-xs" value={it.specifications} onChange={(e) => setItem(i, k, 'specifications', e.target.value)} placeholder={tr('Norme, finition…', 'Standard, finish…')} /></td>
                          <td className="px-1 py-1.5"><Input className="h-9 text-xs" value={it.certificates} onChange={(e) => setItem(i, k, 'certificates', e.target.value)} placeholder={tr('Ex. Certificat matière 3.1', 'e.g. Mill certificate 3.1')} /></td>
                          <td className="px-1 py-1.5">{l.items.length > 1 && (
                            <button type="button" className="p-2 text-slate-400 hover:text-red-600" aria-label={tr('Supprimer la ligne', 'Remove line')} onClick={() => removeItem(i, k)}><Trash className="w-4 h-4" /></button>)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {itemCount < 200 && <button type="button" onClick={() => addItem(i)}
                  className="w-full flex items-center justify-center gap-1 py-2 text-xs font-medium text-accent hover:bg-accent/5 border-t border-slate-100">
                  <Plus className="w-3.5 h-3.5" />{tr('Ajouter un produit à ce lot', 'Add a product to this lot')}</button>}
              </div>
            ))}
            <datalist id="rfq-units">{UNITS.map((u) => <option key={u} value={u} />)}</datalist>
            {itemCount < 200 && <Button type="button" variant="outline" size="sm" onClick={() => addLot()}><Plus className="w-4 h-4 mr-1" />{tr('Ajouter un lot', 'Add a lot')}</Button>}
          </div>
          <p className="text-xs text-slate-500">{tr("Plans et cahiers des charges : ajoutez-les depuis la page de la demande une fois publiée (relus par l'équipe avant diffusion).", 'Drawings and specs: attach them from the request page once published (reviewed by the team first).')}</p>
          <p className="text-xs text-slate-400">{tr("N'indiquez pas de téléphone ni d'email : les échanges passent par AfriSupply.", 'Do not include phone or email: exchanges go through AfriSupply.')}</p>
          <div className="flex gap-2">
            <Button variant="outline" disabled={busy} onClick={onClose}>{tr('Annuler', 'Cancel')}</Button>
            <Button className="flex-1 bg-accent hover:bg-accent-hover" disabled={busy || !valid} onClick={submit}>{tr('Publier la demande', 'Publish request')}</Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default LotRFQCreate;
