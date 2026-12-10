import React, { useState, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle, XCircle, Spinner } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { authAPI } from '../lib/api';
import { useLocale } from '../context/LocaleContext';
import { useTr } from '../lib/tr';

const VerifyEmailPage = () => {
  const [searchParams] = useSearchParams();
  const { t } = useLocale();
  const tr = useTr();
  const token = searchParams.get('token');

  const [status, setStatus] = useState('checking'); // checking | success | error

  useEffect(() => {
    if (!token) {
      setStatus('error');
      return;
    }

    const verify = async () => {
      try {
        await authAPI.verifyEmail(token);
        setStatus('success');
      } catch (err) {
        setStatus('error');
      }
    };

    verify();
  }, [token]);

  return (
    <Layout>
      <div className="min-h-[80vh] flex items-center justify-center py-12 px-4">
        <div className="w-full max-w-md text-center">
          {/* Logo */}
          <Link to="/" className="inline-flex items-center gap-2 justify-center mb-10">
            {/*  */}
            <span className="font-heading font-bold text-2xl text-primary">AfriSupply</span>
          </Link>

          {status === 'checking' && (
            <div>
              <div className="w-16 h-16 bg-slate-100 rounded-full flex items-center justify-center mx-auto mb-6">
                <Spinner className="w-8 h-8 text-primary animate-spin" />
              </div>
              <h1 className="font-heading font-bold text-xl mb-2">{t('auth.verify.check')}</h1>
              <p className="text-slate-500">Veuillez patienter...</p>
            </div>
          )}

          {status === 'success' && (
            <div>
              <div className="w-20 h-20 bg-green-100 rounded-full flex items-center justify-center mx-auto mb-6">
                <CheckCircle className="w-10 h-10 text-green-600" weight="fill" />
              </div>
              <h1 className="font-heading font-bold text-2xl mb-3">{t('auth.verify.success')}</h1>
              <p className="text-slate-500 mb-8">
                {tr("Votre adresse email a été confirmée. Vous pouvez maintenant accéder à toutes les fonctionnalités d'AfriSupply.", 'Your email address is confirmed. You now have access to every AfriSupply feature.')}
              </p>
              <Link to="/login">
                <Button className="w-full bg-accent hover:bg-accent-hover">
                  {tr('Se connecter', 'Sign in')}
                </Button>
              </Link>
            </div>
          )}

          {status === 'error' && (
            <div>
              <div className="w-20 h-20 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-6">
                <XCircle className="w-10 h-10 text-red-600" weight="fill" />
              </div>
              <h1 className="font-heading font-bold text-2xl mb-3">{t('auth.verify.error')}</h1>
              <p className="text-slate-500 mb-8">
                {tr('Le lien de confirmation est invalide ou a expiré (durée de validité : 24h). Veuillez vous réinscrire ou demander un nouveau lien depuis la page de connexion.', 'The confirmation link is invalid or has expired (valid for 24 h). Please sign up again or request a new link from the sign-in page.')}
              </p>
              <div className="flex flex-col gap-3">
                <Link to="/login">
                  <Button className="w-full bg-accent hover:bg-accent-hover">
                    {tr('Aller à la connexion', 'Go to sign in')}
                  </Button>
                </Link>
                <Link to="/register">
                  <Button variant="outline" className="w-full">
                    {tr('Créer un nouveau compte', 'Create a new account')}
                  </Button>
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
};

export default VerifyEmailPage;