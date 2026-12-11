import React, { useState, useEffect } from 'react';
import ProductExtraFields, { emptyExtras, extrasFromProduct, appendExtras } from '../components/products/ProductExtraFields';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Upload, X } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Textarea } from '../components/ui/textarea';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { productsAPI, categoriesAPI } from '../lib/api';
import { toast } from 'sonner';
import CategoryAttributesHint from '../components/products/CategoryAttributesHint';
import { getImageUrl } from '../lib/utils';
import { prepareImage, appendVideos } from '../lib/media';
import ProductVideosInput from '../components/products/ProductVideosInput';
import { useLocale } from '../context/LocaleContext';
import { useAuth } from '../context/AuthContext';
import { useTr, useLoc } from '../lib/tr';

// ── Composant Spécifications Structurées ─────────────────────────────────────
const SpecsBuilder = ({ value, onChange, t }) => {
  const tr = useTr();
  const [rows, setRows] = React.useState(() => {
    try {
      const parsed = typeof value === 'string' ? JSON.parse(value || '{}') : (value || {});
      const entries = Object.entries(parsed);
      return entries.length > 0 ? entries.map(([k, v]) => ({ key: k, val: String(v) })) : [{ key: '', val: '' }];
    } catch {
      return [{ key: '', val: '' }];
    }
  });
  const sync = (updated) => {
    const obj = {};
    updated.forEach(({ key, val }) => { if (key.trim()) obj[key.trim()] = val; });
    onChange(JSON.stringify(obj));
    setRows(updated);
  };
  const update = (idx, field, v) => sync(rows.map((r, i) => i === idx ? { ...r, [field]: v } : r));
  const add = () => sync([...rows, { key: '', val: '' }]);
  const remove = (idx) => sync(rows.filter((_, i) => i !== idx));
  const SUGGESTIONS = [t('spec.norme'),t('spec.matiere'),t('spec.dims'),t('spec.poids'),t('spec.resistance'),t('spec.longueur'),t('spec.largeur'),t('spec.hauteur'),t('spec.epaisseur'),t('spec.diametre'),t('spec.pression'),t('spec.temp'),t('spec.debit'),t('spec.puissance'),t('spec.tension'),t('spec.capacite'),t('spec.surface'),t('spec.certif')];
  return (
    <div className="space-y-2">
      {rows.map((row, idx) => (
        <div key={idx} className="flex gap-2 items-center">
          <input list={`sk-${idx}`} value={row.key} onChange={(e) => update(idx, 'key', e.target.value)}
            placeholder={t('sheet.specs.key')}
            className="flex-1 min-w-0 h-9 rounded-md border border-slate-200 px-3 text-sm focus:outline-none focus:ring-2 focus:ring-accent/50" />
          <datalist id={`sk-${idx}`}>{SUGGESTIONS.map((s) => <option key={s} value={s} />)}</datalist>
          <input value={row.val} onChange={(e) => update(idx, 'val', e.target.value)} placeholder={t('sheet.specs.value')}
            className="flex-1 min-w-0 h-9 rounded-md border border-slate-200 px-3 text-sm focus:outline-none focus:ring-2 focus:ring-accent/50" />
          <button type="button" onClick={() => remove(idx)} className="shrink-0 text-red-400 hover:text-red-600 px-2 text-lg">×</button>
        </div>
      ))}
      <button type="button" onClick={add} className="text-sm text-accent hover:underline">{t('sheet.specs.add')}</button>
      <p className="text-xs text-slate-400 mt-1">{t('product.form.specsDescEdit')}</p>
    </div>
  );
};

export default function EditProductPage() {
  const tr = useTr();
  const { L } = useLoc();
  const { t } = useLocale();
  const { id } = useParams();
  const navigate = useNavigate();
  const { isSupplier } = useAuth();

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [categories, setCategories] = useState([]);
  const [imageFiles, setImageFiles] = useState([]);
  const [imagePreviews, setImagePreviews] = useState([]);
  const [existingImages, setExistingImages] = useState([]);
  const [existingVideos, setExistingVideos] = useState([]);
  const [videoItems, setVideoItems] = useState([]);
  const [videoProgress, setVideoProgress] = useState({});

  const [specsVersion, setSpecsVersion] = useState(0);
  const [formData, setFormData] = useState({
    name: '', description: '', price: '', unit: 'unité',
    min_order_quantity: '1', stock_quantity: '0',
    category_id: '', specifications: '{}', is_available: true,
  });
  const [extras, setExtras] = useState(emptyExtras);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [productRes, catRes] = await Promise.all([
          productsAPI.getById(id),
          categoriesAPI.getAll(),
        ]);
        const p = productRes.data;
        setFormData({
          name: p.name || '',
          description: p.description || '',
          price: p.price?.toString() || '',
          unit: p.unit || 'unité',
          min_order_quantity: p.min_order_quantity?.toString() || '1',
          stock_quantity: p.stock_quantity?.toString() || '0',
          category_id: p.category_id || '',
          specifications: JSON.stringify(p.specifications || {}),
          is_available: p.is_available !== false,
        });
        setExistingImages(p.images || []);
        setExistingVideos(p.videos || []);
        setExtras(extrasFromProduct(p));
        setCategories(catRes.data || []);
      } catch (err) {
        toast.error(t('product.form.notFound'));
        navigate('/dashboard');
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, [id, navigate]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleNewImageChange = async (e) => {
    const files = await Promise.all(Array.from(e.target.files).map(prepareImage));
    setImageFiles((prev) => [...prev, ...files]);
    setImagePreviews((prev) => [...prev, ...files.map((f) => URL.createObjectURL(f))]);
  };

  const removeNewImage = (index) => {
    URL.revokeObjectURL(imagePreviews[index]);
    setImageFiles((prev) => prev.filter((_, i) => i !== index));
    setImagePreviews((prev) => prev.filter((_, i) => i !== index));
  };

  const removeExistingImage = (index) => {
    setExistingImages((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.name || !formData.price || !formData.category_id) {
      toast.error(t('product.form.required'));
      return;
    }
    setSaving(true);
    try {
      const form = new FormData();
      form.append('name', formData.name);
      form.append('description', formData.description || '');
      form.append('price', formData.price);
      form.append('unit', formData.unit);
      form.append('min_order_quantity', formData.min_order_quantity);
      form.append('stock_quantity', formData.stock_quantity);
      form.append('category_id', formData.category_id);
      form.append('specifications', formData.specifications || '{}');
      form.append('is_available', formData.is_available);
      form.append('existing_images', JSON.stringify(existingImages || []));
      appendExtras(form, extras, { edit: true });
      imageFiles.forEach((file) => form.append('images', file));
      form.append('existing_videos', JSON.stringify(existingVideos.map((v) => v.url)));
      if (videoItems.length) await appendVideos(form, videoItems, (i, p) => setVideoProgress((s) => ({ ...s, [i]: p })));
      await productsAPI.update(id, form);
      toast.success(t('product.form.updated'));
      navigate(`/products/${id}`);
    } catch (err) {
      const detail = err.response?.data?.detail;
      let msg = t('product.form.updateError');
      if (Array.isArray(detail)) msg = detail.map((d) => d.msg || d.type).join(' • ');
      else if (typeof detail === 'string') msg = detail;
      else if (typeof detail === 'object' && detail?.msg) msg = detail.msg;
      else if (err.message) msg = err.message;
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  };

  const UNITS = [
    { val: 'unité',  label: t('product.unit.unit') },
    { val: 'kg',     label: 'kg' },
    { val: 'tonne',  label: t('product.unit.tonne') },
    { val: 'm²',     label: 'm²' },
    { val: 'm',      label: t('product.unit.m') },
  ];

  if (loading) return <Layout><div className="p-12 text-center">{t('common.loading')}</div></Layout>;

  return (
    <Layout>
      <div className="max-w-4xl mx-auto px-4 py-8">
        <Button variant="ghost" onClick={() => navigate('/dashboard')} className="mb-6">
          <ArrowLeft className="mr-2 h-4 w-4" /> {t('product.form.backDash')}
        </Button>

        <Card>
          <CardHeader>
            <CardTitle className="text-3xl">{t('product.form.editTitle')}</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-8">

              <div>
                <Label>{t('product.form.nameLabel')} *</Label>
                <Input name="name" value={formData.name} onChange={handleChange} required />
              </div>

              <div className="grid grid-cols-2 gap-6">
                <div>
                  <Label>{t('product.form.priceShort')} *</Label>
                  <Input type="number" name="price" value={formData.price} onChange={handleChange} required />
                </div>
                <div>
                  <Label>{t('product.form.unitLabel')}</Label>
                  <Select value={formData.unit} onValueChange={(v) => setFormData((p) => ({ ...p, unit: v }))}>
                    <SelectTrigger><SelectValue /></SelectTrigger>
                    <SelectContent>
                      {UNITS.map((u) => <SelectItem key={u.val} value={u.val}>{u.label}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-6">
                <div>
                  <Label>{t('product.form.minQtyShort')}</Label>
                  <Input type="number" name="min_order_quantity" value={formData.min_order_quantity} onChange={handleChange} />
                </div>
                <div>
                  <Label>{t('product.form.stockShort')}</Label>
                  <Input type="number" name="stock_quantity" value={formData.stock_quantity} onChange={handleChange} />
                </div>
              </div>

              <div>
                <Label>{t('product.form.catLabel')} *</Label>
                <Select value={formData.category_id} onValueChange={(v) => setFormData((p) => ({ ...p, category_id: v }))} required>
                  <SelectTrigger><SelectValue placeholder={t('product.form.catSelectPh')} /></SelectTrigger>
                  <SelectContent>
                    {categories.map((c) => (
                      <SelectItem key={c.id} value={c.id}>{L(c)}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div>
                <Label>{t('product.form.descLabel')}</Label>
                <Textarea name="description" value={formData.description} onChange={handleChange} rows={5} />
              </div>

              <div>
                <Label>{t('product.form.specsLabel')}</Label>
                <p className="text-xs text-slate-500 mb-2">{t('product.form.specsDescEdit')}</p>
                <CategoryAttributesHint categoryId={formData.category_id} specifications={formData.specifications}
                  onApply={(v) => { setFormData((p) => ({ ...p, specifications: v })); setSpecsVersion((n) => n + 1); }} />
                <SpecsBuilder
                  key={specsVersion}
                  value={formData.specifications}
                  onChange={(v) => setFormData((p) => ({ ...p, specifications: v }))}
                  t={t}
                />
              </div>

              <ProductExtraFields value={extras} onChange={setExtras} basePrice={formData.price} />

              {existingImages.length > 0 && (
                <div>
                  <Label>{t('product.form.existingImages')}</Label>
                  <div className="grid grid-cols-4 gap-4 mt-3">
                    {existingImages.map((url, i) => (
                      <div key={i} className="relative">
                        <img src={getImageUrl(url)} alt="" className="w-full h-32 object-cover rounded border" />
                        <button type="button" onClick={() => removeExistingImage(i)}
                          className="absolute top-1 right-1 bg-red-500 text-white rounded-full p-1">
                          <X className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <Label>{t('product.form.addNewImages')}</Label>
                <label className="mt-3 block w-full h-40 border-2 border-dashed border-slate-300 rounded-xl cursor-pointer hover:border-accent text-center pt-12">
                  <Upload className="mx-auto w-10 h-10 text-slate-400" />
                  <input type="file" multiple accept="image/*" onChange={handleNewImageChange} className="hidden" />
                </label>
                {imagePreviews.length > 0 && (
                  <div className="grid grid-cols-4 gap-4 mt-6">
                    {imagePreviews.map((p, i) => (
                      <div key={i} className="relative">
                        <img src={p} alt="" className="w-full h-32 object-cover rounded border" />
                        <button type="button" onClick={() => removeNewImage(i)}
                          className="absolute top-1 right-1 bg-red-500 text-white rounded-full p-1">
                          <X className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <ProductVideosInput existing={existingVideos} onExistingChange={setExistingVideos} items={videoItems} onItemsChange={setVideoItems} progress={videoProgress} />

              <div className="flex gap-3">
                <Button type="button" variant="outline" className="py-6 px-6" disabled={saving} onClick={() => navigate(-1)}>
                  {tr('Annuler', 'Cancel')}
                </Button>
                <Button type="submit" className="flex-1 py-6 text-lg" disabled={saving}>
                  {saving ? t('common.loading') : t('product.form.save')}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>
    </Layout>
  );
}
