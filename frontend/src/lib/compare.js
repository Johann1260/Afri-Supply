// Sélection du comparateur : jusqu'à 4 produits, gardée dans le navigateur.
import { useEffect, useState } from 'react';

const KEY = 'afri_compare';
export const COMPARE_MAX = 4;
const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch { return []; } };
const write = (ids) => { localStorage.setItem(KEY, JSON.stringify(ids)); window.dispatchEvent(new Event('afri-compare')); };

export const toggleCompare = (id) => {
  const ids = read();
  if (ids.includes(id)) { write(ids.filter((x) => x !== id)); return true; }
  if (ids.length >= COMPARE_MAX) return false;
  write([...ids, id]); return true;
};
export const clearCompare = () => write([]);

export const useCompare = () => {
  const [ids, setIds] = useState(read);
  useEffect(() => {
    const on = () => setIds(read());
    window.addEventListener('afri-compare', on); window.addEventListener('storage', on);
    return () => { window.removeEventListener('afri-compare', on); window.removeEventListener('storage', on); };
  }, []);
  return ids;
};
