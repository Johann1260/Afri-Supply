import React, { useCallback, useEffect, useMemo, useState } from 'react';
import TradeDocuments from '../orders/TradeDocuments';
import { useNavigate } from 'react-router-dom';
import { ChatCircleText, DownloadSimple, Trophy, Warning } from '@phosphor-icons/react';
import { Layout } from '../layout';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Textarea } from '../ui/textarea';
import { Label } from '../ui/label';
import { sourcingAPI } from '../../lib/api';
import { useAuth } from '../../context/AuthContext';
import { useTr, useLoc, apiError } from '../../lib/tr';
import { formatPrice, formatDate } from '../../lib/utils';
import { toast } from 'sonner';
import ShareButton from '../common/ShareButton';
import RfqAttachments from './RfqAttachments';
import { confirmDialog } from '../ui/confirm';

const MODES = { standard: ['Ouverte à tous', 'Open to all'], express: ['Express (fournisseurs invités)', 'Express (invited suppliers)'], accompanied: ['Sourcing accompagné', 'Assisted sourcing'] };

// Lignes regroupées par lot (nom du lot), dans l'ordre de saisie ; une ancienne demande sans nom de lot
// garde une ligne par lot.
const groupLots = (lots = [], tr) => {
  const out = [];
  lots.forEach((l) => {
    const name = l.lot_group || `${tr('Lot', 'Lot')} ${l.position}`;
    const g = out.find(([n]) => n === name);
    if (g) g[1].push(l); else out.push([name, [l]]);
  });
  return out;
};

/** Demande de devis par lots : questions-réponses, devis par lot (fournisseur), comparatif pondéré et attribution (acheteur). */
const LotRFQView = ({ rfqId }) => {
  const tr = useTr();
  const { u } = useLoc();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [d, setD] = useState(null);
  const [cmp, setCmp] = useState(null);
  const [weights, setWeights] = useState({ w_price: 60, w_delay: 25, w_rating: 15 });
  const [choice, setChoice] = useState({});       // lot_id → quotation_id
  const [question, setQuestion] = useState('');
  const [answers, setAnswers] = useState({});
  const [quote, setQuote] = useState({ lines: {}, delivery_time_days: '', delivery_fee: '', validity_days: 15, conditions: '' });
  const [busy, setBusy] = useState(false);

  const isSupplier = user?.user_type === 'supplier';
  const load = useCallback(async () => {
    try { const r = await sourcingAPI.details(rfqId); setD(r.data); }
    catch (e) { toast.error(apiError(e, tr('Demande introuvable', 'Request not found'))); navigate('/rfq'); }
  }, [rfqId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load]);

  const isBuyer = ['buyer', 'admin'].includes(user?.user_type);
  const loadCmp = useCallback(async () => {
    try {
      const r = await sourcingAPI.comparison(rfqId, weights);
      setCmp(r.data);
      setChoice((c) => Object.keys(c).length ? c : Object.fromEntries(r.data.lots.filter((l) => l.best).map((l) => [l.id, l.best])));
    } catch { /* pas encore de devis ou pas acheteur */ }
  }, [rfqId, weights]);
  useEffect(() => { if (d && isBuyer) { const id = setTimeout(loadCmp, 250); return () => clearTimeout(id); } return undefined; }, [d, isBuyer, loadCmp]);

  const act = async (fn, ok) => {
    setBusy(true);
    try { const r = await fn(); if (ok) toast.success(ok); await load(); return r; }
    catch (e) { toast.error(apiError(e, tr('Action impossible', 'Action failed'))); return null; }
    finally { setBusy(false); }
  };

  const quoteTotal = useMemo(() => (d?.lots || []).reduce((s, l) => s + (parseFloat(quote.lines[l.id]?.unit_price) || 0) * l.quantity, 0)
    + (parseFloat(quote.delivery_fee) || 0), [d, quote]);

  if (!d) return <Layout><div className="max-w-5xl mx-auto px-4 py-12"><div className="h-40 bg-slate-100 rounded-xl animate-pulse" /></div></Layout>;

  const open = ['open', 'comparing'].includes(d.status);
  const submitQuote = () => {
    const lines = d.lots.filter((l) => quote.lines[l.id]?.unit_price !== undefined && quote.lines[l.id]?.unit_price !== '')
      .map((l) => ({ lot_id: l.id, unit_price: parseFloat(quote.lines[l.id].unit_price), compliant: quote.lines[l.id].compliant !== false,
                     note: quote.lines[l.id].note || null }));
    if (!lines.length) { toast.error(tr('Chiffrez au moins un lot', 'Price at least one lot')); return; }
    act(() => sourcingAPI.quote(rfqId, { lines, delivery_time_days: parseInt(quote.delivery_time_days || '0', 10),
      delivery_fee: parseFloat(quote.delivery_fee || '0'), validity_days: parseInt(quote.validity_days || '15', 10),
      conditions: quote.conditions || null }), tr('Devis envoyé', 'Quote sent'));
  };
  const award = async () => {
    const awards = Object.entries(choice).filter(([, q]) => q).map(([lot_id, quotation_id]) => ({ lot_id, quotation_id }));
    if (!awards.length) return;
    if (!(await confirmDialog(tr('Attribuer ces lots ? Les autres offres seront refusées.', 'Award these lots? Other offers will be declined.')))) return;
    const r = await act(() => sourcingAPI.award(rfqId, awards), tr('Lots attribués', 'Lots awarded'));
    if (r?.data?.orders?.length) navigate(`/orders/${r.data.orders[0].id}`);
  };
  const extend = () => {
    const days = parseInt(window.prompt(tr('Prolonger de combien de jours ?', 'Extend by how many days?'), '7') || '', 10);
    if (!days || days < 1 || days > 60) return;
    const base = d.closes_at && new Date(d.closes_at) > new Date() ? new Date(d.closes_at) : new Date();
    base.setDate(base.getDate() + days);
    act(() => sourcingAPI.extend(rfqId, base.toISOString()), tr('Date limite prolongée', 'Deadline extended'));
  };
  const pdf = async () => {
    try {
      const r = await sourcingAPI.comparisonPdf(rfqId);
      const url = URL.createObjectURL(r.data); const a = document.createElement('a');
      a.href = url; a.download = `comparatif-${d.rfq_number}.pdf`; a.click(); URL.revokeObjectURL(url);
    } catch { toast.error(tr('PDF indisponible', 'PDF unavailable')); }
  };

  return (
    <Layout>
      <div className="max-w-5xl mx-auto px-4 py-6 space-y-6">
        <div>
          <button onClick={() => navigate('/rfq')} className="text-sm text-slate-500 hover:text-primary">← {tr('Demandes de devis', 'Quote requests')}</button>
          <p className="text-xs font-mono text-slate-400 mt-3">{d.rfq_number}</p>
          <h1 className="text-2xl font-bold">{d.title}</h1>
          <div className="flex flex-wrap gap-2 mt-2 text-xs">
            <span className="px-2 py-1 rounded-full bg-primary/10 text-primary">{tr(...(MODES[d.mode] || MODES.standard))}</span>
            <span className="px-2 py-1 rounded-full bg-slate-100">{d.delivery_location}</span>
            {d.delivery_deadline && <span className="px-2 py-1 rounded-full bg-slate-100">{tr('Livraison avant le', 'Deliver by')} {formatDate(d.delivery_deadline)}</span>}
            {d.closes_at && <span className="px-2 py-1 rounded-full bg-slate-100">{tr('Clôture', 'Closes')} {formatDate(d.closes_at)}</span>}
            {isBuyer && user?.user_type !== 'admin' && open && (
              <button onClick={extend} className="px-2 py-1 rounded-full border border-slate-200 hover:border-primary hover:text-primary">
                {tr('Prolonger', 'Extend')}
              </button>
            )}
            <ShareButton title={d.title} className="ml-auto" />
            {d.invited_count > 0 && <span className="px-2 py-1 rounded-full bg-slate-100">{d.invited_count} {tr('fournisseurs invités', 'invited suppliers')}</span>}
          </div>
          {d.description && <p className="text-sm text-slate-600 mt-3 whitespace-pre-line">{d.description}</p>}
          {d.mode === 'accompanied' && !isSupplier && (
            <p className="text-sm bg-blue-50 border border-blue-200 rounded-lg p-3 mt-3 text-blue-800">
              {tr("Un chargé de sourcing AfriSupply recherche les fournisseurs pour vous. Vous serez prévenu dès que les devis arrivent.",
                  'An AfriSupply sourcing officer is finding suppliers for you. You will be notified when quotes arrive.')}
            </p>
          )}
        </div>

        {(d.sourcing_call_at || d.sourcing_recommendation) && (
          <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-4 text-sm space-y-2">
            {d.sourcing_call_at && <p>📞 {tr('Appel avec votre chargé de sourcing le', 'Call with your sourcing officer on')} <strong>{new Date(d.sourcing_call_at).toLocaleString()}</strong></p>}
            {d.sourcing_recommendation && (<>
              <p className="font-semibold">{tr('Recommandation AfriSupply', 'AfriSupply recommendation')}</p>
              <p className="whitespace-pre-line">{d.sourcing_recommendation}</p>
            </>)}
          </div>
        )}

        <RfqAttachments rfqId={rfqId} buyerId={d.buyer_id} />

        {/* Lots : un tableau par lot, une ligne par produit */}
        {groupLots(d.lots, tr).map(([name, lines]) => (
        <div key={name} className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <p className="px-4 py-2.5 bg-slate-50 border-b border-slate-200 font-semibold text-sm text-slate-900">{name}
            <span className="ml-2 text-xs font-normal text-slate-500">{lines.length} {tr(lines.length > 1 ? 'produits' : 'produit', lines.length > 1 ? 'products' : 'product')}</span></p>
          <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[720px] table-fixed">
            <thead className="text-xs text-slate-500"><tr className="border-b border-slate-100">
              <th className="text-left px-3 py-2 w-14">{tr('Item', 'Item')}</th>
              <th className="text-left px-3 py-2 w-[26%]">{tr('Désignation produit', 'Product description')}</th>
              <th className="text-left px-3 py-2 w-24">{tr('Quantité', 'Quantity')}</th>
              <th className="text-left px-3 py-2 w-20">{tr('Unité', 'Unit')}</th>
              <th className="text-left px-3 py-2 w-24">{tr('Nuance', 'Grade')}</th>
              <th className="text-left px-3 py-2">{tr('Spécifications', 'Specifications')}</th>
              <th className="text-left px-3 py-2">{tr('Certificats attendus', 'Required certificates')}</th>
              {d.can_quote && <th className="text-left px-3 py-2 w-44">{tr('Votre prix unitaire', 'Your unit price')}</th>}
            </tr></thead>
            <tbody className="divide-y">
              {lines.map((l, k) => (
                <tr key={l.id} className="align-top">
                  <td className="px-3 py-3 text-slate-500">{k + 1}</td>
                  <td className="px-3 py-3 font-medium">{l.title}{l.target_price ? <p className="text-xs text-slate-400 font-normal">{tr('Prix cible', 'Target')} {formatPrice(l.target_price)}</p> : null}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{l.quantity}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{u(l.unit, l.quantity)}</td>
                  <td className="px-3 py-3">{l.grade || '—'}</td>
                  <td className="px-3 py-3 text-slate-500 whitespace-pre-line">{l.specifications || '—'}</td>
                  <td className="px-3 py-3 text-slate-500">{(l.certificates || []).join(', ') || '—'}</td>
                  {d.can_quote && (
                    <td className="px-3 py-3 space-y-1 min-w-[160px]">
                      <Input type="number" min="0" placeholder="XAF" value={quote.lines[l.id]?.unit_price ?? ''}
                        onChange={(e) => setQuote((q) => ({ ...q, lines: { ...q.lines, [l.id]: { ...q.lines[l.id], unit_price: e.target.value } } }))} />
                      <label className="flex items-center gap-1 text-xs text-slate-500">
                        <input type="checkbox" checked={quote.lines[l.id]?.compliant !== false}
                          onChange={(e) => setQuote((q) => ({ ...q, lines: { ...q.lines, [l.id]: { ...q.lines[l.id], compliant: e.target.checked } } }))} />
                        {tr('Conforme au cahier des charges', 'Matches the specs')}
                      </label>
                      {quote.lines[l.id]?.compliant === false && (
                        <Input placeholder={tr('Écart proposé', 'Proposed variant')} value={quote.lines[l.id]?.note || ''}
                          onChange={(e) => setQuote((q) => ({ ...q, lines: { ...q.lines, [l.id]: { ...q.lines[l.id], note: e.target.value } } }))} />
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </div>
        ))}

        {/* Formulaire de devis (fournisseur) */}
        {d.can_quote && (
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <h2 className="font-semibold">{tr('Votre devis', 'Your quote')}</h2>
            <p className="text-xs text-slate-500">{tr('Vous pouvez ne chiffrer que certains lots. Un seul devis par fournisseur.', 'You may price only some lots. One quote per supplier.')}</p>
            <div className="grid sm:grid-cols-3 gap-3">
              <div><Label>{tr('Délai de livraison (jours)', 'Lead time (days)')}</Label><Input type="number" min="0" className="mt-1" value={quote.delivery_time_days} onChange={(e) => setQuote({ ...quote, delivery_time_days: e.target.value })} /></div>
              <div><Label>{tr('Frais de livraison (XAF)', 'Delivery fee (XAF)')}</Label><Input type="number" min="0" className="mt-1" value={quote.delivery_fee} onChange={(e) => setQuote({ ...quote, delivery_fee: e.target.value })} /></div>
              <div><Label>{tr('Validité (jours)', 'Valid for (days)')}</Label><Input type="number" min="1" className="mt-1" value={quote.validity_days} onChange={(e) => setQuote({ ...quote, validity_days: e.target.value })} /></div>
            </div>
            <Textarea rows={2} placeholder={tr('Conditions (paiement, garantie…)', 'Terms (warranty…)')} value={quote.conditions} onChange={(e) => setQuote({ ...quote, conditions: e.target.value })} />
            <div className="flex items-center justify-between flex-wrap gap-3">
              <p className="text-sm">{tr('Total', 'Total')} : <strong>{formatPrice(quoteTotal)}</strong></p>
              <div className="flex gap-2">
                {d.invitation && !d.invitation.declined_at && (
                  <Button variant="outline" disabled={busy} onClick={() => {
                    const reason = window.prompt(tr('Pourquoi déclinez-vous ? (aide l\'acheteur)', 'Why do you decline?'));
                    if (reason && reason.trim().length >= 3) act(() => sourcingAPI.decline(rfqId, reason.trim()), tr('Invitation déclinée', 'Invitation declined'));
                  }}>{tr('Décliner', 'Decline')}</Button>
                )}
                <Button disabled={busy || quote.delivery_time_days === ''} onClick={submitQuote}>{tr('Envoyer le devis', 'Send quote')}</Button>
              </div>
            </div>
          </div>
        )}
        {isSupplier && d.my_quotation_id && (
          <div className="bg-white border border-slate-200 rounded-xl p-5">
            <h2 className="font-semibold mb-1">{tr('Certificats de votre devis', 'Certificates for your quote')}</h2>
            <p className="text-xs text-slate-500 mb-2">{tr("Visibles de l'acheteur seulement : certificats de conformité, fiches techniques…", 'Visible to the buyer only: compliance certificates, datasheets…')}</p>
            <TradeDocuments target="quotation" id={d.my_quotation_id} canUpload compact />
          </div>
        )}
        {isSupplier && !d.can_quote && open && (
          <p className="text-sm text-slate-500 bg-slate-50 rounded-lg p-3">{tr('Vous avez déjà répondu à cette demande, ou elle est réservée aux fournisseurs invités.', 'You already answered, or this request is for invited suppliers only.')}</p>
        )}

        {/* Questions / réponses */}
        <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
          <h2 className="font-semibold flex items-center gap-2"><ChatCircleText className="w-5 h-5" />{tr('Questions des fournisseurs', 'Supplier questions')}</h2>
          <p className="text-xs text-slate-500">{tr("Les réponses de l'acheteur sont visibles par tous les fournisseurs : même information pour tous.", "The buyer's answers are visible to all suppliers: same information for everyone.")}</p>
          {d.questions.length === 0 && <p className="text-sm text-slate-400">{tr('Aucune question.', 'No questions.')}</p>}
          {d.questions.map((q) => (
            <div key={q.id} className="border-l-2 border-slate-200 pl-3 text-sm">
              <p><span className="text-slate-400 text-xs">{q.asked_by} · </span>{q.question}</p>
              {q.answer ? <p className="text-primary mt-1">↳ {q.answer}</p> : isBuyer && user?.user_type !== 'admin' ? (
                <div className="flex gap-2 mt-2">
                  <Input value={answers[q.id] || ''} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} placeholder={tr('Votre réponse', 'Your answer')} />
                  <Button size="sm" disabled={busy || (answers[q.id] || '').trim().length < 3}
                    onClick={() => act(() => sourcingAPI.answer(q.id, answers[q.id].trim()), tr('Réponse publiée', 'Answer posted'))}>{tr('Répondre', 'Reply')}</Button>
                </div>
              ) : <p className="text-xs text-slate-400 mt-1">{tr('En attente de réponse', 'Awaiting answer')}</p>}
            </div>
          ))}
          {isSupplier && open && (
            <div className="flex gap-2">
              <Input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={tr("Poser une question à l'acheteur", 'Ask the buyer a question')} />
              <Button disabled={busy || question.trim().length < 3}
                onClick={async () => { await act(() => sourcingAPI.ask(rfqId, question.trim()), tr('Question envoyée', 'Question sent')); setQuestion(''); }}>
                {tr('Envoyer', 'Send')}</Button>
            </div>
          )}
        </div>

        {/* Comparatif (acheteur) */}
        {isBuyer && cmp && (
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h2 className="font-semibold">{tr('Comparatif des offres', 'Offer comparison')}</h2>
              <Button variant="outline" size="sm" onClick={pdf}><DownloadSimple className="w-4 h-4 mr-1" />PDF</Button>
            </div>
            <div className="grid sm:grid-cols-3 gap-3 text-xs">
              {[['w_price', 'Poids du prix', 'Price weight'], ['w_delay', 'Poids du délai', 'Lead-time weight'], ['w_rating', 'Poids de la note', 'Rating weight']].map(([k, fr, en]) => (
                <label key={k} className="space-y-1"><span className="text-slate-500">{tr(fr, en)} : {weights[k]}</span>
                  <input type="range" min="0" max="100" value={weights[k]} className="w-full" onChange={(e) => setWeights({ ...weights, [k]: parseInt(e.target.value, 10) })} /></label>
              ))}
            </div>
            {cmp.lots.map((lot) => (
              <div key={lot.id}>
                <p className="text-sm font-medium mb-2">{lot.lot_group ? `${lot.lot_group} · ` : `${lot.position}. `}{lot.title} <span className="text-slate-400 font-normal">· {lot.quantity} {u(lot.unit, lot.quantity)}</span></p>
                {lot.offers.length === 0 ? <p className="text-xs text-slate-400 mb-2">{tr('Aucune offre pour ce lot.', 'No offer for this lot.')}</p> : (
                  <div className="overflow-x-auto"><table className="w-full text-xs min-w-[560px]">
                    <thead className="text-slate-500"><tr>
                      <th className="text-left py-1">{open ? tr('Choix', 'Pick') : ''}</th><th className="text-left">{tr('Fournisseur', 'Supplier')}</th>
                      <th className="text-right">{tr('Prix unit.', 'Unit')}</th><th className="text-right">Total</th><th className="text-right">{tr('Délai', 'Days')}</th>
                      <th className="text-right">{tr('Note', 'Rating')}</th><th className="text-right">Score</th></tr></thead>
                    <tbody className="divide-y">
                      {lot.offers.map((o, i) => (
                        <tr key={o.line_id} className={o.awarded ? 'bg-green-50' : ''}>
                          <td className="py-2">{open
                            ? <input type="radio" name={`lot-${lot.id}`} checked={choice[lot.id] === o.quotation_id} onChange={() => setChoice({ ...choice, [lot.id]: o.quotation_id })} />
                            : o.awarded && <Trophy className="w-4 h-4 text-green-600" weight="fill" />}</td>
                          <td>{o.supplier}{i === 0 && <span className="ml-1 text-[10px] bg-accent/10 text-accent px-1 rounded">{tr('meilleur score', 'top')}</span>}
                            {!o.compliant && <span className="block text-orange-600 flex items-center gap-1"><Warning className="w-3 h-3" />{o.note || tr('Écart déclaré', 'Variant')}</span>}
                            {o.admin_note && <span className="block text-xs text-emerald-700">AfriSupply : {o.admin_note}</span>}</td>
                          <td className="text-right">{formatPrice(o.unit_price)}</td><td className="text-right">{formatPrice(o.total)}</td>
                          <td className="text-right">{o.delivery_time_days} j</td><td className="text-right">{o.rating || '—'}</td>
                          <td className="text-right font-semibold">{o.score}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table></div>
                )}
              </div>
            ))}
            {(() => {
              // Certificats joints par chaque fournisseur à son devis (F4.5) : un bloc par devis
              const seen = new Map();
              cmp.lots.forEach((lot) => lot.offers.forEach((o) => { if (!seen.has(o.quotation_id)) seen.set(o.quotation_id, o.supplier); }));
              return seen.size > 0 && (
                <div className="border-t pt-3 space-y-2">
                  <p className="text-sm font-medium">{tr('Certificats des fournisseurs', 'Supplier certificates')}</p>
                  {[...seen.entries()].map(([qid, name]) => (
                    <div key={qid} className="text-xs"><span className="text-slate-500">{name}</span>
                      <TradeDocuments target="quotation" id={qid} compact />
                    </div>
                  ))}
                </div>
              );
            })()}
            {open && (
              <div className="flex items-center justify-between flex-wrap gap-2 border-t pt-3">
                <p className="text-xs text-slate-500">{tr("Une commande à payer est créée par fournisseur retenu, frais de livraison du devis inclus. Le paiement reste protégé jusqu'à la réception.", 'One order to pay is created per selected supplier, quote delivery fee included. Payment stays protected until receipt.')}</p>
                <Button className="bg-accent hover:bg-accent-hover" disabled={busy || !Object.values(choice).some(Boolean)} onClick={award}>{tr('Attribuer les lots choisis', 'Award selected lots')}</Button>
              </div>
            )}
          </div>
        )}
      </div>
    </Layout>
  );
};

export default LotRFQView;
