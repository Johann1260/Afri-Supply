import { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';

const KEY = 'afri_city';
const EVT = 'afri-city';

/** Ville de livraison choisie par l'acheteur (B1.1) : mémorisée, par défaut la ville du compte. */
export function useDeliveryCity() {
  const { user } = useAuth();
  const read = () => {
    try { return localStorage.getItem(KEY); } catch { return null; }
  };
  const [city, setCityState] = useState(() => read() ?? '');
  useEffect(() => {
    const on = () => setCityState(read() ?? '');
    window.addEventListener(EVT, on);
    return () => window.removeEventListener(EVT, on);
  }, []);
  // Première visite connectée : la ville du profil
  useEffect(() => {
    if (read() === null && user?.city) setCityState(user.city);
  }, [user?.city]);
  const setCity = (c) => {
    try { localStorage.setItem(KEY, c || ''); } catch { /* navigation privée */ }
    setCityState(c || '');
    window.dispatchEvent(new Event(EVT));
  };
  return [city, setCity];
}
