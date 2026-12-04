import React, { useEffect, useState } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { categoriesAPI, extrasAPI } from '../../lib/api';
import { toast } from 'sonner';

/** A6.5 : attributs attendus par famille de produits (ex. Acier : Nuance, Épaisseur). Ils sont proposés
 * aux fournisseurs dans la fiche produit (F2.2) et servent de filtres techniques au catalogue (B1.3). */
const CategoryAttributesTab = () => {
  const [cats, setCats] = useState([]);
  const [sel, setSel] = useState('');
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { categoriesAPI.getAll().then((r) => setCats(r.data || [])).catch(() => {}); }, []);
  useEffect(() => {
    if (!sel) { setText(''); return; }
    extrasAPI.categoryAttributes(sel).then((r) => setText((r.data?.attributes || []).join('\n'))).catch(() => setText(''));
  }, [sel]);
  const save = async () => {
    setBusy(true);
    try {
      const attributes = text.split(/[\n,]/).map((a) => a.trim()).filter(Boolean);
      const r = await extrasAPI.setCategoryAttributes(sel, attributes);
      setText((r.data?.attributes || attributes).join('\n'));
      toast.success('Attributs enregistrés');
    } catch (e) { toast.error(e.response?.data?.detail || 'Enregistrement impossible'); }
    finally { setBusy(false); }
  };
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3 max-w-xl" data-testid="category-attributes-tab">
      <h2 className="font-bold">Attributs par famille</h2>
      <p className="text-xs text-slate-500">Un attribut par ligne. Ils sont proposés aux fournisseurs dans la fiche produit et servent de filtres au catalogue.</p>
      <select className="w-full h-10 border border-slate-200 rounded-md px-2 text-sm" value={sel} onChange={(e) => setSel(e.target.value)}>
        <option value="">— Choisir une famille —</option>
        {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
      {sel && (<>
        <textarea rows={8} className="w-full border border-slate-200 rounded-md p-2 text-sm" value={text}
                  onChange={(e) => setText(e.target.value)} placeholder={'Nuance\nÉpaisseur (mm)\nNorme'} />
        <Button disabled={busy} onClick={save}>Enregistrer</Button>
      </>)}
      {!sel && <Input disabled placeholder="Sélectionnez une famille pour modifier ses attributs" />}
    </div>
  );
};

export default CategoryAttributesTab;
