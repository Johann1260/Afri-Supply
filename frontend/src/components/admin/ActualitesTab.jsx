import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Trash, Upload, Newspaper, Eye, PencilSimple, ArrowSquareOut } from '@phosphor-icons/react';
import { useLocale } from '../../context/LocaleContext';
import { blogAPI } from '../../lib/api';
import { toast } from 'sonner';
import { coverSrc } from './shared';
import { useTr } from '../../lib/tr';
import { confirmDialog } from '../ui/confirm';

// Les actualités de l'admin sont les articles du blog public (/blog) : une seule source,
// ce qui est publié ici est exactement ce que voient les visiteurs.
const EMPTY_FORM = { title: '', excerpt: '', content: '', cover_image: '', tags: '', title_en: '', content_en: '', is_published: false };
const inputCls = 'w-full border border-slate-200 rounded-lg px-3 py-2.5 text-sm focus:ring-2 focus:ring-blue-500 outline-none';

const toPayload = (f) => ({
  title: f.title.trim(),
  excerpt: f.excerpt.trim() || null,
  content: f.content,
  cover_image: f.cover_image.trim() || null,
  tags: f.tags.split(',').map((s) => s.trim()).filter(Boolean),
  title_en: f.title_en.trim() || null,
  content_en: f.content_en.trim() || null,
  is_published: f.is_published,
});

const ActualitesTab = () => {
  const tr = useTr();
  const { t } = useLocale();
  const [items, setItems]             = React.useState([]);
  const [loadingList, setLoadingList] = React.useState(true);
  const [filter, setFilter]           = React.useState('all');
  const [form, setForm]               = React.useState(EMPTY_FORM);
  const [editId, setEditId]           = React.useState(null);
  const [saving, setSaving]           = React.useState(false);
  const [uploading, setUploading]     = React.useState(false);
  const [view, setView]               = React.useState('list');
  const fileRef = React.useRef(null);
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));

  const load = React.useCallback(async () => {
    setLoadingList(true);
    try {
      // published=false : l'API renvoie aussi les brouillons aux admins habilités
      const res = await blogAPI.getAll({ published: false, limit: 50 });
      setItems(res.data?.posts || []);
    } catch { toast.error(t('admin.news.loadErr')); }
    finally { setLoadingList(false); }
  }, [t]);
  React.useEffect(() => { load(); }, [load]);

  const fill = (item) => setForm({
    title: item.title || '', excerpt: item.excerpt || '', content: item.content || '',
    cover_image: item.cover_image || '', tags: (item.tags || []).join(', '),
    title_en: item.title_en || '', content_en: item.content_en || '', is_published: !!item.is_published,
  });

  function openCreate() { setEditId(null); setForm(EMPTY_FORM); setView('form'); window.scrollTo({ top: 0, behavior: 'smooth' }); }
  function openEdit(item) { setEditId(item.id); fill(item); setView('form'); window.scrollTo({ top: 0, behavior: 'smooth' }); }
  function cancelForm() { setEditId(null); setForm(EMPTY_FORM); setView('list'); }

  async function handleSave(e) {
    e.preventDefault();
    if (!form.title.trim() || !form.content.trim()) return toast.error(t('admin.news.required'));
    const cover = form.cover_image.trim();
    if (cover && !/^(https:\/\/|\/uploads\/)/.test(cover)) return toast.error(tr('L\'URL de l\'image doit commencer par https://', 'The image URL must start with https://'));
    setSaving(true);
    try {
      if (editId) {
        await blogAPI.update(editId, toPayload(form));
        toast.success(t('admin.news.updated'));
      } else {
        const res = await blogAPI.create(toPayload(form));
        toast.success(t('admin.news.created'));
        if (res.data?.id) setEditId(res.data.id);
      }
      await load();
    } catch (err) {
      const d = err.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : t('admin.err'));
    } finally { setSaving(false); }
  }

  async function handleUploadCover(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!editId) { toast.error(t('admin.news.savFirst')); e.target.value = ''; return; }
    setUploading(true);
    try {
      const res = await blogAPI.uploadCover(editId, file);
      set('cover_image', res.data?.cover_image || '');
      toast.success(t('admin.news.mediaAdded'));
      await load();
    } catch (err) { toast.error(err.response?.data?.detail || t('admin.news.mediaErr')); }
    finally { setUploading(false); if (fileRef.current) fileRef.current.value = ''; }
  }

  async function handleDelete(id) {
    if (!(await confirmDialog(t('admin.news.delCfm'), { danger: true }))) return;
    try { await blogAPI.remove(id); toast.success(t('admin.news.deleted')); if (editId === id) cancelForm(); await load(); }
    catch { toast.error(t('admin.err')); }
  }

  async function togglePublish(item) {
    try {
      await blogAPI.update(item.id, { is_published: !item.is_published });
      toast.success(item.is_published ? t('admin.news.unpublished') : t('admin.news.published'));
      await load();
    } catch { toast.error(t('admin.err')); }
  }

  if (view === 'form') {
    const preview = coverSrc({ cover_image: form.cover_image.trim() });
    return (
      <div className="space-y-4 max-w-3xl">
        <div className="flex items-center gap-2 flex-wrap">
          <button onClick={cancelForm} className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-800 py-1">
            <ArrowLeft className="w-4 h-4" />Retour
          </button>
          <h2 className="text-base font-bold text-slate-900 flex-1 min-w-[10rem]">
            {editId ? t('admin.news.editTitle') : t('admin.news.newTitle')}
          </h2>
          {editId && (
            <button onClick={() => handleDelete(editId)}
              className="flex items-center gap-1.5 px-3 py-2 bg-red-100 text-red-600 rounded-lg text-xs font-medium hover:bg-red-200">
              <Trash className="w-3.5 h-3.5" />Supprimer
            </button>
          )}
        </div>

        <form onSubmit={handleSave} className="bg-white border border-slate-200 rounded-xl p-4 sm:p-6 space-y-4">
          <div>
            <label className="text-xs font-semibold text-slate-600 block mb-1">{tr('Titre *', 'Title *')}</label>
            <input className={inputCls} value={form.title} onChange={(e) => set('title', e.target.value)} required placeholder={t('admin.news.titlePh')} />
          </div>
          <div>
            <label className="text-xs font-semibold text-slate-600 block mb-1">{tr('Extrait', 'Excerpt')}</label>
            <input className={inputCls} placeholder={t('admin.news.excerptPh')} value={form.excerpt} onChange={(e) => set('excerpt', e.target.value)} />
          </div>
          <div>
            <label className="text-xs font-semibold text-slate-600 block mb-1">{tr('Contenu *', 'Content *')}</label>
            <textarea rows={8} className={`${inputCls} resize-y`} value={form.content} onChange={(e) => set('content', e.target.value)} required placeholder={t('admin.news.contentPh')} />
          </div>

          {/* Image de couverture : URL ou fichier envoyé */}
          <div className="space-y-2">
            <label className="text-xs font-semibold text-slate-600 block">{tr('Image de couverture', 'Cover image')}</label>
            <div className="flex flex-col sm:flex-row gap-3">
              <div className="w-full sm:w-40 aspect-video sm:aspect-[4/3] bg-slate-100 rounded-lg border border-slate-200 overflow-hidden flex items-center justify-center shrink-0">
                {preview ? <img src={preview} alt="" className="w-full h-full object-cover" /> : <Newspaper className="w-8 h-8 text-slate-300" />}
              </div>
              <div className="flex-1 space-y-2">
                <input className={inputCls} placeholder="https://images.unsplash.com/…" value={form.cover_image} onChange={(e) => set('cover_image', e.target.value)} />
                {editId ? (
                  <label className={`inline-flex items-center gap-2 px-4 py-2.5 bg-slate-800 text-white rounded-lg text-sm font-medium cursor-pointer hover:bg-slate-900 ${uploading ? 'opacity-60 pointer-events-none' : ''}`}>
                    {uploading ? <span className="w-3.5 h-3.5 border-2 border-white/40 border-t-white rounded-full animate-spin" /> : <Upload className="w-4 h-4" />}
                    {uploading ? tr('Envoi…', 'Uploading…') : tr('Envoyer une image', 'Upload an image')}
                    <input ref={fileRef} type="file" className="hidden" accept="image/jpeg,image/png,image/webp" onChange={handleUploadCover} />
                  </label>
                ) : (
                  <p className="text-xs text-slate-400">{t('admin.news.mediaSavFirst')}</p>
                )}
              </div>
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold text-slate-600 block mb-1">{tr('Mots-clés (séparés par des virgules)', 'Keywords (comma-separated)')}</label>
            <input className={inputCls} placeholder={tr('marché, BTP, Douala', 'market, construction, Douala')} value={form.tags} onChange={(e) => set('tags', e.target.value)} />
          </div>

          <details className="border border-slate-200 rounded-lg">
            <summary className="px-3 py-2.5 text-sm font-medium text-slate-700 cursor-pointer select-none">{tr('Version anglaise (facultatif)', 'English version (optional)')}</summary>
            <div className="p-3 pt-0 space-y-3">
              <input className={inputCls} placeholder="Title (EN)" value={form.title_en} onChange={(e) => set('title_en', e.target.value)} />
              <textarea rows={5} className={`${inputCls} resize-y`} placeholder="Content (EN)" value={form.content_en} onChange={(e) => set('content_en', e.target.value)} />
            </div>
          </details>

          <label className="flex items-center gap-2 text-sm text-slate-700 select-none cursor-pointer">
            <input type="checkbox" checked={form.is_published} onChange={(e) => set('is_published', e.target.checked)} className="w-4 h-4 accent-blue-600" />
            {tr('Publié sur le blog', 'Published on the blog')}
          </label>
          <div className="flex flex-col-reverse sm:flex-row gap-2 pt-1">
            <button type="button" onClick={cancelForm} className="px-4 py-2.5 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50">{tr('Annuler', 'Cancel')}</button>
            <button type="submit" disabled={saving}
              className="px-6 py-2.5 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700 disabled:opacity-60 flex items-center justify-center gap-2">
              {saving && <span className="w-3.5 h-3.5 border-2 border-white/40 border-t-white rounded-full animate-spin" />}
              {saving ? t('admin.news.saving') : editId ? t('admin.news.saveEdit') : t('admin.news.createCta')}
            </button>
          </div>
        </form>
      </div>
    );
  }

  const counts = { all: items.length, published: items.filter((i) => i.is_published).length };
  counts.draft = counts.all - counts.published;
  const shown = items.filter((i) => filter === 'all' || (filter === 'published' ? i.is_published : !i.is_published));

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h2 className="text-base font-bold text-slate-900">
          Actualités {!loadingList && <span className="text-slate-400 font-normal">({items.length})</span>}
        </h2>
        <div className="flex gap-2">
          <Link to="/blog" target="_blank" className="flex items-center gap-1.5 px-3 py-2 border border-slate-200 rounded-lg text-sm text-slate-600 hover:bg-slate-50">
            <ArrowSquareOut className="w-4 h-4" /><span className="hidden sm:inline">{tr('Voir le blog', 'View blog')}</span>
          </Link>
          <button onClick={openCreate} className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-semibold hover:bg-blue-700">
            + Nouvelle
          </button>
        </div>
      </div>

      <div className="flex gap-2 overflow-x-auto -mx-1 px-1 pb-1">
        {[['all', 'Toutes'], ['published', t('admin.news.published.badge')], ['draft', t('admin.news.draft')]].map(([k, label]) => (
          <button key={k} onClick={() => setFilter(k)}
            className={`px-3 py-1.5 rounded-full text-sm border whitespace-nowrap ${filter === k ? 'bg-slate-900 text-white border-slate-900' : 'border-slate-200 text-slate-600 bg-white'}`}>
            {label} <span className="opacity-60">{counts[k]}</span>
          </button>
        ))}
      </div>

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        {loadingList ? (
          <div className="p-12 text-center text-slate-400">{tr('Chargement…', 'Loading…')}</div>
        ) : shown.length === 0 ? (
          <div className="p-12 text-center">
            <Newspaper className="w-10 h-10 mx-auto text-slate-300 mb-3" weight="duotone" />
            <p className="font-semibold text-slate-600 mb-1">{tr('Aucune actualité', 'No news yet')}</p>
            <button onClick={openCreate} className="text-sm text-blue-600 hover:underline">{tr('Créer la première', 'Create the first one')}</button>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {shown.map((item) => (
              <div key={item.id} className="p-4 sm:px-6 flex flex-col sm:flex-row sm:items-start gap-3">
                <div className="flex gap-3 flex-1 min-w-0">
                  {coverSrc(item) ? (
                    <img src={coverSrc(item)} alt="" className="w-20 h-16 sm:w-24 sm:h-16 object-cover rounded-lg border border-slate-200 shrink-0" />
                  ) : (
                    <div className="w-20 h-16 sm:w-24 bg-slate-100 rounded-lg border border-slate-200 shrink-0 flex items-center justify-center">
                      <Newspaper className="w-6 h-6 text-slate-300" />
                    </div>
                  )}
                  <div className="flex-1 min-w-0">
                    <p className="font-semibold text-sm text-slate-900 line-clamp-2">{item.title}</p>
                    <div className="flex items-center gap-2 flex-wrap mt-1">
                      <span className={`px-1.5 py-0.5 rounded text-xs font-medium ${item.is_published ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'}`}>
                        {item.is_published ? t('admin.news.published.badge') : t('admin.news.draft')}
                      </span>
                      <span className="text-xs text-slate-400">{item.created_at?.slice(0, 10)}</span>
                      <span className="text-xs text-slate-400 flex items-center gap-0.5"><Eye className="w-3 h-3" />{item.views || 0}</span>
                    </div>
                    {item.excerpt && <p className="text-xs text-slate-500 mt-1 line-clamp-2">{item.excerpt}</p>}
                  </div>
                </div>
                <div className="grid grid-cols-3 sm:flex gap-1.5 shrink-0">
                  <button onClick={() => togglePublish(item)}
                    className={`px-2.5 py-2 sm:py-1.5 rounded text-xs font-medium ${item.is_published ? 'bg-amber-100 text-amber-700 hover:bg-amber-200' : 'bg-green-100 text-green-700 hover:bg-green-200'}`}>
                    {item.is_published ? t('admin.news.unpublish') : t('admin.news.publish')}
                  </button>
                  <button onClick={() => openEdit(item)} className="px-2.5 py-2 sm:py-1.5 bg-blue-100 text-blue-700 rounded text-xs font-medium hover:bg-blue-200 flex items-center justify-center gap-1">
                    <PencilSimple className="w-3.5 h-3.5" />Modifier
                  </button>
                  <button onClick={() => handleDelete(item.id)} className="px-2.5 py-2 sm:py-1.5 bg-red-100 text-red-600 rounded text-xs font-medium hover:bg-red-200 flex items-center justify-center gap-1">
                    <Trash className="w-3.5 h-3.5" />Supprimer
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export default ActualitesTab;
