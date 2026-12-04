import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { EnvelopeOpen } from '@phosphor-icons/react';
import { sourcingAPI } from '../../lib/api';
import { useTr } from '../../lib/tr';
import { formatDate } from '../../lib/utils';

/** Demandes de devis auxquelles le fournisseur est invité (express ou sourcing accompagné). */
const SupplierInvitations = () => {
  const tr = useTr();
  const [items, setItems] = useState([]);
  useEffect(() => { sourcingAPI.invitedMine().then((r) => setItems(r.data || [])).catch(() => {}); }, []);
  const active = items.filter((i) => !i.declined_at && ['open', 'comparing'].includes(i.status));
  if (!active.length) return null;
  return (
    <div className="bg-accent/5 border border-accent/30 rounded-xl p-4 mb-4">
      <h3 className="font-semibold flex items-center gap-2 mb-2"><EnvelopeOpen className="w-5 h-5 text-accent" />
        {tr(`Vous êtes invité à chiffrer (${active.length})`, `You are invited to quote (${active.length})`)}</h3>
      <ul className="space-y-2">
        {active.map((r) => (
          <li key={r.id} className="flex items-center justify-between gap-3 text-sm bg-white rounded-lg border border-slate-200 px-3 py-2">
            <div><p className="font-medium">{r.title}</p>
              <p className="text-xs text-slate-500">{r.delivery_location}{r.closes_at ? ` · ${tr('clôture', 'closes')} ${formatDate(r.closes_at)}` : ''}</p></div>
            <Link to={`/rfq/${r.id}`} className="text-accent font-medium text-xs whitespace-nowrap">{tr('Chiffrer →', 'Quote →')}</Link>
          </li>
        ))}
      </ul>
    </div>
  );
};

export default SupplierInvitations;
