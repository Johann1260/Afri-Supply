import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { adminAPI, adminMgmtAPI, adminFinanceAPI } from '../lib/api';
import { toast } from 'sonner';

import AdminSidebar, { TABS } from '../components/admin/AdminSidebar';
import { List } from '@phosphor-icons/react';
import AdminOverview   from '../components/admin/AdminOverview';
import SuppliersTab    from '../components/admin/SuppliersTab';
import ProductsTab     from '../components/admin/ProductsTab';
import OrdersTab       from '../components/admin/OrdersTab';
import UsersTab        from '../components/admin/UsersTab';
import MobileMoneyTab  from '../components/admin/MobileMoneyTab';
import BypassTab       from '../components/admin/BypassTab';
import EscrowTab       from '../components/admin/EscrowTab';
import RefundsSection  from '../components/admin/RefundsSection';
import CategoryAttributesTab from '../components/admin/CategoryAttributesTab';
import ActualitesTab   from '../components/admin/ActualitesTab';
import AdminsTab       from '../components/admin/AdminsTab';
import LogsTab         from '../components/admin/LogsTab';
import FinanceTab      from '../components/admin/FinanceTab';
import DisputesTab     from '../components/admin/DisputesTab';
import SourcingTab     from '../components/admin/SourcingTab';
import AnalyticsTab    from '../components/admin/AnalyticsTab';
import ReportsTab      from '../components/admin/ReportsTab';
import { useTr } from '../lib/tr';

export default function AdminDashboard() {
  const tr = useTr();
  const { user, isAdmin, loading: authLoading, logout } = useAuth();
  const { t } = useLocale();
  const navigate = useNavigate();
  const [tab, setTab] = useState('overview');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [stats,     setStats]     = useState(null);
  const [users,     setUsers]     = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [orders,    setOrders]    = useState([]);
  const [bypass,    setBypass]    = useState([]);
  const [escrows,   setEscrows]   = useState([]);
  const [disputes,  setDisputes]  = useState([]);
  const [products,  setProducts]  = useState([]);
  const [momo,      setMomo]      = useState([]);
  const [dataLoading, setDataLoading] = useState(true);
  const [actionId,  setActionId]  = useState(null);

  useEffect(() => {
    if (!authLoading && !isAdmin) navigate('/login', { replace: true });
  }, [authLoading, isAdmin, navigate]);

  const badges = {
    suppliers: suppliers.filter(s => s.account_status === 'pending_review').length,
    disputes: disputes.filter(x => x.status === 'open').length,
    momo: momo.length,
  };

  const fetchAll = useCallback(async () => {
    if (!isAdmin || authLoading) return;
    setDataLoading(true);
    try {
      const results = await Promise.allSettled([
        adminAPI.getStats(),
        adminAPI.getUsers({ limit: 500 }),
        adminAPI.getUsers({ user_type: 'supplier', limit: 500 }),
        adminAPI.getAllOrders({ limit: 200 }),
        adminAPI.getBypassAttempts(),
        adminAPI.getEscrows(),
        adminAPI.getDisputes(),
        adminAPI.getAdminProducts({ limit: 200 }),
        adminAPI.getPendingMomo(),
      ]);
      if (results.every(r => r.status === 'rejected')) {
        toast.error(t('admin.load.connErr'));
      } else {
        if (results[0].status === 'fulfilled') setStats(results[0].value.data);
        if (results[1].status === 'fulfilled') setUsers(results[1].value.data || []);
        if (results[2].status === 'fulfilled') setSuppliers(results[2].value.data?.users || results[2].value.data || []);
        if (results[3].status === 'fulfilled') setOrders(results[3].value.data || []);
        if (results[4].status === 'fulfilled') setBypass(results[4].value.data || []);
        if (results[5].status === 'fulfilled') setEscrows(results[5].value.data || []);
        if (results[6].status === 'fulfilled') setDisputes(results[6].value.data || []);
        if (results[7].status === 'fulfilled') setProducts(results[7].value.data || []);
        if (results[8].status === 'fulfilled') setMomo(results[8].value.data || []);
      }
    } catch (e) {
      console.error('[Admin] fetchAll error:', e);
      toast.error(t('admin.load.unexpErr'));
    } finally {
      setDataLoading(false);
    }
  }, [isAdmin, authLoading, t]);

  useEffect(() => {
    if (!authLoading && isAdmin) fetchAll();
  }, [authLoading, isAdmin]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleApproveSupplier = useCallback(async (id) => {
    setActionId(id);
    try { await adminAPI.approveSupplier(id); toast.success(t('admin.approve')); setSuppliers(p => p.map(s => s.id === id ? { ...s, is_approved: true, account_status: 'active' } : s)); }
    catch (err) { toast.error(err.response?.data?.detail || tr('Erreur', 'Error')); }
    finally { setActionId(null); }
  }, [t]);

  const handleRejectSupplier = useCallback(async (id, mode = 'reject') => {
    const reason = window.prompt(mode === 'info'
      ? tr('Quelles informations ou pièces manquent ? (envoyé au fournisseur)', 'What information or documents are missing? (sent to the supplier)')
      : tr('Motif du refus (envoyé au fournisseur)', 'Reason for rejection (sent to the supplier)'));
    if (!reason || !reason.trim()) return;
    setActionId(id);
    if (mode === 'info') {
      try { await adminFinanceAPI.requestInfo(id, reason.trim()); toast.success(tr('Demande envoyée au fournisseur', 'Request sent to the supplier')); }
      catch (err) { toast.error(err.response?.data?.detail || tr('Erreur', 'Error')); }
      finally { setActionId(null); }
      return;
    }
    try { await adminFinanceAPI.rejectUser(id, reason.trim()); toast.success(t('admin.reject')); setSuppliers(p => p.filter(s => s.id !== id)); }
    catch (err) { toast.error(err.response?.data?.detail || tr('Erreur', 'Error')); }
    finally { setActionId(null); }
  }, [t, tr]);

  const handleConfirmMomo = useCallback(async (id) => {
    setActionId(id);
    try { await adminAPI.confirmMomo(id); toast.success(t('admin.momo.confirmed')); setMomo(p => p.filter(m => m.id !== id)); }
    catch (err) { toast.error(err.response?.data?.detail || tr('Erreur', 'Error')); }
    finally { setActionId(null); }
  }, [t, tr]);

  const handleBadge = useCallback(async (supplierId, badge, action) => {
    setSuppliers(prev => prev.map(s => {
      if (s.id !== supplierId) return s;
      const current = Array.isArray(s.admin_badges) ? s.admin_badges : [];
      const updated = action === 'add' ? [...new Set([...current, badge])] : current.filter(b => b !== badge);
      return { ...s, admin_badges: updated };
    }));
    try { await adminMgmtAPI.setBadge(supplierId, badge, action); toast.success(action === 'add' ? tr(`Badge ajouté : ${badge}`, `Badge added: ${badge}`) : tr(`Badge retiré : ${badge}`, `Badge removed: ${badge}`)); }
    catch (err) {
      try { const res = await adminAPI.getUsers({ user_type: 'supplier', limit: 500 }); setSuppliers(res.data?.users || res.data || []); } catch { /* silencieux */ }
      toast.error(err.response?.data?.detail || tr('Erreur badge', 'Badge error'));
    }
  }, [tr]);

  const handleApproveProduct = useCallback(async (id) => {
    setActionId(id);
    try { await adminAPI.approveProduct(id); toast.success(t('admin.products.approve')); setProducts(p => p.map(x => x.id === id ? { ...x, is_approved: true } : x)); }
    catch (err) { toast.error(err.response?.data?.detail || tr('Erreur', 'Error')); }
    finally { setActionId(null); }
  }, [t, tr]);

  const handleRejectProduct = useCallback(async (id) => {
    const reason = window.prompt(tr('Motif du refus (envoyé au fournisseur)', 'Reason for rejection (sent to the supplier)'));
    if (!reason || !reason.trim()) return;
    setActionId(id);
    try { await adminFinanceAPI.rejectProduct(id, reason.trim()); toast.success(t('admin.products.reject')); setProducts(p => p.filter(x => x.id !== id)); }
    catch (err) { toast.error(err.response?.data?.detail || tr('Erreur', 'Error')); }
    finally { setActionId(null); }
  }, [t, tr]);

  return (
    <div className="min-h-screen bg-slate-100/70 lg:flex">
      <AdminSidebar active={tab} setActive={setTab} badges={badges} user={user} onLogout={logout}
        mobileOpen={mobileMenuOpen} onMobileClose={() => setMobileMenuOpen(false)} />
      <header className="lg:hidden sticky top-0 z-40 bg-primary text-white flex items-center gap-3 px-4 h-14 shadow">
        <button onClick={() => setMobileMenuOpen(true)} aria-label={t('admin.openMenu')}
          className="p-2 -ml-2 rounded-md hover:bg-white/10">
          <List className="w-6 h-6" />
        </button>
        <span className="font-semibold truncate">{t(TABS.find(x => x.id === tab)?.labelKey || 'admin.tab.overview')}</span>
        {badges.suppliers + badges.momo > 0 && (
          <span className="ml-auto bg-red-500 text-[10px] font-bold px-1.5 py-0.5 rounded-full">{badges.suppliers + badges.momo}</span>
        )}
      </header>
      <main className="flex-1 min-w-0 p-4 sm:p-6">
        {tab === 'overview'   && <AdminOverview stats={stats} />}
        {tab === 'suppliers'  && <SuppliersTab suppliers={suppliers} onApprove={handleApproveSupplier} onReject={handleRejectSupplier} loadingId={actionId} onBadge={handleBadge}
          onVerified={(id) => setSuppliers(p => p.map(s => s.id === id ? { ...s, is_approved: true, account_status: 'active' } : s))} />}
        {tab === 'products'   && <ProductsTab products={products} onApprove={handleApproveProduct} onReject={handleRejectProduct} actionId={actionId} loading={dataLoading} />}
        {tab === 'orders'     && <OrdersTab orders={orders} loading={dataLoading} />}
        {tab === 'users'      && <UsersTab users={users} loading={dataLoading} onRefreshUsers={fetchAll} />}
        {tab === 'analytics'  && <AnalyticsTab />}
        {tab === 'finance'    && <FinanceTab />}
        {tab === 'disputes'   && <DisputesTab />}
        {tab === 'sourcing'   && <SourcingTab />}
        {tab === 'reports'    && <ReportsTab />}
        {tab === 'momo'       && <MobileMoneyTab items={momo} loading={dataLoading} onConfirm={handleConfirmMomo} confirmingId={actionId} />}
        {tab === 'bypass'     && <BypassTab attempts={bypass} loading={dataLoading} />}
        {tab === 'escrow'     && <EscrowTab escrows={escrows} disputes={disputes} loading={dataLoading} />}
        {tab === 'refunds'    && <RefundsSection />}
        {tab === 'families'   && <CategoryAttributesTab />}
        {tab === 'actualites' && <ActualitesTab />}
        {tab === 'admins'     && <AdminsTab currentAdminId={user?.id} />}
        {tab === 'logs'       && <LogsTab />}
      </main>
    </div>
  );
}
