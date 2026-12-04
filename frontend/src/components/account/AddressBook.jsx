import React, { useEffect, useState } from 'react';
import { MapPin, Trash, Star } from '@phosphor-icons/react';
import { toast } from 'sonner';
import { addressesAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';

const EMPTY = { label: '', address: '', city: '', contact_phone: '' };

/** Carnet d'adresses de livraison (B3.3) : choisi ensuite au paiement. */
const AddressBook = () => {
  const tr = useTr();
  const [rows, setRows] = useState([]);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const load = () => addressesAPI.list().then((r) => setRows(r.data || [])).catch(() => {});
  useEffect(() => { load(); }, []);

  const add = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await addressesAPI.create({ ...form, contact_phone: form.contact_phone || null });
      setForm(EMPTY); load();
      toast.success(tr('Adresse enregistrée', 'Address saved'));
    } catch (err) { toast.error(apiError(err, tr('Enregistrement impossible', 'Could not save'))); }
    finally { setBusy(false); }
  };
  const makeDefault = async (a) => {
    try { await addressesAPI.update(a.id, { ...a, is_default: true }); load(); }
    catch (err) { toast.error(apiError(err, tr('Modification impossible', 'Could not update'))); }
  };
  const remove = async (a) => {
    try { await addressesAPI.remove(a.id); load(); }
    catch (err) { toast.error(apiError(err, tr('Suppression impossible', 'Could not delete'))); }
  };

  return (
    <Card data-testid="address-book">
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <MapPin className="w-5 h-5" /> {tr('Adresses de livraison', 'Delivery addresses')}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {rows.length > 0 ? (
          <ul className="divide-y divide-slate-100">
            {rows.map((a) => (
              <li key={a.id} className="py-2 flex items-start gap-3 text-sm">
                <div className="flex-1">
                  <p className="font-medium text-slate-900">{a.label}
                    {a.is_default && <span className="ml-2 text-xs text-primary">{tr('par défaut', 'default')}</span>}</p>
                  <p className="text-slate-500">{a.address}, {a.city}{a.contact_phone ? ` · ${a.contact_phone}` : ''}</p>
                </div>
                {!a.is_default && (
                  <button type="button" className="text-slate-400 hover:text-primary" onClick={() => makeDefault(a)}
                          title={tr('Adresse par défaut', 'Set as default')}><Star className="w-4 h-4" /></button>
                )}
                <button type="button" className="text-slate-400 hover:text-red-600" onClick={() => remove(a)}
                        title={tr('Supprimer', 'Delete')}><Trash className="w-4 h-4" /></button>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-slate-500">{tr('Aucune adresse enregistrée.', 'No saved address.')}</p>}
        <form onSubmit={add} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div><Label>{tr('Nom (dépôt, chantier…)', 'Name (warehouse, site…)')}</Label>
            <Input required maxLength={60} value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} /></div>
          <div><Label>{tr('Ville', 'City')}</Label>
            <Input required minLength={2} value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} /></div>
          <div className="sm:col-span-2"><Label>{tr('Adresse', 'Address')}</Label>
            <Input required minLength={3} value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></div>
          <div><Label>{tr('Téléphone sur place (facultatif)', 'On-site phone (optional)')}</Label>
            <Input value={form.contact_phone} onChange={(e) => setForm({ ...form, contact_phone: e.target.value })} /></div>
          <div className="flex items-end"><Button type="submit" disabled={busy}>{tr('Ajouter', 'Add')}</Button></div>
        </form>
      </CardContent>
    </Card>
  );
};

export default AddressBook;
