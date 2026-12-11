import React, { useState, useEffect, useRef } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useCart } from '../../context/CartContext';
import { useLocale } from '../../context/LocaleContext';
import {
  ShoppingCart, User, List, X, SignOut,
  Package, Heart, ChatCircle, Bell,
  FileText, GearSix, ShieldWarning, Receipt, Globe
} from '@phosphor-icons/react';
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from '../ui/dropdown-menu';
import { Button } from '../ui/button';
import { SearchAutocomplete } from '../search/SearchAutocomplete';
import { MegaMenu, prefetchMenu } from './MegaMenu';
import { notificationsAPI } from '../../lib/api';
import { onRealtime, isRealtimeEnabled } from '../../lib/realtime';
import { useTr } from '../../lib/tr';

export const Header = () => {
  const tr = useTr();
  const { user, isAuthenticated, isAdmin, isBuyer, logout } = useAuth();
  const { cart }   = useCart();
  const { locale, setLocale, t } = useLocale();
  const navigate   = useNavigate();
  const location   = useLocation();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [unreadCount, setUnreadCount]       = useState(0);
  const [compact, setCompact]               = useState(false);   // page défilée : ombre sous l'en-tête
  // Valeurs de départ déjà justes sur l'accueil (qui a sa grande recherche) : sinon la barre mobile occupait
  // d'abord sa place puis disparaissait, et toute la page remontait de 56 px (décalage de mise en page).
  const [hasHero, setHasHero]               = useState(() => location.pathname === '/');   // la page a sa propre grande recherche
  const [showSearch, setShowSearch]         = useState(() => location.pathname !== '/');   // recherche de l'en-tête
  const [menu, setMenu]                     = useState(null);    // panneau de navigation ouvert
  const headerRef = useRef(null);
  const closeTimer = useRef(null);

  // Défilement : on compacte l'en-tête, et sur une page qui a sa propre grande recherche (#hero-search),
  // celle de l'en-tête prend le relais dès que la grande barre passe sous l'en-tête : jamais de page sans recherche.
  useEffect(() => {
    const update = () => {
      const y = window.scrollY;
      setCompact(y > 8);
      const hero = document.getElementById('hero-search');
      const hb = headerRef.current?.getBoundingClientRect().bottom ?? 0;
      setHasHero(!!hero);
      // une seule barre à la fois : celle de l'en-tête apparaît quand la grande barre a entièrement glissé dessous
      setShowSearch(!hero || hero.getBoundingClientRect().bottom <= hb);
    };
    const onScroll = update; // lecture de deux positions : assez léger pour chaque événement de défilement
    update();
    const late = setTimeout(update, 400); // la page (et sa grande recherche) se charge après l'en-tête
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => { window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll); clearTimeout(late); };
  }, [location.pathname]);

  useEffect(() => { setMenu(null); setMobileMenuOpen(false); }, [location.pathname, location.search]);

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

  // Mêmes entrées qu'avant ; celles qui ont un panneau s'ouvrent au survol.
  const navLinks = [
    { href: '/categories', label: t('nav.categories'), menu: 'categories' },
    { href: '/products',   label: t('nav.products'), menu: 'products' },
    { href: '/promotions', label: locale === 'en' ? 'Deals' : 'Promotions', menu: 'promotions' },
    { href: '/suppliers',  label: t('nav.suppliers'), menu: 'suppliers' },
  ];
  const sideLinks = [
    { href: '/blog', label: t('nav.news'), menu: 'news' },
    { href: '/sell', label: locale === 'en' ? 'Sell on AfriSupply' : 'Vendre sur AfriSupply', menu: 'sell' },
  ];
  const isActive = (href) => location.pathname === href || location.pathname.startsWith(href + '/');
  const openMenu = (id) => { clearTimeout(closeTimer.current); closeTimer.current = setTimeout(() => setMenu(id), menu ? 0 : 120); };
  const closeMenu = () => { clearTimeout(closeTimer.current); closeTimer.current = setTimeout(() => setMenu(null), 150); };
  const iconBtn = 'relative p-2 rounded-full text-slate-700 hover:text-accent hover:bg-slate-100 transition-colors';

  return (
    <header ref={headerRef} className={`sticky top-0 z-50 bg-white border-b border-slate-200 transition-shadow ${compact ? 'shadow-[0_4px_20px_-8px_rgba(3,65,104,0.25)]' : ''}`}
      onMouseLeave={closeMenu}>
      {/* Bandeau : zone desservie (Douala pour l'instant) et langue */}
      <div className="bg-primary text-white text-xs">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-8 flex items-center gap-3">
          <p className="flex-1 min-w-0 truncate text-white/80">{t('topbar.delivery')}</p>
          <div className="flex items-center gap-1" role="group" aria-label={t('topbar.language')}>
            {['fr', 'en'].map((l, i) => (
              <React.Fragment key={l}>
                {i > 0 && <span className="text-white/30" aria-hidden="true">|</span>}
                <button type="button" onClick={() => setLocale(l)} aria-pressed={locale === l}
                  className={`px-1 font-semibold ${locale === l ? 'text-white' : 'text-white/75 hover:text-white'}`}>{l.toUpperCase()}</button>
              </React.Fragment>
            ))}
          </div>
        </div>
      </div>
      {/* Ligne principale : logo, recherche, actions */}
      <div className={`max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex items-center gap-3 lg:gap-6 h-16 sm:h-[68px]`}>
        <Link to="/" className="flex items-center flex-shrink-0" data-testid="logo-link">
          <img src="/logo.webp" alt="AfriSupply" width={780} height={200} className="h-8 sm:h-9 w-auto" />
        </Link>

        <div className={`hidden md:flex flex-1 min-w-0 max-w-2xl transition-all duration-200 ${showSearch ? 'opacity-100 translate-y-0' : 'opacity-0 -translate-y-1 pointer-events-none'}`}
          aria-hidden={!showSearch} inert={showSearch ? undefined : ''}>
          <SearchAutocomplete className="w-full" variant="header" />
        </div>

        <div className="flex items-center shrink-0 gap-0.5 sm:gap-1 lg:gap-1.5 ml-auto">

          {(!isAuthenticated || isBuyer) && (
            <Link to="/cart" className={iconBtn} data-testid="cart-link" aria-label={tr('Panier', 'Cart')}>
              <ShoppingCart className="w-6 h-6" />
              {cart.item_count > 0 && (
                <span className="absolute top-0 right-0 min-w-[18px] h-[18px] px-1 bg-accent text-white text-[10px] font-bold rounded-full flex items-center justify-center">{cart.item_count}</span>
              )}
            </Link>
          )}
          {isAuthenticated && (
            <Link to="/messages" className={`${iconBtn} hidden sm:inline-flex`} aria-label={tr('Messagerie', 'Messages')}>
              <ChatCircle className="w-6 h-6" />
            </Link>
          )}
          {isAuthenticated && (
            <Link to="/notifications" className={iconBtn} data-testid="notifications-link" aria-label="Notifications">
              <Bell className="w-6 h-6" />
              {unreadCount > 0 && (
                <span className="absolute top-0 right-0 bg-red-500 text-white text-[10px] font-bold min-w-[18px] h-[18px] px-1 flex items-center justify-center rounded-full">{unreadCount > 99 ? '99+' : unreadCount}</span>
              )}
            </Link>
          )}

            {/* User menu */}
            {isAuthenticated ? (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" className="flex items-center gap-2 px-1.5 lg:px-4" data-testid="user-menu-trigger">
                    <div className="w-8 h-8 bg-primary/10 rounded-full flex items-center justify-center">
                      <User className="w-5 h-5 text-primary" weight="bold" />
                    </div>
                    <span className="hidden lg:block max-w-[9rem] truncate text-sm font-medium text-slate-700">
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
                          {tr('Administration', 'Administration')}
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
              <div className="flex items-center gap-1 lg:gap-3">
                <Link to="/login" className="hidden sm:inline-flex items-center gap-2 px-2 py-2 text-sm font-medium text-slate-700 hover:text-accent" data-testid="login-button" aria-label={t('nav.login')}>
                  <User className="w-6 h-6" /><span className="hidden lg:inline">{t('nav.login')}</span>
                </Link>
                <Link to="/register"><Button size="sm" className="bg-accent hover:bg-accent-hover rounded-full px-3 lg:px-4 whitespace-nowrap" data-testid="register-button">{t('nav.register')}</Button></Link>
              </div>
            )}

          <button className="md:hidden p-2 text-slate-600" onClick={() => setMobileMenuOpen(!mobileMenuOpen)} data-testid="mobile-menu-toggle" aria-label="Menu">
            {mobileMenuOpen ? <X className="w-6 h-6" /> : <List className="w-6 h-6" />}
          </button>
        </div>
      </div>

      {/* Mobile : recherche sous le logo. Sur une page à grande recherche, elle se superpose au contenu
          (pas de saut de mise en page) et n'apparaît qu'une fois la grande barre passée. */}
      <div className={`md:hidden bg-white px-4 pb-3 ${hasHero ? `absolute left-0 right-0 top-full border-b border-slate-200 shadow-[0_8px_16px_-10px_rgba(3,65,104,0.3)] transition-all duration-200 ${showSearch ? 'opacity-100' : 'opacity-0 -translate-y-2 pointer-events-none'}` : ''}`}
        aria-hidden={!showSearch} inert={showSearch ? undefined : ''}>
        <SearchAutocomplete className="w-full" variant="header" />
      </div>

      {/* Navigation : reste visible, tout l'en-tête est collant */}
      <nav className="hidden md:block border-t border-slate-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex items-center justify-between h-11">
          {[navLinks, sideLinks].map((group, gi) => (
          <ul key={gi} className="flex items-center gap-4 lg:gap-7" onMouseEnter={prefetchMenu}>
            {group.map((l) => (
              <li key={l.href} onMouseEnter={() => openMenu(l.menu)}>
                <Link to={l.href}
                  className={`relative inline-flex items-center gap-1.5 h-11 whitespace-nowrap text-sm lg:text-[15px] transition-colors after:absolute after:left-0 after:right-0 after:bottom-0 after:h-[2px] after:rounded-full after:transition-transform after:origin-left ${
                    menu === l.menu || isActive(l.href) ? 'text-slate-900 after:bg-slate-900 after:scale-x-100' : 'text-slate-700 hover:text-slate-900 after:bg-slate-900 after:scale-x-0'}`}
                  data-testid={`nav-${l.label.toLowerCase().replace(/\s/g,'-')}`}>
                  {l.label}
                </Link>
              </li>
            ))}
          </ul>
          ))}
        </div>

        {/* Panneau au survol */}
        {menu && (
          <div className="absolute left-0 right-0 top-full bg-white border-t border-slate-200 shadow-[0_24px_40px_-20px_rgba(3,65,104,0.35)] animate-[fade-in_0.15s_ease-out]"
            onMouseEnter={() => clearTimeout(closeTimer.current)}>
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
              <MegaMenu id={menu} onNavigate={() => setMenu(null)} />
            </div>
          </div>
        )}
      </nav>

      {/* Mobile menu */}
      {mobileMenuOpen && (
        <div className="md:hidden bg-white border-t border-slate-200">
          <div className="px-4 pt-3 pb-2 flex items-center gap-2 text-sm">
            <Globe className="w-5 h-5 text-slate-500" />
            {['fr', 'en'].map((l) => (
              <button key={l} type="button" onClick={() => setLocale(l)}
                className={`px-3 py-1 rounded-full border ${locale === l ? 'border-accent text-accent font-semibold' : 'border-slate-200 text-slate-600'}`}>
                {l === 'fr' ? 'Français' : 'English'}
              </button>
            ))}
          </div>
          <nav className="px-4 pb-4 space-y-1">
            {[...navLinks, { href: '/rfq', label: tr('Demande de devis', 'Request a quote') }, ...sideLinks].map((link) => (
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
