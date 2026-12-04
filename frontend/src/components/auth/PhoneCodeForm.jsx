import React, { useEffect, useState } from 'react';
import { DeviceMobile } from '@phosphor-icons/react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { phoneAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { toast } from 'sonner';

/** Saisie du code SMS à 6 chiffres, avec renvoi limité dans le temps. */
const PhoneCodeForm = ({ phone, onVerified, autoSend = false }) => {
  const tr = useTr();
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const id = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(id);
  }, [cooldown]);

  const send = async () => {
    try { await phoneAPI.send(); setCooldown(60); toast.success(tr('Code envoyé par SMS', 'Code sent by SMS')); }
    catch (e) { toast.error(apiError(e, tr("Envoi impossible pour l'instant", 'Could not send the code'))); }
  };
  useEffect(() => { if (autoSend) send(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const verify = async () => {
    setBusy(true);
    try {
      const r = await phoneAPI.verify(code);
      toast.success(tr('Numéro vérifié', 'Phone verified'));
      onVerified?.(r.data);
    } catch (e) { toast.error(apiError(e, tr('Code incorrect ou expiré', 'Wrong or expired code'))); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-3 text-left">
      <p className="text-sm text-slate-600 flex items-center gap-2">
        <DeviceMobile className="w-5 h-5 text-primary" />
        {tr('Entrez le code reçu par SMS', 'Enter the code sent by SMS')}{phone ? ` (${phone})` : ''}
      </p>
      <Input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
        onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
        className="text-center font-mono text-2xl tracking-[0.4em]" data-testid="phone-code" />
      <Button className="w-full bg-accent hover:bg-accent-hover" disabled={busy || code.length !== 6} onClick={verify}>
        {tr('Vérifier', 'Verify')}
      </Button>
      <Button variant="ghost" className="w-full text-sm" disabled={cooldown > 0} onClick={send}>
        {cooldown > 0 ? tr(`Renvoyer dans ${cooldown} s`, `Resend in ${cooldown}s`) : tr('Renvoyer le code', 'Resend code')}
      </Button>
    </div>
  );
};

export default PhoneCodeForm;
