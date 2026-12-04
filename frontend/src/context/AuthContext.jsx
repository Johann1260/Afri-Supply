import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { authAPI } from '../lib/api';
import { startRealtime, stopRealtime } from '../lib/realtime';

let _resetFavoritesCache = null;
export const registerFavoritesCacheReset = (fn) => { _resetFavoritesCache = fn; };

const AuthContext = createContext(null);

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
};

export const AuthProvider = ({ children }) => {
  const [user, setUser]                     = useState(null);
  const [loading, setLoading]               = useState(true);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [authReady, setAuthReady]           = useState(false);

  const logout = useCallback(async () => {
    // Invalider tous les tokens côté serveur avant de vider le localStorage
    try { await authAPI.logout(); } catch { /* ignore — on se déconnecte quand même */ }
    await stopRealtime();
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
    if (_resetFavoritesCache) _resetFavoritesCache();
    setUser(null);
    setIsAuthenticated(false);
  }, []);

  // Abonnement temps réel (Supabase Realtime) tant que l'utilisateur est connecté
  useEffect(() => {
    if (isAuthenticated) startRealtime();
    else stopRealtime();
  }, [isAuthenticated]);

  const loadUserFromStorage = useCallback(async () => {
    // 1. Hydratation rapide depuis localStorage (UX instantanée)
    try {
      const storedUser = localStorage.getItem('user');
      if (storedUser) {
        const parsed = JSON.parse(storedUser);  // R4: try/catch autour de JSON.parse
        setUser(parsed);
        setIsAuthenticated(true);
      }
    } catch {
      localStorage.removeItem('user');
    }
    // 2. Validation serveur via cookie httpOnly (source de vérité)
    try {
      const { data } = await authAPI.getMe();
      if (data) {
        setUser(data);
        localStorage.setItem('user', JSON.stringify(data));
        setIsAuthenticated(true);
      }
    } catch {
      // Cookie absent ou expiré → déconnexion propre
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user');
      setUser(null);
      setIsAuthenticated(false);
    } finally {
      setAuthReady(true);
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadUserFromStorage(); }, [loadUserFromStorage]);

  // FIX CRITIQUE : stocke user + tokens en localStorage
  const login = async (credentials) => {
    const response = await authAPI.login(credentials);
    const { access_token, refresh_token, user: userData, must_change_password } = response.data;
    if (access_token) localStorage.setItem('access_token', access_token);
    if (refresh_token) localStorage.setItem('refresh_token', refresh_token);
    if (userData) localStorage.setItem('user', JSON.stringify(userData));
    setUser(userData);
    setIsAuthenticated(true);
    setAuthReady(true);
    // M4: signal to LoginPage that user must change password before continuing
    return { user: userData, mustChangePassword: !!must_change_password,
             verificationRequired: !!response.data.verification_required, underReview: !!response.data.under_review };
  };

  const register = async (data) => {
    const response = await authAPI.register(data);
    const { access_token, refresh_token, user: userData } = response.data;
    if (access_token) localStorage.setItem('access_token', access_token);
    if (refresh_token) localStorage.setItem('refresh_token', refresh_token);
    if (userData) localStorage.setItem('user', JSON.stringify(userData));
    setUser(userData);
    setIsAuthenticated(true);
    return userData;
  };

  const updateUser = useCallback((updatedFields) => {
    setUser((prev) => {
      if (!prev) return prev;
      const merged = { ...prev, ...updatedFields };
      localStorage.setItem('user', JSON.stringify(merged));
      return merged;
    });
  }, []);

  const normalizedUserType = user?.user_type
    ? String(user.user_type).trim().toLowerCase()
    : null;

  const accountStatus   = user?.account_status;
  const emailVerified   = user?.email_verified !== false;
  const isPendingReview = accountStatus === 'pending_review';
  const isPendingEmail  = accountStatus === 'pending_email' || emailVerified === false;

  const value = {
    user, loading, isAuthenticated, authReady,
    accountStatus, emailVerified, isPendingReview, isPendingEmail,
    login, register, logout, updateUser,
    user_type:  normalizedUserType,
    isBuyer:    normalizedUserType === 'buyer',
    isSupplier: normalizedUserType === 'supplier',
    isAdmin:    normalizedUserType === 'admin',
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};