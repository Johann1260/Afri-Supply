import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { sourcingAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { toast } from 'sonner';

const STEPS = [['new', 'Nouvelle', 'New'], ['qualifying', 'Qualification', 'Qualifying'], ['sourcing', 'Recherche', 'Sourcing'],
  ['quotes_ready', 'Devis reçus', 'Quotes in'], ['closed', 'Close', 'Closed']];

/** Sourcing accompagné : file des demandes, prise en charge, invitation de fournisseurs qualifiés. */
const SourcingTab = () => {
  const tr = useTr();
  const [items, setItems] = useState([]);
  const [openId, setOpenId] = useState(null);
  const [cands, setCands] = useState(null);
  const [picked, setPicked] = useState({});
  const [plan, setPlan] = useState({});          // rfq_id → { call_at, recommendation }
  const pv = (r) => plan[r.id] || { call_at: r.sourcing_call_at ? r.sourcing_call_at.slice(0, 16) : '', recommendation: r.sourcing_recommendation || '' };
  const setPv = (r, k, v) => setPlan({ ...plan, [r.id]: { ...pv(r), [k]: v } });
  const load = useCallback(() => sourcingAPI.adminList().then((r) => setItems(r.data || [])).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  const expand = async (id) => {
    if (openId === id) { setOpenId(null); return; }
    setOpenId(id); setCands(null); setPicked({});
    try { const r = await sourcingAPI.adminCandidates(id); setCands(r.data); } catch { setCands({ invited: [], candidates: [] }); }
  };
  const update = async (id, body, ok) => {
    try { await sourcingAPI.adminUpdate(id, body); toast.success(ok); load(); if (body.invite) expand(id); }
    catch (e) { toast.error(apiError(e, tr('Mise à jour impossible', 'Update failed'))); }
  };

  return (
    <div className="space-y-3">
      <h2 className="font-bold">{tr('Sourcing accompagné', 'Assisted sourcing')}</h2>
      {items.length === 0 && <p className="text-sm text-slate-400">{tr('Aucune demande.', 'No request.')}</p>}
      {items.map((r) => (
        <div key={r.id} className="bg-white border border-slate-200 rounded-xl p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Link to={`/rfq/${r.id}`} className="font-medium hover:text-accent flex-1 min-w-[200px]">{r.title}
              <span className="block text-xs text-slate-500 font-normal">{r.rfq_number} · {r.buyer} · {r.age_days} {tr('j', 'd')} · {r.quote_count || 0} {tr('devis', 'quotes')}</span></Link>
            <select className="h-9 border border-slate-200 rounded-md text-sm px-2" value={r.sourcing_status || 'new'}
              onChange={(e) => update(r.id, { sourcing_status: e.target.value }, tr('Statut mis à jour', 'Status updated'))}>
              {STEPS.map(([v, fr, en]) => <option key={v} value={v}>{tr(fr, en)}</option>)}
            </select>
            {!r.assigned_admin_id && <Button size="sm" variant="outline" onClick={() => update(r.id, { assign_to_me: true }, tr('Demande prise en charge', 'Assigned to you'))}>{tr('Prendre en charge', 'Take it')}</Button>}
            <Button size="sm" variant="ghost" onClick={() => expand(r.id)}>{openId === r.id ? '▲' : tr('Fournisseurs ▼', 'Suppliers ▼')}</Button>
          </div>
          {openId === r.id && (
            <div className="mt-3 border-t pt-3 text-sm space-y-3">
              <div className="grid md:grid-cols-2 gap-3">
                <div>
                  <p className="text-xs text-slate-500 mb-1">{tr("Appel de qualification avec l'acheteur", 'Qualification call with buyer')}</p>
                  <div className="flex gap-2">
                    <Input type="datetime-local" value={pv(r).call_at} onChange={(e) => setPv(r, 'call_at', e.target.value)} />
                    <Button size="sm" variant="outline" disabled={!pv(r).call_at}
                      onClick={() => update(r.id, { call_at: new Date(pv(r).call_at).toISOString() }, tr('Appel planifié, acheteur prévenu', 'Call scheduled'))}>
                      {tr('Planifier', 'Schedule')}</Button>
                  </div>
                </div>
                <div>
                  <p className="text-xs text-slate-500 mb-1">{tr('Recommandation à l’acheteur', 'Recommendation to buyer')}
                    {r.recommendation_published_at && <span className="text-emerald-600"> · {tr('publiée', 'published')}</span>}</p>
                  <Textarea rows={3} value={pv(r).recommendation} onChange={(e) => setPv(r, 'recommendation', e.target.value)}
                    placeholder={tr('Quel fournisseur par lot, et pourquoi (prix livré, délai, conformité, fiabilité)', 'Which supplier per lot, and why')} />
                  <div className="flex gap-2 mt-2">
                    <Button size="sm" variant="outline" onClick={() => update(r.id, { recommendation: pv(r).recommendation }, tr('Brouillon enregistré', 'Draft saved'))}>{tr('Enregistrer', 'Save')}</Button>
                    <Button size="sm" disabled={!pv(r).recommendation.trim()}
                      onClick={() => update(r.id, { recommendation: pv(r).recommendation, publish_recommendation: true }, tr('Recommandation publiée', 'Recommendation published'))}>
                      {tr("Publier à l'acheteur", 'Publish to buyer')}</Button>
                  </div>
                </div>
              </div>
              <div>
              {!cands ? <p className="text-slate-400">…</p> : (<>
                {cands.invited.length > 0 && <p className="text-xs text-slate-500 mb-2">{tr('Déjà invités', 'Invited')} : {cands.invited.length}</p>}
                {cands.candidates.length === 0 ? <p className="text-slate-400">{tr('Aucun fournisseur qualifié dans cette famille.', 'No qualified supplier in this family.')}</p> : (
                  <ul className="space-y-1">
                    {cands.candidates.map((c) => (
                      <li key={c.id}><label className="flex items-center gap-2">
                        <input type="checkbox" checked={!!picked[c.id]} onChange={(e) => setPicked({ ...picked, [c.id]: e.target.checked })} />
                        <span className="flex-1">{c.company_name} <span className="text-xs text-slate-400">· {c.city} · ★ {c.rating || '—'} · {c.completed_orders} {tr('commandes', 'orders')}</span></span>
                      </label></li>
                    ))}
                  </ul>
                )}
                <Button size="sm" className="mt-3" disabled={!Object.values(picked).some(Boolean)}
                  onClick={() => update(r.id, { invite: Object.keys(picked).filter((k) => picked[k]), sourcing_status: 'sourcing' }, tr('Fournisseurs invités', 'Suppliers invited'))}>
                  {tr('Inviter la sélection', 'Invite selection')}</Button>
              </>)}
              </div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
};

export default SourcingTab;
