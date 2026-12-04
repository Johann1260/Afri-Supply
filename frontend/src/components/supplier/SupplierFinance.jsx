import React, { useEffect, useState } from 'react';
import { DownloadSimple } from '@phosphor-icons/react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { financeAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { formatPrice, formatDate } from '../../lib/utils';
import { toast } from 'sonner';

const STATUS = { due: ['À verser', 'Due'], batched: ['Virement en cours', 'Being paid'], paid: ['Versé', 'Paid'] };

/** Gains du fournisseur : séquestre, sommes dues, versements, relevé mensuel, coordonnées de paiement. */
const SupplierFinance = () => {
  const tr = useTr();
  const [data, setData] = useState(null);
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7));
  const [pd, setPd] = useState({ method: 'mobile_money', holder_name: '', network: 'MTN', phone_number: '', bank_name: '', account_number: '' });
  const [saving, setSaving] = useState(false);

  const load = () => financeAPI.mine().then((r) => {
    setData(r.data);
    if (r.data.payout_details) setPd((p) => ({ ...p, ...r.data.payout_details }));
  }).catch(() => setData({ error: true }));
  useEffect(() => { load(); }, []);

  const download = async () => {
    try {
      const r = await financeAPI.statement(month);
      const url = URL.createObjectURL(r.data);
      const a = document.createElement('a'); a.href = url; a.download = `releve-afrisupply-${month}.pdf`; a.click();
      URL.revokeObjectURL(url);
    } catch (e) { toast.error(tr('Relevé indisponible pour ce mois', 'No statement for this month')); }
  };

  const savePd = async () => {
    setSaving(true);
    try {
      const body = pd.method === 'mobile_money'
        ? { method: pd.method, holder_name: pd.holder_name, network: pd.network, phone_number: pd.phone_number }
        : { method: pd.method, holder_name: pd.holder_name, bank_name: pd.bank_name, account_number: pd.account_number };
      await financeAPI.setPayoutDetails(body);
      toast.success(tr('Coordonnées enregistrées', 'Payout details saved'));
    } catch (e) { toast.error(apiError(e, tr('Enregistrement impossible', 'Could not save'))); }
    finally { setSaving(false); }
  };

  if (!data) return <div className="h-40 bg-slate-100 rounded-xl animate-pulse" />;
  if (data.error) return <p className="text-sm text-slate-500">{tr('Données indisponibles.', 'Data unavailable.')}</p>;

  const tiles = [
    [tr('Bloqué en séquestre', 'Held in escrow'), data.escrowed, tr(`${data.escrowed_orders} commande(s) en cours`, `${data.escrowed_orders} order(s) in progress`)],
    [tr('À vous verser', 'Due to you'), data.due, tr('Après réception conforme', 'After conforming receipt')],
    [tr('Virement en cours', 'Being paid'), data.in_transfer, ''],
    [tr('Déjà versé', 'Paid out'), data.paid, tr(`Commissions : ${formatPrice(data.commissions)}`, `Fees: ${formatPrice(data.commissions)}`)],
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {tiles.map(([label, value, sub]) => (
          <div key={label} className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="font-heading font-bold text-xl mt-1">{formatPrice(value)}</p>
            {sub && <p className="text-xs text-slate-400 mt-1">{sub}</p>}
          </div>
        ))}
      </div>
      <p className="text-xs text-slate-500">
        {tr(`Commission AfriSupply : ${data.commission_default} % de la marchandise (la livraison vous revient en entier). Fonds libérés à la réception conforme, ou 14 jours après la livraison sans réclamation.`,
            `AfriSupply fee: ${data.commission_default}% of goods (delivery is yours in full). Funds are released on conforming receipt, or 14 days after delivery with no claim.`)}
      </p>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h3 className="font-semibold mb-3">{tr('Coordonnées de versement', 'Payout details')}</h3>
          {!data.payout_details && (
            <p className="text-xs text-orange-700 bg-orange-50 rounded p-2 mb-3">{tr('Renseignez-les pour recevoir vos paiements.', 'Add them to receive your payouts.')}</p>
          )}
          <div className="grid grid-cols-2 gap-2 mb-3">
            {[['mobile_money', 'Mobile Money'], ['bank_transfer', tr('Virement', 'Bank')]].map(([v, l]) => (
              <button key={v} type="button" onClick={() => setPd({ ...pd, method: v })}
                className={`border rounded-lg py-2 text-sm ${pd.method === v ? 'border-accent bg-accent/5 font-medium' : 'border-slate-200'}`}>{l}</button>
            ))}
          </div>
          <div className="space-y-3">
            <div><Label>{tr('Titulaire', 'Account holder')}</Label><Input className="mt-1" value={pd.holder_name || ''} onChange={(e) => setPd({ ...pd, holder_name: e.target.value })} /></div>
            {pd.method === 'mobile_money' ? (
              <div className="grid grid-cols-3 gap-2">
                <div><Label>{tr('Réseau', 'Network')}</Label>
                  <select className="mt-1 w-full h-10 border border-slate-200 rounded-md px-2 text-sm" value={pd.network || 'MTN'} onChange={(e) => setPd({ ...pd, network: e.target.value })}>
                    <option value="MTN">MTN</option><option value="Orange">Orange</option></select></div>
                <div className="col-span-2"><Label>{tr('Numéro', 'Number')}</Label><Input className="mt-1" inputMode="tel" value={pd.phone_number || ''} onChange={(e) => setPd({ ...pd, phone_number: e.target.value })} placeholder="+237 6XX XXX XXX" /></div>
              </div>
            ) : (
              <>
                <div><Label>{tr('Banque', 'Bank')}</Label><Input className="mt-1" value={pd.bank_name || ''} onChange={(e) => setPd({ ...pd, bank_name: e.target.value })} /></div>
                <div><Label>{tr('RIB / numéro de compte', 'Account number')}</Label><Input className="mt-1" value={pd.account_number || ''} onChange={(e) => setPd({ ...pd, account_number: e.target.value })} /></div>
              </>
            )}
            <Button className="w-full" disabled={saving || (pd.holder_name || '').trim().length < 2} onClick={savePd}>{tr('Enregistrer', 'Save')}</Button>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h3 className="font-semibold mb-3">{tr('Relevé mensuel', 'Monthly statement')}</h3>
          <div className="flex gap-2">
            <Input type="month" value={month} onChange={(e) => setMonth(e.target.value)} className="flex-1" />
            <Button variant="outline" onClick={download}><DownloadSimple className="w-4 h-4 mr-1" />PDF</Button>
          </div>
          <h3 className="font-semibold mt-6 mb-2">{tr('Derniers versements', 'Recent payouts')}</h3>
          {data.payouts.length === 0 ? <p className="text-sm text-slate-400">{tr('Aucun pour le moment.', 'None yet.')}</p> : (
            <ul className="divide-y text-sm max-h-72 overflow-y-auto">
              {data.payouts.map((p) => (
                <li key={p.id} className="py-2 flex justify-between gap-3">
                  <div><p className="font-mono text-xs">{p.order_number}</p><p className="text-xs text-slate-400">{formatDate(p.created_at)} · {tr(...(STATUS[p.status] || [p.status, p.status]))}</p></div>
                  <div className="text-right"><p className="font-medium">{formatPrice(p.net)}</p><p className="text-xs text-slate-400">−{formatPrice(p.commission)}</p></div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
};

export default SupplierFinance;
