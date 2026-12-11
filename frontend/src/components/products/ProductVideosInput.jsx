import { useRef, useState } from 'react';
import { FilmSlate, Play, X, CircleNotch } from '@phosphor-icons/react';
import { toast } from 'sonner';
import { Label } from '../ui/label';
import { useTr } from '../../lib/tr';
import { getImageUrl } from '../../lib/utils';
import { inspectVideo, VIDEO_MAX_COUNT, VIDEO_MAX_MB, VIDEO_MAX_SECONDS } from '../../lib/media';

const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;

/** Vidéos d'un produit : celles déjà en ligne (`existing`, édition) et les nouvelles (`items`).
 * Chaque nouvelle vidéo est lue dans le navigateur avant l'envoi (format, durée, couverture). */
export default function ProductVideosInput({ existing = [], onExistingChange, items, onItemsChange, progress = {} }) {
  const tr = useTr();
  const [checking, setChecking] = useState(false);
  const inputRef = useRef(null);
  const total = existing.length + items.length;

  const add = async (e) => {
    const files = Array.from(e.target.files || []);
    e.target.value = '';
    if (!files.length) return;
    if (total + files.length > VIDEO_MAX_COUNT) {
      toast.error(tr(`${VIDEO_MAX_COUNT} vidéos maximum par produit.`, `${VIDEO_MAX_COUNT} videos maximum per product.`));
      return;
    }
    setChecking(true);
    const added = [];
    for (const file of files) {
      try {
        const info = await inspectVideo(file, tr);
        added.push({ id: `${Date.now()}-${file.name}`, file, ...info, posterUrl: URL.createObjectURL(info.poster) });
      } catch (err) {
        toast.error(`${file.name} : ${err.message}`);
      }
    }
    setChecking(false);
    if (added.length) onItemsChange([...items, ...added]);
  };

  const removeNew = (id) => {
    const it = items.find((x) => x.id === id);
    if (it) { URL.revokeObjectURL(it.preview); URL.revokeObjectURL(it.posterUrl); }
    onItemsChange(items.filter((x) => x.id !== id));
  };

  const Tile = ({ poster, duration, onRemove, pct }) => (
    <div className="relative aspect-square rounded-lg overflow-hidden border bg-slate-900">
      <img src={poster} alt="" className="w-full h-full object-contain" />
      <span className="absolute inset-0 flex items-center justify-center">
        <span className="w-9 h-9 rounded-full bg-black/55 text-white flex items-center justify-center"><Play size={16} weight="fill" /></span>
      </span>
      <span className="absolute bottom-1.5 left-1.5 rounded bg-black/70 text-white text-[11px] px-1.5 py-0.5 font-mono">{fmt(duration)}</span>
      {pct != null && (
        <span className="absolute inset-x-0 bottom-0 h-1 bg-white/30"><span className="block h-full bg-accent transition-all" style={{ width: `${Math.round(pct * 100)}%` }} /></span>
      )}
      <button type="button" onClick={onRemove} aria-label={tr('Retirer la vidéo', 'Remove video')}
        className="absolute top-1 right-1 bg-red-500 text-white rounded-full p-1"><X className="w-4 h-4" /></button>
    </div>
  );

  return (
    <div>
      <Label>{tr('Vidéos du produit (facultatif)', 'Product videos (optional)')}</Label>
      <p className="text-xs text-slate-500 mt-1">
        {tr(`Jusqu'à ${VIDEO_MAX_COUNT} vidéos · MP4, WebM ou MOV · ${VIDEO_MAX_SECONDS} s et ${VIDEO_MAX_MB} Mo maximum chacune. Filmez le produit en entier, en bonne lumière.`,
          `Up to ${VIDEO_MAX_COUNT} videos · MP4, WebM or MOV · ${VIDEO_MAX_SECONDS} s and ${VIDEO_MAX_MB} MB maximum each. Film the whole product in good light.`)}
      </p>
      {total < VIDEO_MAX_COUNT && (
        <button type="button" onClick={() => inputRef.current?.click()} disabled={checking}
          className="mt-3 flex flex-col items-center justify-center w-full h-28 border-2 border-dashed border-slate-300 rounded-xl hover:border-accent disabled:opacity-60">
          {checking ? <CircleNotch className="w-8 h-8 text-slate-400 animate-spin" /> : <FilmSlate className="w-8 h-8 text-slate-400" />}
          <span className="text-sm text-slate-600 mt-1">{checking ? tr('Lecture de la vidéo…', 'Reading video…') : tr('Ajouter une vidéo', 'Add a video')}</span>
        </button>
      )}
      <input ref={inputRef} type="file" multiple accept="video/mp4,video/webm,video/quicktime,.mp4,.webm,.mov" onChange={add} className="hidden" />
      {total > 0 && (
        <div className="grid grid-cols-3 sm:grid-cols-4 gap-4 mt-4">
          {existing.map((v) => (
            <Tile key={v.url} poster={getImageUrl(v.poster)} duration={v.duration}
              onRemove={() => onExistingChange(existing.filter((x) => x.url !== v.url))} />
          ))}
          {items.map((it, i) => (
            <Tile key={it.id} poster={it.posterUrl} duration={it.duration} pct={progress[i]} onRemove={() => removeNew(it.id)} />
          ))}
        </div>
      )}
    </div>
  );
}
