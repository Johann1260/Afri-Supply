import React, { useState, useEffect } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useCart } from '../../context/CartContext';
import { useLocale } from '../../context/LocaleContext';
import {
  ShoppingCart, User, List, X, SignOut,
  Package, Heart, ChatCircle, Bell,
  FileText, GearSix, ShieldWarning, Receipt
} from '@phosphor-icons/react';
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from '../ui/dropdown-menu';
import { Button } from '../ui/button';
import { SearchAutocomplete } from '../search/SearchAutocomplete';
import { notificationsAPI } from '../../lib/api';
import { onRealtime, isRealtimeEnabled } from '../../lib/realtime';

export const Header = () => {
  const { user, isAuthenticated, isAdmin, isBuyer, logout } = useAuth();
  const { cart }   = useCart();
  const { locale, setLocale, t } = useLocale();
  const navigate   = useNavigate();
  const location   = useLocation();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [unreadCount, setUnreadCount]       = useState(0);
  // En-tête collant : il se compacte au défilement (barre du haut et menu masqués).
  // Sur l'accueil, la grande recherche de la page suffit : celle de l'en-tête n'apparaît qu'une fois dépassée.
  const [scrollY, setScrollY] = useState(0);
  const [compact, setCompact] = useState(false);
  useEffect(() => {
    let raf = 0;
    const onScroll = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const y = window.scrollY;
        setScrollY(y);
        // hystérésis : évite le clignotement autour du seuil quand la hauteur de l'en-tête change
        setCompact((c) => (c ? y > 40 : y > 140));
      });
    };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => { window.removeEventListener('scroll', onScroll); cancelAnimationFrame(raf); };
  }, []);
  const isHome = location.pathname === '/' || location.pathname === '/apercu-accueil';
  const showHeaderSearch = !isHome || scrollY > 300;

  useEffect(() => {
    if (!isAuthenticated) { setUnreadCount(0); return; }
    const fetch = async () => {
      try {
        const r = await notificationsAPI.getUnreadCount();
        setUnreadCount(r.data.unread_count || 0);
      } catch { /* silencieux */ }
    };
    fetch();
    // Temps réel : relecture à chaque notification poussée ; le sondage devient un filet de sécurité
    const offRealtime = onRealtime('notification', fetch);
    const iv = setInterval(() => {
      if (!document.hidden && !isRealtimeEnabled()) fetch();
    }, 25000);
    const slow = setInterval(() => { if (!document.hidden) fetch(); }, 300000);
    const handler = () => fetch();
    window.addEventListener('notifications-read', handler);
    return () => {
      offRealtime(); clearInterval(iv); clearInterval(slow);
      window.removeEventListener('notifications-read', handler);
    };
  }, [isAuthenticated]);

  const handleLogout = () => { logout(); navigate('/'); };

  const navLinks = [
    { href: '/products',   label: t('nav.products') },
    { href: '/promotions', label: locale === 'en' ? 'Deals' : 'Promotions' },
    { href: '/categories', label: t('nav.categories') },
    { href: '/suppliers',  label: t('nav.suppliers') },
    { href: '/blog',       label: t('nav.news') },
  ];

  return (
    <header className={`sticky top-0 z-50 glass-header transition-shadow ${compact ? '!bg-white/95 shadow-[0_4px_20px_-8px_rgba(3,65,104,0.25)]' : ''}`}>
      {/* Top bar */}
      <div className={`bg-primary text-white py-2 ${compact ? 'hidden' : ''}`}>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex justify-between items-center text-sm">
          <p className="hidden sm:block">
            {t('nav.tagline')}
          </p>
          <div className="flex items-center gap-1">
            {['fr','en'].map((l, i) => (
              <React.Fragment key={l}>
                {i > 0 && <span className="text-white/40">|</span>}
                <button
                  onClick={() => setLocale(l)}
                  className={`px-2 py-0.5 rounded text-sm font-medium transition-colors ${locale === l ? 'text-white' : 'text-white/50 hover:text-white/80'}`}
                >
                  {l.toUpperCase()}
                </button>
              </React.Fragment>
            ))}
          </div>
        </div>
      </div>

      {/* Main header */}
      <div className={`max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 transition-[padding] ${compact ? 'py-2.5' : 'py-4'}`}>
        <div className="flex items-center gap-2 sm:gap-4">
          <Link to="/" className="flex items-center gap-2 flex-shrink-0" data-testid="logo-link">
            <img src="/logo.webp" alt="AfriSupply" className="h-8 sm:h-10 w-auto" />
          </Link>

          {/* Search — autocomplete */}
          <div className={`hidden md:flex flex-1 max-w-xl transition-all duration-300 ${showHeaderSearch ? 'opacity-100 translate-y-0' : 'opacity-0 -translate-y-1 pointer-events-none'}`}
            aria-hidden={!showHeaderSearch}>
            <SearchAutocomplete className="w-full" />
          </div>

          {/* Demande de devis : toujours à portée, même sans compte */}
          <Link to="/rfq" className="hidden lg:inline-flex items-center gap-1.5 shrink-0 rounded-full border border-accent/30 bg-accent/5 hover:bg-accent/10 text-accent font-semibold text-sm px-3.5 py-2 transition-colors" data-testid="header-rfq">
            <FileText className="w-4 h-4" weight="bold" />
            {locale === 'en' ? 'Request a quote' : 'Demande de devis'}
          </Link>

          {/* Actions */}
          <div className="flex items-center gap-0.5 sm:gap-2 ml-auto">
            {/* Cart — visiteurs et acheteurs seulement */}
            {(!isAuthenticated || isBuyer) && <Link to="/cart" className="relative p-2 text-slate-600 hover:text-primary transition-colors" data-testid="cart-link">
              <ShoppingCart className="w-6 h-6" weight="bold" />
              {cart.item_count > 0 && (
                <span className="absolute -top-1 -right-1 w-5 h-5 bg-accent text-white text-xs font-bold rounded-full flex items-center justify-center">
                  {cart.item_count}
                </span>
              )}
            </Link>}

            {/* Notifications */}
            {isAuthenticated && (
              <Link to="/notifications" className="relative p-2 text-slate-600 hover:text-primary transition-colors" data-testid="notifications-link">
                <Bell className="w-6 h-6" weight="bold" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 bg-red-500 text-white text-[10px] font-bold w-5 h-5 flex items-center justify-center rounded-full">
                    {unreadCount > 99 ? '99+' : unreadCount}
                  </span>
                )}
              </Link>
            )}

            {/* User menu */}
            {isAuthenticated ? (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" className="flex items-center gap-2 px-2 sm:px-4" data-testid="user-menu-trigger">
                    <div className="w-8 h-8 bg-primary/10 rounded-full flex items-center justify-center">
                      <User className="w-5 h-5 text-primary" weight="bold" />
                    </div>
                    <span className="hidden sm:block text-sm font-medium text-slate-700">
                      {user?.full_name?.split(' ')[0]}
                    </span>
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-56">
                  <div className="px-3 py-2 border-b">
                    <p className="font-medium text-sm">{user?.full_name}</p>
                    <p className="text-xs text-slate-500">{user?.email}</p>
                  </div>

                  {/* Admin link */}
                  {isAdmin && (
                    <>
                      <DropdownMenuItem asChild>
                        <Link to="/admin" className="flex items-center gap-2 text-purple-700 font-medium" data-testid="admin-link">
                          <ShieldWarning className="w-4 h-4" weight="fill" />
                          Administration
                        </Link>
                      </DropdownMenuItem>
                      <DropdownMenuSeparator />
                    </>
                  )}

                  <DropdownMenuItem asChild>
                    <Link to="/dashboard" className="flex items-center gap-2" data-testid="dashboard-link">
                      <Package className="w-4 h-4" />
                      {t('nav.dashboard')}
                    </Link>
                  </DropdownMenuItem>
                  <DropdownMenuItem asChild>
                    <Link to="/profile" className="flex items-center gap-2" data-testid="profile-link">
                      <GearSix className="w-4 h-4" />
                      {t('nav.profile')}
                    </Link>
                  </DropdownMenuItem>

                  {/* Favoris (acheteurs) */}
                  {isBuyer && (
                    <DropdownMenuItem asChild>
                      <Link to="/dashboard/buyer" className="flex items-center gap-2" data-testid="favorites-link">
                        <Heart className="w-4 h-4" />
                        {t('nav.favorites')}
                      </Link>
                    </DropdownMenuItem>
                  )}

                  <DropdownMenuItem asChild>
                    <Link to="/messages" className="flex items-center gap-2" data-testid="messages-link">
                      <ChatCircle className="w-4 h-4" />
                      {t('nav.messages')}
                    </Link>
                  </DropdownMenuItem>
                  <DropdownMenuItem asChild>
                    <Link to="/rfq" className="flex items-center gap-2" data-testid="rfq-link">
                      <FileText className="w-4 h-4" />
                      {t('nav.rfq')}
                    </Link>
                  </DropdownMenuItem>

                  {/* Factures (acheteurs) */}
                  {isBuyer && (
                    <DropdownMenuItem asChild>
                      <Link to="/invoices" className="flex items-center gap-2" data-testid="invoices-link">
                        <Receipt className="w-4 h-4" />
                        {t('nav.invoices')}
                      </Link>
                    </DropdownMenuItem>
                  )}

                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    onClick={handleLogout}
                    className="text-red-600 focus:text-red-600"
                    data-testid="logout-button"
                  >
                    <SignOut className="w-4 h-4 mr-2" />
                    {t('nav.logout')}
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            ) : (
              <div className="flex items-center gap-1 sm:gap-2">
                <Link to="/login" className="hidden sm:block"><Button variant="ghost" size="sm" className="px-2 sm:px-3" data-testid="login-button">{t('nav.login')}</Button></Link>
                <Link to="/register"><Button size="sm" className="bg-accent hover:bg-accent-hover px-2 sm:px-3" data-testid="register-button">{t('nav.register')}</Button></Link>
              </div>
            )}

            <button
              className="md:hidden p-2 text-slate-600"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              data-testid="mobile-menu-toggle"
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <List className="w-6 h-6" />}
            </button>
          </div>
        </div>

        {/* Desktop nav */}
        <nav className={`hidden md:flex items-center gap-6 mt-4 pt-4 border-t border-slate-200 ${compact ? '!hidden' : ''}`}>
          {navLinks.map((link) => (
            <Link
              key={link.href}
              to={link.href}
              className={`text-sm font-medium transition-colors ${
                location.pathname === link.href || location.pathname.startsWith(link.href + '/')
                  ? 'text-accent' : 'text-slate-600 hover:text-primary'
              }`}
              data-testid={`nav-${link.label.toLowerCase().replace(/\s/g,'-')}`}
            >
              {link.label}
            </Link>
          ))}
        </nav>
      </div>

      {/* Mobile menu */}
      {mobileMenuOpen && (
        <div className="md:hidden bg-white border-t border-slate-200">
          <div className="p-4">
            <SearchAutocomplete onClose={() => setMobileMenuOpen(false)} />
          </div>
          <nav className="px-4 pb-4 space-y-1">
            {navLinks.map((link) => (
              <Link
                key={link.href}
                to={link.href}
                className={`block py-2 px-4 rounded-lg font-medium text-sm ${
                  location.pathname === link.href ? 'bg-primary/10 text-primary' : 'text-slate-600 hover:bg-slate-50'
                }`}
                onClick={() => setMobileMenuOpen(false)}
              >
                {link.label}
              </Link>
            ))}
            {!isAuthenticated && (
              <Link to="/login" className="sm:hidden block py-2 px-4 rounded-lg font-medium text-sm text-primary hover:bg-slate-50" onClick={() => setMobileMenuOpen(false)}>{t('nav.login')}</Link>
            )}
            {isAuthenticated && (
              <>
                <Link to="/profile"   className="block py-2 px-4 rounded-lg font-medium text-sm text-slate-600 hover:bg-slate-50" onClick={() => setMobileMenuOpen(false)}>{t('nav.profile')}</Link>
                <Link to="/dashboard" className="block py-2 px-4 rounded-lg font-medium text-sm text-slate-600 hover:bg-slate-50" onClick={() => setMobileMenuOpen(false)}>{t('nav.dashboard')}</Link>
                {isBuyer && <Link to="/invoices" className="block py-2 px-4 rounded-lg font-medium text-sm text-slate-600 hover:bg-slate-50" onClick={() => setMobileMenuOpen(false)}>{t('nav.invoices')}</Link>}
                {isAdmin && <Link to="/admin"   className="block py-2 px-4 rounded-lg font-medium text-sm text-purple-700 hover:bg-purple-50" onClick={() => setMobileMenuOpen(false)}>{t('nav.admin')}</Link>}
              </>
            )}
          </nav>
        </div>
      )}
    </header>
  );
};
export const MemoizedHeader = React.memo(Header);
