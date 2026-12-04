import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Layout } from '../components/layout';
import PhoneCodeForm from '../components/auth/PhoneCodeForm';
import { useAuth } from '../context/AuthContext';
import { useTr } from '../lib/tr';
import { authAPI } from '../lib/api';

/** Compte pas encore activé : le code SMS (ou le lien reçu par email) l'active. */
const VerifyPhonePage = () => {
  const tr = useTr();
  const navigate = useNavigate();
  const { user, updateUser } = useAuth();
  const done = async (res) => {
    try { const { data } = await authAPI.getMe(); updateUser(data); } catch { updateUser({ account_status: res.account_status, phone_verified: true }); }
    navigate(user?.user_type === 'supplier' ? '/onboarding/supplier' : '/dashboard');
  };
  return (
    <Layout>
      <div className="min-h-[70vh] flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-sm bg-white border border-slate-200 rounded-xl p-6">
          <h1 className="font-heading font-bold text-xl mb-1">{tr('Activez votre compte', 'Activate your account')}</h1>
          <p className="text-sm text-slate-500 mb-5">
            {tr("Confirmez votre numéro de téléphone. Vous pouvez aussi cliquer sur le lien reçu par email.",
                'Confirm your phone number. You can also click the link we emailed you.')}
          </p>
          <PhoneCodeForm phone={user?.phone} onVerified={done} />
        </div>
      </div>
    </Layout>
  );
};

export default VerifyPhonePage;
