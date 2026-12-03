/**
 * Temps réel via Supabase Realtime (Broadcast sur le canal privé « user:<id> »).
 *
 * L'API publie ; le navigateur ne fait que s'abonner, avec un jeton court obtenu par
 * GET /realtime/config (renouvelé avant expiration). Si l'API répond enabled=false
 * (pas de Supabase configuré), isRealtimeEnabled() reste false et les pages gardent
 * leur repli (WebSocket /ws/messages pour la messagerie, sondage pour les notifications).
 *
 * Événements : 'message' (message au format API), 'notification' ({type, title, message, related_id}).
 */
import { createClient } from '@supabase/supabase-js';
import api from './api';

let client = null;
let channel = null;
let refreshTimer = null;
let starting = null;
let enabled = false;
const listeners = { message: new Set(), notification: new Set(), status: new Set() };

const emit = (event, payload) => listeners[event]?.forEach((cb) => {
  try { cb(payload); } catch (e) { console.error('realtime listener error:', e); }
});

const scheduleRefresh = (expiresAt) => {
  clearTimeout(refreshTimer);
  const ms = Math.max((expiresAt * 1000) - Date.now() - 60_000, 30_000);
  refreshTimer = setTimeout(async () => {
    try {
      const { data } = await api.get('/realtime/config');
      if (data.enabled && client) {
        await client.realtime.setAuth(data.token);
        scheduleRefresh(data.expires_at);
      }
    } catch {
      scheduleRefresh(Date.now() / 1000 + 120); // nouvel essai dans ~1 min
    }
  }, ms);
};

/** Démarre l'abonnement (idempotent). Renvoie true si Supabase Realtime est actif. */
export const startRealtime = () => {
  if (channel) return Promise.resolve(enabled);
  if (starting) return starting;
  starting = (async () => {
    try {
      const { data } = await api.get('/realtime/config');
      if (!data.enabled) { enabled = false; return false; }
      client = client || createClient(data.url, data.anon_key, {
        auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
      });
      await client.realtime.setAuth(data.token);
      channel = client.channel(data.topic, { config: { private: true } })
        .on('broadcast', { event: 'message' }, ({ payload }) => emit('message', payload))
        .on('broadcast', { event: 'notification' }, ({ payload }) => emit('notification', payload))
        .subscribe((status) => emit('status', status === 'SUBSCRIBED'));
      scheduleRefresh(data.expires_at);
      enabled = true;
      return true;
    } catch (e) {
      console.warn('Realtime indisponible :', e?.message || e);
      enabled = false;
      return false;
    } finally {
      starting = null;
    }
  })();
  return starting;
};

/** À appeler à la déconnexion : coupe l'abonnement et oublie le jeton. */
export const stopRealtime = async () => {
  clearTimeout(refreshTimer);
  if (channel && client) await client.removeChannel(channel);
  channel = null;
  enabled = false;
};

export const isRealtimeEnabled = () => enabled;

/** Abonne cb à un événement ('message' | 'notification' | 'status'). Renvoie la désinscription. */
export const onRealtime = (event, cb) => {
  listeners[event].add(cb);
  return () => listeners[event].delete(cb);
};
