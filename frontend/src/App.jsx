import React, { Suspense } from "react";
import { lazyRetry } from "./lib/lazyRetry";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { CartProvider } from "./context/CartContext";
import { LocaleProvider } from "./context/LocaleContext";
import { Toaster } from "./components/ui/sonner";
import { ProtectedRoute }  from "./components/auth/ProtectedRoute";
import { RequireBuyer }    from "./components/auth/RequireBuyer";
import { RequireSupplier } from "./components/auth/RequireSupplier";
import { RequireAdmin }    from "./components/auth/RequireAdmin";
import ErrorBoundary from "./ErrorBoundary";
import PwaStatus from "./components/pwa/PwaStatus";

// ── Pages publiques ───────────────────────────────────────────────────────────
// Accueil chargé tout de suite (pas en différé) : le titre, élément le plus grand (LCP), s'affiche sans un aller-retour de plus.
import HomePage from "./pages/HomePage";
const ProductsPage         = lazyRetry(() => import("./pages/ProductsPage"));
const PromotionsPage       = lazyRetry(() => import("./pages/PromotionsPage"));
const ComparePage          = lazyRetry(() => import("./pages/ComparePage"));
import CompareBar from "./components/products/CompareBar";
import { RouteMemory } from "./lib/returnTo";
import { ScrollToTop } from "./lib/ScrollToTop";
import { useTr } from "./lib/tr";
import { ConfirmHost } from './components/ui/confirm';
const ProductDetailPage    = lazyRetry(() => import("./pages/ProductDetailPage"));
const CategoriesPage       = lazyRetry(() => import("./pages/CategoriesPage"));
const LoginPage            = lazyRetry(() => import("./pages/LoginPage"));
const RegisterPage         = lazyRetry(() => import("./pages/RegisterPage"));
const ForgotPasswordPage   = lazyRetry(() => import("./pages/ForgotPasswordPage"));
const VerifyEmailPage      = lazyRetry(() => import("./pages/VerifyEmailPage"));
const VerifyPhonePage      = lazyRetry(() => import("./pages/VerifyPhonePage"));
const SellPage             = lazyRetry(() => import("./pages/SellPage"));
const ResetPasswordPage    = lazyRetry(() => import("./pages/ResetPasswordPage"));
const SuppliersPage        = lazyRetry(() => import("./pages/SuppliersPage"));
const StorefrontPage       = lazyRetry(() => import("./pages/StorefrontPage"));
const ConfirmEmailChangePage = lazyRetry(() => import("./pages/ConfirmEmailChangePage"));
const BlogPage             = lazyRetry(() => import("./pages/BlogPage"));
const LegalPage            = lazyRetry(() => import("./pages/LegalPage"));

// ── Pages protégées ───────────────────────────────────────────────────────────
const CartPage             = lazyRetry(() => import("./pages/CartPage"));
const CheckoutPage         = lazyRetry(() => import("./pages/CheckoutPage"));
const OrderDetailPage      = lazyRetry(() => import("./pages/OrderDetailPage"));
const MessagesPage         = lazyRetry(() => import("./pages/MessagesPage"));
const NotificationsPage    = lazyRetry(() => import("./pages/NotificationsPage"));
const ProfilePage          = lazyRetry(() => import("./pages/ProfilePage"));
const RFQPage              = lazyRetry(() => import("./pages/RFQPage"));
const RFQDetailPage        = lazyRetry(() => import("./pages/RFQDetailPage"));
const InvoicesPage         = lazyRetry(() => import("./pages/InvoicesPage"));

// ── Dashboards ────────────────────────────────────────────────────────────────
const DashboardRedirect    = lazyRetry(() => import("./pages/DashboardRedirect"));
const DashboardBuyer       = lazyRetry(() => import("./pages/DashboardBuyer"));
const DashboardSupplier    = lazyRetry(() => import("./pages/DashboardSupplier"));

// ── Fournisseur ───────────────────────────────────────────────────────────────
const NewProductPage       = lazyRetry(() => import("./pages/NewProductPage"));
const EditProductPage      = lazyRetry(() => import("./pages/EditProductPage"));
const SupplierOnboardingPage = lazyRetry(() => import("./pages/SupplierOnboardingPage"));

// ── Admin ─────────────────────────────────────────────────────────────────────
const AdminDashboard       = lazyRetry(() => import("./pages/AdminDashboard"));

// Page 404, dans la langue choisie
const NotFound = () => {
  const tr = useTr();
  return (
    <div className="min-h-screen flex items-center justify-center text-center p-8">
      <div>
        <p className="text-7xl font-bold text-slate-200 mb-4">404</p>
        <h1 className="text-2xl font-semibold text-slate-800 mb-2">{tr('Page introuvable', 'Page not found')}</h1>
        <p className="text-slate-500 mb-6">{tr("La page que vous cherchez n'existe pas.", 'The page you are looking for does not exist.')}</p>
        <a href="/" className="text-accent hover:underline font-medium">{tr("Retour à l'accueil", 'Back to home')}</a>
      </div>
    </div>
  );
};

const PageLoader = () => (
  <div className="min-h-screen flex items-center justify-center">
    <div className="flex flex-col items-center gap-4">
      <div className="w-10 h-10 border-4 border-primary border-t-transparent rounded-full animate-spin" />
      <p className="text-slate-500 text-sm">{localStorage.getItem('afri_locale') === 'en' ? 'Loading…' : 'Chargement…'}</p>
    </div>
  </div>
);

function App() {
  return (
    <LocaleProvider>
      <AuthProvider>
        <CartProvider>
          <BrowserRouter>
            <RouteMemory />
            <ScrollToTop />
            <ErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <Routes>
                {/* ── Publiques ──────────────────────────────────── */}
                <Route path="/"                       element={<HomePage />} />
                <Route path="/apercu-accueil"         element={<Navigate to="/" replace />} />
                <Route path="/products"               element={<ProductsPage />} />
                <Route path="/promotions"             element={<PromotionsPage />} />
                <Route path="/compare"                element={<ComparePage />} />
                <Route path="/products/:id"           element={<ProductDetailPage />} />
                <Route path="/categories"             element={<CategoriesPage />} />
                <Route path="/suppliers"              element={<SuppliersPage />} />
                <Route path="/suppliers/:supplierId"  element={<SuppliersPage />} />
                <Route path="/store/:slug"            element={<StorefrontPage />} />
                <Route path="/confirm-email-change"   element={<ConfirmEmailChangePage />} />
                <Route path="/login"                  element={<LoginPage />} />
                <Route path="/register"               element={<RegisterPage />} />
                <Route path="/forgot-password"        element={<ForgotPasswordPage />} />
                <Route path="/reset-password"         element={<ResetPasswordPage />} />
                <Route path="/verify-email"           element={<VerifyEmailPage />} />
                <Route path="/vendre"                 element={<SellPage />} />
                <Route path="/sell"                   element={<SellPage />} />
                {/* Demande de devis : ouverte à tous, le compte n'est demandé qu'au moment de publier */}
                <Route path="/rfq"                    element={<RFQPage />} />
                <Route path="/blog"                   element={<BlogPage />} />
                <Route path="/blog/:id"               element={<BlogPage />} />
                <Route path="/terms"                  element={<LegalPage />} />
                <Route path="/privacy"                element={<LegalPage />} />
                <Route path="/legal"                  element={<LegalPage />} />

                {/* ── Protégées (tout utilisateur connecté) ──────── */}
                <Route element={<ProtectedRoute />}>
                  <Route path="/cart"                    element={<CartPage />} />
                  <Route path="/checkout"                element={<CheckoutPage />} />
                  <Route path="/orders/:id"              element={<OrderDetailPage />} />
                  <Route path="/messages"                element={<MessagesPage />} />
                  <Route path="/messages/:partnerId"     element={<MessagesPage />} />
                  <Route path="/notifications"           element={<NotificationsPage />} />
                  <Route path="/profile"                 element={<ProfilePage />} />
                  <Route path="/rfq/:rfqId"              element={<RFQDetailPage />} />
                  <Route path="/invoices"                element={<InvoicesPage />} />
                  <Route path="/verify-phone"            element={<VerifyPhonePage />} />
                </Route>

                {/* ── Dashboard redirect ─────────────────────────── */}
                <Route path="/dashboard" element={
                  <Suspense fallback={<PageLoader />}><DashboardRedirect /></Suspense>
                } />

                {/* ── Acheteur ───────────────────────────────────── */}
                <Route element={<RequireBuyer />}>
                  <Route path="/dashboard/buyer" element={<DashboardBuyer />} />
                </Route>

                {/* ── Fournisseur ────────────────────────────────── */}
                <Route element={<RequireSupplier />}>
                  <Route path="/dashboard/supplier"            element={<DashboardSupplier />} />
                  <Route path="/dashboard/products/new"        element={<NewProductPage />} />
                  <Route path="/dashboard/products/edit/:id"   element={<EditProductPage />} />
                  <Route path="/onboarding/supplier"           element={<SupplierOnboardingPage />} />
                </Route>

                {/* ── Admin ──────────────────────────────────────── */}
                <Route element={<RequireAdmin />}>
                  <Route path="/admin" element={<AdminDashboard />} />
                </Route>

                {/* ── 404 ────────────────────────────────────────── */}
                <Route path="*" element={<NotFound />} />
              </Routes>
              </Suspense>
            </ErrorBoundary>
            <CompareBar />
          </BrowserRouter>
          <Toaster />
          <ConfirmHost />
          <PwaStatus />
        </CartProvider>
      </AuthProvider>
    </LocaleProvider>
  );
}

export default App;