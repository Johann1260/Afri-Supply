import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash } from '@phosphor-icons/react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { Label } from '../ui/label';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '../ui/dialog';
import { categoriesAPI, sourcingAPI, productsAPI, extrasAPI } from '../../lib/api';
import { loadPhoto, clearPhoto, photoFile } from '../../lib/rfqPhoto';
import { useTr, apiError } from '../../lib/tr';
import { toast } from 'sonner';
import { useAuth } from '../../context/AuthContext';

const emptyLot = () => ({ title: '', quantity: '', unit: 'unité', specifications: '', target_price: '', grade: '', certificates: '' });
const DRAFT_KEY = 'afs_rfq_draft'; // C1.4 / U.12 : brouillon conservé dans le navigateur, même sans compte
const blank = () => ({ title: '', description: '', category_id: '', delivery_location: '', delivery_deadline: '', closes_in_days: 7, mode: 'standard', lots: [emptyLot()] });
const loadDraft = () => { try { const d = JSON.parse(localStorage.getItem(DRAFT_KEY)); return d && Array.isArray(d.lots) ? { ...blank(), ...d } : null; } catch { return null; } };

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
  const [photo, setPhoto] = useState(() => loadPhoto()); // recherche par image
  useEffect(() => { if (open) setPhoto(loadPhoto()); }, [open]);
  useEffect(() => { if (open) categoriesAPI.getAll().then((r) => setCats(r.data || [])).catch(() => {}); }, [open]);
  // Brouillon : enregistré à chaque modification
  useEffect(() => { if (open) { try { localStorage.setItem(DRAFT_KEY, JSON.stringify(f)); } catch { /* quota */ } } }, [f, open]);
  const resetDraft = () => { localStorage.removeItem(DRAFT_KEY); setF(blank()); };
  // B5.1 : désignations proposées depuis le catalogue
  const suggest = (q) => {
    if (!q || q.trim().length < 3) return;
    productsAPI.getAll({ search: q.trim(), limit: 8 }).then((r) => setNames([...new Set((r.data || []).map((p) => p.name))])).catch(() => {});
  };

  const setLot = (i, k, v) => setF((x) => ({ ...x, lots: x.lots.map((l, j) => (j === i ? { ...l, [k]: v } : l)) }));
  const valid = f.title.trim().length >= 3 && f.delivery_location.trim().length >= 2 && (f.mode !== 'express' || f.category_id)
    && f.lots.every((l) => l.title.trim().length >= 2 && parseInt(l.quantity, 10) > 0);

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
        lots: f.lots.map((l) => ({ title: l.title.trim(), quantity: parseInt(l.quantity, 10), unit: l.unit || 'unité',
          specifications: l.specifications.trim() || null, target_price: l.target_price ? parseFloat(l.target_price) : null,
          grade: (l.grade || '').trim() || null,
          certificates: (l.certificates || '').split(',').map((c) => c.trim()).filter(Boolean) })),
      });
      localStorage.removeItem(DRAFT_KEY);
      if (photo) {  // photo de la recherche par image : jointe à la demande, relue par l'équipe
        try { await extrasAPI.addRfqAttachment(r.data.id, photoFile(photo)); clearPhoto(); }
        catch { toast.warning(tr('La photo n’a pas pu être jointe : ajoutez-la depuis la page de la demande.', 'Photo could not be attached: add it from the request page.')); }
      }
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
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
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
          {photo && (
            <div className="flex items-center gap-3 border border-slate-200 rounded-lg p-2.5 bg-slate-50">
              <img src={photo} alt={tr('Photo du produit', 'Product photo')} className="w-16 h-16 rounded-md object-cover" />
              <div className="flex-1 text-xs text-slate-600">
                <p className="font-medium text-slate-900 text-sm">{tr('Photo du produit jointe', 'Product photo attached')}</p>
                {tr("Les fournisseurs la verront après relecture par l'équipe. Précisez la quantité et l'usage.", 'Suppliers will see it after a team review. Add the quantity and use.')}
              </div>
              <button type="button" className="text-xs underline text-slate-500" onClick={() => { clearPhoto(); setPhoto(null); }}>{tr('Retirer', 'Remove')}</button>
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
            <Label>{tr('Lots', 'Lots')}</Label>
            {f.lots.map((l, i) => (
              <div key={i} className="border border-slate-200 rounded-lg p-3 space-y-2">
                <div className="flex gap-2">
                  <Input list="rfq-lot-names" value={l.title} onChange={(e) => { setLot(i, 'title', e.target.value); suggest(e.target.value); }} placeholder={tr(`Lot ${i + 1} : ex. Ciment CPJ 42,5`, `Lot ${i + 1}: e.g. Cement`)} />
                  {f.lots.length > 1 && <Button type="button" variant="ghost" size="icon" onClick={() => setF({ ...f, lots: f.lots.filter((_, j) => j !== i) })}><Trash className="w-4 h-4" /></Button>}
                </div>
                <div className="grid grid-cols-3 gap-2">
                  <Input type="number" min="1" value={l.quantity} onChange={(e) => setLot(i, 'quantity', e.target.value)} placeholder={tr('Quantité', 'Qty')} />
                  <Input value={l.unit} onChange={(e) => setLot(i, 'unit', e.target.value)} placeholder={tr('Unité', 'Unit')} />
                  <Input type="number" min="0" value={l.target_price} onChange={(e) => setLot(i, 'target_price', e.target.value)} placeholder={tr('Prix cible (option)', 'Target (opt.)')} />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <Input value={l.grade} onChange={(e) => setLot(i, 'grade', e.target.value)} placeholder={tr('Nuance / qualité (ex. S275, B500)', 'Grade (e.g. S275)')} />
                  <Input value={l.certificates} onChange={(e) => setLot(i, 'certificates', e.target.value)} placeholder={tr('Certificats exigés, séparés par des virgules', 'Required certificates, comma-separated')} />
                </div>
                <Textarea rows={2} value={l.specifications} onChange={(e) => setLot(i, 'specifications', e.target.value)} placeholder={tr('Spécifications, normes, marque…', 'Specs, standards, brand…')} />
              </div>
            ))}
            {f.lots.length < 50 && <Button type="button" variant="outline" size="sm" onClick={() => setF({ ...f, lots: [...f.lots, emptyLot()] })}><Plus className="w-4 h-4 mr-1" />{tr('Ajouter un lot', 'Add a lot')}</Button>}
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
