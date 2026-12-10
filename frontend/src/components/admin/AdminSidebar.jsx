import React from 'react';
import { Link } from 'react-router-dom';
import {
  Users, Package, ShoppingCart, ShieldWarning, Buildings, ChartBar,
  FileText, Newspaper, List, Wallet, SignOut, Bell, ArrowLeft, X, Bank, Scales, MagnifyingGlass, Flag,
} from '@phosphor-icons/react';
import { useLocale } from '../../context/LocaleContext';
import { useTr } from '../../lib/tr';

const TABS = [
  { id: 'overview',   icon: ChartBar,      labelKey: 'admin.tab.overview' },
  { id: 'suppliers',  icon: Buildings,     labelKey: 'admin.tab.suppliers',  badgeKey: 'suppliers' },
  { id: 'products',   icon: Package,       labelKey: 'admin.tab.products' },
  { id: 'users',      icon: Users,         labelKey: 'admin.tab.users' },
  { id: 'orders',     icon: ShoppingCart,  labelKey: 'admin.tab.orders' },
  { id: 'analytics',  icon: ChartBar,      label: ['Indicateurs', 'Analytics'] },
  { id: 'finance',    icon: Bank,          label: ['Finances', 'Finance'] },
  { id: 'disputes',   icon: Scales,        label: ['Litiges', 'Disputes'],  badgeKey: 'disputes' },
  { id: 'sourcing',   icon: MagnifyingGlass, label: ['Sourcing', 'Sourcing'] },
  { id: 'reports',    icon: Flag,          label: ['Signalements', 'Reports'] },
  { id: 'momo',       icon: Wallet,        labelKey: 'admin.tab.momo',       badgeKey: 'momo' },
  { id: 'bypass',     icon: ShieldWarning, labelKey: 'admin.tab.bypass' },
  { id: 'escrow',     icon: ShieldWarning, labelKey: 'admin.tab.escrow' },
  { id: 'refunds',    icon: Wallet,        label: ['Remboursements', 'Refunds'] },
  { id: 'families',   icon: Package,       label: ['Attributs par famille', 'Category attributes'] },
  { id: 'actualites', icon: Newspaper,     labelKey: 'admin.tab.actualites' },
  { id: 'admins',     icon: Users,         labelKey: 'admin.tab.admins' },
  { id: 'logs',       icon: List,          labelKey: 'admin.tab.logs' },
];

const SidebarContent = ({ active, setActive, badges, user, onLogout, onClose }) => {
  const tr = useTr();
  const { t, locale } = useLocale();
  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-5 border-b border-white/10 flex items-start justify-between gap-2">
        <div>
          <p className="text-white font-bold text-lg">AfriSupply</p>
          <p className="text-white/60 text-xs mt-0.5">{tr('Admin Panel', 'Admin panel')}</p>
        </div>
        {onClose && (
          <button onClick={onClose} aria-label={tr('Fermer', 'Close')} className="text-white/70 hover:text-white p-1 -mr-1">
            <X className="w-5 h-5" />
          </button>
        )}
      </div>
      <nav className="flex-1 py-3 overflow-y-auto">
        {TABS.map(({ id, icon: Icon, labelKey, label, badgeKey }) => {
          const count = badgeKey ? (badges[badgeKey] || 0) : 0;
          return (
            <button
              key={id}
              onClick={() => { setActive(id); onClose?.(); }}
              className={`w-full flex items-center gap-3 px-4 py-2.5 text-sm font-medium transition-colors ${
                active === id ? 'bg-white/20 text-white' : 'text-white/70 hover:bg-white/10 hover:text-white'
              }`}
            >
              <Icon className="w-4 h-4 flex-shrink-0" weight={active === id ? 'fill' : 'regular'} />
              <span className="flex-1 text-left">{label ? (locale === 'en' ? label[1] : label[0]) : t(labelKey)}</span>
              {count > 0 && (
                <span className="bg-red-500 text-white text-[10px] font-bold px-1.5 py-0.5 rounded-full min-w-[18px] text-center">
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </nav>
      <div className="px-4 py-4 border-t border-white/10">
        <Link to="/" className="w-full flex items-center gap-2 text-white/70 hover:text-white text-xs py-1.5 mb-2 transition-colors">
          <ArrowLeft className="w-4 h-4" />
          {t('admin.backToSite')}
        </Link>
        <div className="flex items-center gap-3 mb-3">
          <div className="w-8 h-8 bg-white/20 rounded-full flex items-center justify-center shrink-0">
            <span className="text-white text-sm font-bold">{user?.full_name?.[0]?.toUpperCase()}</span>
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-white text-xs font-semibold truncate">{user?.full_name}</p>
            <p className="text-white/50 text-[10px] truncate">{user?.email}</p>
          </div>
        </div>
        <button
          onClick={onLogout}
          className="w-full flex items-center gap-2 text-white/70 hover:text-white text-xs py-1.5 transition-colors"
        >
          <SignOut className="w-4 h-4" />
          {t('admin.logout')}
        </button>
      </div>
    </div>
  );
};

export { TABS };

const AdminSidebar = ({ active, setActive, badges, user, onLogout, mobileOpen, onMobileClose }) => (
  <>
    <aside className="hidden lg:flex w-60 bg-primary flex-col h-screen sticky top-0 flex-shrink-0">
      <SidebarContent active={active} setActive={setActive} badges={badges} user={user} onLogout={onLogout} />
    </aside>
    {mobileOpen && (
      <div className="lg:hidden fixed inset-0 z-50 flex">
        <div className="fixed inset-0 bg-black/50" onClick={onMobileClose} aria-hidden="true" />
        <aside className="relative w-72 bg-primary flex flex-col h-full z-10 shadow-2xl">
          <SidebarContent active={active} setActive={setActive} badges={badges} user={user} onLogout={onLogout} onClose={onMobileClose} />
        </aside>
      </div>
    )}
  </>
);

export default AdminSidebar;
