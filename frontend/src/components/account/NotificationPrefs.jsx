import React, { useEffect, useState } from 'react';
import { BellRinging } from '@phosphor-icons/react';
import { toast } from 'sonner';
import { notificationsAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card';

const CATS = { order: ['Commandes', 'Orders'], quotation: ['Devis', 'Quotes'], message: ['Messages', 'Messages'],
  marketing: ['Nouveautés AfriSupply', 'AfriSupply news'] };

/** Choix des canaux par catégorie (U.21). Les alertes dans l'application et les messages de sécurité
 *  partent toujours. */
const NotificationPrefs = () => {
  const tr = useTr();
  const [data, setData] = useState(null);
  useEffect(() => { notificationsAPI.getPreferences().then((r) => setData(r.data)).catch(() => {}); }, []);
  if (!data) return null;
  const toggle = async (ch, cat) => {
    const value = !data.preferences[ch][cat];
    const prev = data;
    setData({ ...data, preferences: { ...data.preferences, [ch]: { ...data.preferences[ch], [cat]: value } } });
    try { await notificationsAPI.setPreferences({ [ch]: { [cat]: value } }); }
    catch (e) { setData(prev); toast.error(apiError(e, tr('Enregistrement impossible', 'Could not save'))); }
  };
  return (
    <Card data-testid="notification-prefs">
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <BellRinging className="w-5 h-5" /> {tr('Notifications', 'Notifications')}
        </CardTitle>
      </CardHeader>
      <CardContent>
        <table className="w-full text-sm">
          <thead><tr className="text-slate-500 text-left">
            <th className="py-1 font-normal" />
            <th className="py-1 font-normal text-center">Email</th>
            <th className="py-1 font-normal text-center">SMS</th>
          </tr></thead>
          <tbody>
            {data.categories.map((cat) => (
              <tr key={cat} className="border-t border-slate-100">
                <td className="py-2">{tr(...(CATS[cat] || [cat, cat]))}</td>
                {data.channels.map((ch) => (
                  <td key={ch} className="text-center">
                    <input type="checkbox" aria-label={`${ch} ${cat}`} checked={!!data.preferences[ch][cat]}
                           disabled={ch === 'sms' && !data.has_phone} onChange={() => toggle(ch, cat)} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-xs text-slate-500 mt-3">
          {tr("Les alertes dans l'application et les messages de sécurité (codes, mot de passe) sont toujours envoyés.",
              'In-app alerts and security messages (codes, password) are always sent.')}
          {!data.has_phone && ` ${tr('Ajoutez un téléphone pour recevoir des SMS.', 'Add a phone number to receive SMS.')}`}
        </p>
      </CardContent>
    </Card>
  );
};

export default NotificationPrefs;
