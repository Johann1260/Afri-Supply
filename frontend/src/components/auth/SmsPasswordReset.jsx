import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { phoneAPI } from '../../lib/api';
import { useTr, apiError } from '../../lib/tr';
import { toast } from 'sonner';

/** Réinitialisation par SMS : numéro → code à 6 chiffres + nouveau mot de passe. */
const SmsPasswordReset = () => {
  const tr = useTr();
  const navigate = useNavigate();
  const [phone, setPhone] = useState('');
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);

  const send = async (e) => {
    e?.preventDefault();
    setBusy(true);
    try { await phoneAPI.forgot(phone); setSent(true); }
    catch (err) { toast.error(apiError(err, tr('Envoi impossible', 'Could not send'))); }
    finally { setBusy(false); }
  };
  const reset = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await phoneAPI.reset({ phone, code, password });
      toast.success(tr('Mot de passe modifié. Connectez-vous.', 'Password changed. Please sign in.'));
      navigate('/login');
    } catch (err) { toast.error(apiError(err, tr('Code incorrect ou expiré', 'Wrong or expired code'))); }
    finally { setBusy(false); }
  };

  return !sent ? (
    <form onSubmit={send} className="space-y-4">
      <div>
        <Label htmlFor="sms-phone">{tr('Numéro de téléphone du compte', 'Account phone number')}</Label>
        <Input id="sms-phone" type="tel" className="mt-1" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="6XX XXX XXX" required />
      </div>
      <Button type="submit" className="w-full bg-accent hover:bg-accent-hover" disabled={busy || phone.replace(/\D/g, '').length < 9}>
        {tr('Recevoir un code par SMS', 'Get a code by SMS')}
      </Button>
    </form>
  ) : (
    <form onSubmit={reset} className="space-y-4">
      <p className="text-sm text-slate-500">{tr("Si ce numéro correspond à un compte, un code vient d'être envoyé.", 'If this number matches an account, a code was sent.')}</p>
      <div>
        <Label>{tr('Code reçu', 'Code')}</Label>
        <Input inputMode="numeric" maxLength={6} autoComplete="one-time-code" className="mt-1 text-center font-mono tracking-[0.4em]"
          value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
      </div>
      <div>
        <Label>{tr('Nouveau mot de passe (8 caractères minimum)', 'New password (8+ characters)')}</Label>
        <Input type="password" autoComplete="new-password" className="mt-1" value={password} onChange={(e) => setPassword(e.target.value)} />
      </div>
      <Button type="submit" className="w-full bg-accent hover:bg-accent-hover" disabled={busy || code.length !== 6 || password.length < 8}>
        {tr('Changer le mot de passe', 'Change password')}
      </Button>
      <Button type="button" variant="ghost" className="w-full text-sm" onClick={send} disabled={busy}>{tr('Renvoyer le code', 'Resend code')}</Button>
    </form>
  );
};

export default SmsPasswordReset;
