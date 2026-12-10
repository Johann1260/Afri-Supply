import React from 'react';
import * as Sentry from '@sentry/react';
import { isChunkError, reloadForNewVersion } from './lib/lazyRetry';

// Écran d'erreur : jamais de message technique. Trois cas :
//  - pas de connexion : on attend le retour du réseau et on recharge tout seul ;
//  - nouvelle version du site : on recharge une fois automatiquement ;
//  - autre souci : on propose de réessayer ou de revenir à l'accueil, avec une référence pour le support.
const ICONS = {
  offline: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" className="w-10 h-10">
      <path d="M2 8.8a15 15 0 0 1 4.2-2.6M22 8.8A15 15 0 0 0 10.7 5M5 12.6a10 10 0 0 1 5.2-2.5M19 12.6a10 10 0 0 0-2.4-1.6M8.5 16.3a5 5 0 0 1 7 0" strokeLinecap="round" />
      <circle cx="12" cy="19.5" r="1" fill="currentColor" stroke="none" />
      <path d="M3 3l18 18" strokeLinecap="round" />
    </svg>
  ),
  update: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" className="w-10 h-10">
      <path d="M20 12a8 8 0 1 1-2.3-5.7M20 4v4.5h-4.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  error: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" className="w-10 h-10">
      <path d="M12 3l9.5 17h-19L12 3z" strokeLinejoin="round" />
      <path d="M12 10v4.5" strokeLinecap="round" />
      <circle cx="12" cy="17.3" r="0.9" fill="currentColor" stroke="none" />
    </svg>
  ),
};

// Textes en français et en anglais ; la langue est lue dans le stockage local (pas de hook dans une classe)
const TEXT = {
  fr: {
    offline: { title: 'Pas de connexion internet', body: 'Vérifiez vos données mobiles ou votre Wi-Fi. La page se rechargera toute seule dès que la connexion revient.' },
    update: { title: 'Le site vient d’être mis à jour', body: 'Nous chargeons la nouvelle version. Si rien ne se passe, appuyez sur le bouton ci-dessous.' },
    error: { title: 'Un petit souci de notre côté', body: 'Cette page n’a pas pu s’afficher. Notre équipe est prévenue. Réessayez dans un instant ou revenez à l’accueil.' },
    waiting: 'En attente du réseau…', retry: 'Réessayer', home: 'Retour à l’accueil', homeLabel: 'AfriSupply, accueil',
    ref: 'Référence pour le support :', help: 'Besoin d’aide ?',
  },
  en: {
    offline: { title: 'No internet connection', body: 'Check your mobile data or Wi-Fi. The page will reload by itself as soon as you are back online.' },
    update: { title: 'The site has just been updated', body: 'We are loading the new version. If nothing happens, tap the button below.' },
    error: { title: 'Something went wrong on our side', body: 'This page could not be displayed. Our team has been notified. Try again in a moment or go back home.' },
    waiting: 'Waiting for the network…', retry: 'Try again', home: 'Back to home', homeLabel: 'AfriSupply, home',
    ref: 'Support reference:', help: 'Need help?',
  },
};
const texts = () => { try { return TEXT[localStorage.getItem('afri_locale') === 'en' ? 'en' : 'fr']; } catch { return TEXT.fr; } };

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, kind: 'error', ref: null };
    this.onOnline = this.onOnline.bind(this);
  }

  static getDerivedStateFromError(error) {
    const offline = typeof navigator !== 'undefined' && navigator.onLine === false;
    const kind = offline ? 'offline' : isChunkError(error) ? 'update' : 'error';
    return { hasError: true, kind };
  }

  componentDidCatch(error, info) {
    if (this.state.kind === 'update') {
      if (reloadForNewVersion()) return;
      // Déjà rechargé : soit le réseau est coupé (sans que le téléphone le signale), soit le serveur est injoignable.
      this.probe();
      return;
    }
    if (this.state.kind === 'error') {
      const ref = Sentry.captureException(error, { extra: { componentStack: info?.componentStack } });
      this.setState({ ref: ref ? String(ref).slice(0, 8).toUpperCase() : null });
    }
    console.error('[ErrorBoundary]', error);
  }

  componentDidMount() { window.addEventListener('online', this.onOnline); }
  componentWillUnmount() {
    window.removeEventListener('online', this.onOnline);
    clearTimeout(this.timer);
  }

  async reachable() {
    try {
      const r = await fetch('/manifest.webmanifest?ping=' + Date.now(), { cache: 'no-store' });
      return r.ok;
    } catch { return false; }
  }

  async probe() {
    if (await this.reachable()) return; // en ligne : l'écran « mise à jour » propose de recharger
    this.setState({ kind: 'offline' });
    const loop = async () => {
      if (await this.reachable()) { window.location.reload(); return; }
      this.timer = setTimeout(loop, 5000);
    };
    this.timer = setTimeout(loop, 5000);
  }

  onOnline() {
    if (this.state.hasError && this.state.kind !== 'error') window.location.reload();
  }

  render() {
    if (!this.state.hasError) return this.props.children;
    if (this.props.fallback) return this.props.fallback;
    const { kind, ref } = this.state;
    const L = texts();
    const t = L[kind];
    const tone = kind === 'error' ? 'bg-accent/10 text-accent' : 'bg-primary/10 text-primary';
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-slate-50 px-5 py-10" role="alert">
        <a href="/" className="mb-8" aria-label={L.homeLabel}>
          <img src="/logo.webp" alt="AfriSupply" className="h-9 w-auto" width="140" height="36" />
        </a>
        <div className="bg-white border border-slate-200 rounded-2xl p-8 max-w-md w-full text-center shadow-sm">
          <div className={`mx-auto mb-5 w-20 h-20 rounded-full flex items-center justify-center ${tone}`}>
            {ICONS[kind]}
          </div>
          <h1 className="font-heading font-bold text-xl text-slate-900 mb-2">{t.title}</h1>
          <p className="text-slate-600 text-sm leading-relaxed mb-7">{t.body}</p>
          {kind === 'offline' && (
            <p className="flex items-center justify-center gap-2 text-xs text-slate-500 mb-6">
              <span className="w-2 h-2 rounded-full bg-amber-400 animate-pulse" /> {L.waiting}
            </p>
          )}
          <div className="flex flex-col sm:flex-row gap-3 justify-center">
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="px-5 py-3 bg-accent hover:bg-accent-hover text-white rounded-lg text-sm font-semibold transition-colors"
            >
              {L.retry}
            </button>
            <a href="/" className="px-5 py-3 border border-slate-300 hover:bg-slate-50 text-slate-700 rounded-lg text-sm font-semibold transition-colors">
              {L.home}
            </a>
          </div>
          {kind === 'error' && ref && (
            <p className="mt-6 text-[11px] text-slate-400">{L.ref} {ref}</p>
          )}
        </div>
        <p className="mt-6 text-xs text-slate-400">{L.help} support@afrisupply.com</p>
      </div>
    );
  }
}

export default ErrorBoundary;
