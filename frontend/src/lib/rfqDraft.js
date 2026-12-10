// Brouillon de demande de devis par lots, gardé dans le navigateur (même sans compte) et repris
// par le formulaire sur /rfq?draft=1. Un lot regroupe plusieurs produits (lignes du tableau).
export const RFQ_DRAFT_KEY = 'afs_rfq_draft_v2';

export const emptyItem = (item = {}) => ({ title: '', quantity: '', unit: 'UN', grade: '', specifications: '', certificates: '', ...item });
export const emptyLot = (name = '', items) => ({ name, items: items || [emptyItem()] });
export const blankDraft = () => ({
  title: '', description: '', category_id: '', delivery_location: '', delivery_deadline: '', closes_in_days: 7, mode: 'standard',
  lots: [emptyLot()],
});

export const loadRfqDraft = () => {
  try {
    const d = JSON.parse(localStorage.getItem(RFQ_DRAFT_KEY));
    return d && Array.isArray(d.lots) && d.lots.every((l) => Array.isArray(l.items)) ? { ...blankDraft(), ...d } : null;
  } catch { return null; }
};

export const saveRfqDraft = (d) => { try { localStorage.setItem(RFQ_DRAFT_KEY, JSON.stringify(d)); } catch { /* quota */ } };
export const clearRfqDraft = () => { try { localStorage.removeItem(RFQ_DRAFT_KEY); } catch { /* ignore */ } };

// Prépare un brouillon : intitulé, ville et, si donné, un premier produit
export const startRfqDraft = (title = '', { city = '', item = null } = {}) => saveRfqDraft({
  ...blankDraft(), title, delivery_location: city, lots: [emptyLot('', [emptyItem(item || {})])],
});
