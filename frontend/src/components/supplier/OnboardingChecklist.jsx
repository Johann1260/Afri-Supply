import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle, Circle } from '@phosphor-icons/react';
import { financeAPI } from '../../lib/api';
import { useTr } from '../../lib/tr';

const STEPS = {
  profile:        ['Profil entreprise (NUI, RCCM, ville)', 'Company profile (tax ID, trade register, city)', '/profile'],
  documents:      ['Pièces justificatives envoyées', 'Supporting documents uploaded', '/profile'],
  families:       ['Familles de produits choisies', 'Product families selected', '/profile'],
  delivery_zones: ['Zones et frais de livraison', 'Delivery zones and fees', null],
  payout:         ['Coordonnées de versement', 'Payout details', null],
  first_product:  ['Premier produit publié', 'First product listed', '/dashboard/products/new'],
};
const STATUS = {
  pending_review: ['Dossier en cours de vérification.', 'Your file is being reviewed.'],
  info_requested: ['Informations complémentaires demandées :', 'More information requested:'],
  rejected: ['Dossier refusé :', 'Application rejected:'],
};

/** Les six étapes avant de vendre ; disparaît une fois tout terminé et le compte actif. */
const OnboardingChecklist = ({ onGoTab }) => {
  const tr = useTr();
  const [d, setD] = useState(null);
  useEffect(() => { financeAPI.onboarding().then((r) => setD(r.data)).catch(() => {}); }, []);
  if (!d || (d.completed === d.total && d.account_status === 'active')) return null;
  const st = STATUS[d.account_status];
  return (
    <div className="bg-white border border-primary/20 rounded-xl p-5 mb-8">
      <div className="flex items-center justify-between mb-3">
        <h2 className="font-bold">{tr('Prêt à vendre', 'Ready to sell')}</h2>
        <span className="text-sm text-slate-500">{d.completed}/{d.total}</span>
      </div>
      <div className="h-2 bg-slate-100 rounded-full mb-4"><div className="h-2 bg-primary rounded-full" style={{ width: `${(100 * d.completed) / d.total}%` }} /></div>
      {st && <p className={`text-sm mb-3 ${d.account_status === 'pending_review' ? 'text-slate-600' : 'text-orange-700'}`}>{tr(...st)} {d.kyc_note || ''}</p>}
      <ul className="grid sm:grid-cols-2 gap-2 text-sm">
        {d.steps.map((s) => {
          const [fr, en, href] = STEPS[s.key] || [s.key, s.key, null];
          const label = tr(fr, en);
          const Icon = s.done ? CheckCircle : Circle;
          return (
            <li key={s.key} className="flex items-center gap-2">
              <Icon className={`w-5 h-5 flex-shrink-0 ${s.done ? 'text-green-600' : 'text-slate-300'}`} weight={s.done ? 'fill' : 'regular'} />
              {s.done ? <span className="text-slate-500">{label}</span>
                : href ? <Link to={href} className="text-accent hover:underline">{label}</Link>
                : <button type="button" className="text-accent hover:underline text-left" onClick={() => onGoTab?.(s.key === 'payout' ? 'finance' : 'delivery')}>{label}</button>}
            </li>
          );
        })}
      </ul>
    </div>
  );
};

export default OnboardingChecklist;
