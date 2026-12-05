import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Camera, MagnifyingGlass, FileText, Sparkle } from '@phosphor-icons/react';
import { toast } from 'sonner';
import { compressPhoto, savePhoto } from '../../lib/rfqPhoto';

// Grande barre de recherche de l'accueil : saisie libre, recherche par photo (qui ouvre une
// demande de devis avec la photo jointe) et accès direct à la demande de devis.
const EXAMPLES = ['ciment CPJ 42.5 en sacs de 50 kg', 'fer à béton HA 12', 'riz parfumé 25 kg', 'groupe électrogène 20 kVA', 'sacs tissés polypropylène', 'tenues de travail haute visibilité'];
const DRAFT_KEY = 'afs_rfq_draft';

export default function HeroSearch({ popular = [] }) {
  const navigate = useNavigate();
  const fileRef = useRef(null);
  const [q, setQ] = useState('');
  const [ex, setEx] = useState(0);
  const [busy, setBusy] = useState(false);

  useEffect(() => { const t = setInterval(() => setEx((i) => (i + 1) % EXAMPLES.length), 3500); return () => clearInterval(t); }, []);

  const submit = (e) => {
    e?.preventDefault();
    const term = q.trim();
    navigate(term ? `/products?search=${encodeURIComponent(term)}` : '/products');
  };

  const onPhoto = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (!file.type.startsWith('image/')) { toast.error('Choisissez une photo (JPG ou PNG).'); return; }
    setBusy(true);
    try {
      const data = await compressPhoto(file);
      if (!savePhoto(data)) throw new Error('quota');
      const label = q.trim() || 'Produit d’après photo';
      let draft = null;
      try { draft = JSON.parse(localStorage.getItem(DRAFT_KEY)); } catch { /* vide */ }
      if (!draft || !Array.isArray(draft.lots)) {
        draft = { title: label, description: '', category_id: '', delivery_location: '', delivery_deadline: '', closes_in_days: 7, mode: 'standard',
          lots: [{ title: label, quantity: '', unit: 'unité', specifications: '', target_price: '', grade: '', certificates: '' }] };
        localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
      }
      toast.success('Photo ajoutée : précisez la quantité, les fournisseurs vous proposent des offres.');
      navigate('/rfq?draft=1');
    } catch {
      toast.error('Photo illisible ou trop lourde, essayez-en une autre.');
    } finally { setBusy(false); }
  };

  return (
    <div>
      <form onSubmit={submit}
        className="group rounded-2xl p-[2px] bg-gradient-to-r from-[#FF3D00] via-accent to-amber-400 shadow-[0_10px_30px_-12px_rgba(255,106,0,0.45)] focus-within:shadow-[0_14px_40px_-12px_rgba(255,106,0,0.6)] transition-shadow">
        <div className="rounded-[14px] bg-white px-4 sm:px-5 pt-3.5 pb-3">
          <label htmlFor="hero-search" className="sr-only">Rechercher un produit</label>
          <input id="hero-search" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
            placeholder={`Essayez : ${EXAMPLES[ex]}`}
            className="w-full bg-transparent text-base sm:text-lg text-slate-900 placeholder:text-slate-400 focus:outline-none py-1.5" />
          <div className="mt-2 flex items-center gap-2">
            <button type="button" onClick={() => fileRef.current?.click()} disabled={busy}
              className="inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60">
              <Camera size={20} weight="duotone" className="text-accent" />
              <span className="sm:hidden">{busy ? '…' : 'Photo'}</span><span className="hidden sm:inline">{busy ? 'Préparation…' : 'Recherche par image'}</span>
            </button>
            <Link to="/rfq" className="inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100">
              <FileText size={20} weight="duotone" className="text-primary" />
              <span className="hidden sm:inline">Demande de devis</span>
            </Link>
            <button type="submit"
              className="ml-auto inline-flex items-center gap-2 rounded-full bg-gradient-to-r from-amber-400 via-accent to-[#FF3D00] hover:brightness-105 active:scale-[0.98] text-white font-semibold text-sm sm:text-base px-5 sm:px-7 h-11 shadow-md shadow-accent/30 transition">
              <span className="relative"><MagnifyingGlass size={20} weight="bold" /><Sparkle size={10} weight="fill" className="absolute -top-1 -right-1.5" /></span>
              Rechercher
            </button>
          </div>
        </div>
        <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={onPhoto} />
      </form>
      {popular.length > 0 && (
        <div className="mt-3 flex items-center gap-2 overflow-x-auto no-scrollbar text-xs">
          <span className="text-slate-400 shrink-0">Recherches fréquentes</span>
          {popular.map((s) => (
            <Link key={s} to={`/products?search=${encodeURIComponent(s)}`}
              className="shrink-0 px-3 py-1 rounded-full border border-slate-200 bg-white hover:border-accent hover:text-accent text-slate-600 transition-colors">{s}</Link>
          ))}
        </div>
      )}
    </div>
  );
}
