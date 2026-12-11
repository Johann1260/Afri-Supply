import React, { useState, useEffect, useRef } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import {
  ShoppingCart, Heart, Star, Minus, Plus, MapPin, Package,
  Truck, Shield, ChatCircle, CaretLeft, FileText, FilePdf, CheckCircle, SealCheck,
  Play,
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { ProductGrid } from '../components/products';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Textarea } from '../components/ui/textarea';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/ui/tabs';
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from '../components/ui/dialog';
import { productsAPI, reviewsAPI, favoritesAPI, rfqAPI, messagesAPI, deliveryAPI, supplierAPI } from '../lib/api';
import { PageShell, Panel, Crumbs, SectionTitle, SupplierAvatar, RfqBanner } from '../components/design';
import { useCart } from '../context/CartContext';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import { formatPrice, formatDate, getImageUrl } from '../lib/utils';
import { toast } from 'sonner';
import { PriceBlock, ReportProduct, ReviewExtras, unitPriceFor } from '../components/products/ProductPricing';
import ShareButton from '../components/common/ShareButton';
import { useDeliveryCity } from '../lib/deliveryCity';
import { useLoc } from '../lib/tr';

const ProductDetailPage = () => {
  const { tr, L, u } = useLoc();
  const { id } = useParams();
  const navigate = useNavigate();
  const { addToCart, loading: cartLoading } = useCart();
  const { isAuthenticated, user, isBuyer } = useAuth();
  // Visiteur (redirigé à la connexion) ou acheteur : un fournisseur ou un admin n'achète pas.
  const canBuy = !isAuthenticated || isBuyer;
  const { t, tf, localizeAnon } = useLocale();

  const [product, setProduct] = useState(null);
  const [rates, setRates] = useState([]);
  // Encart fournisseur : profil public et autres produits du même fournisseur
  useEffect(() => {
    const sid = product?.supplier_id;
    if (!sid) return;
    supplierAPI.getProfile(sid).then((r) => setSupplier(r.data || null)).catch(() => setSupplier(null));
    productsAPI.getAll({ supplier_id: sid, limit: 11 })
      .then((r) => setSupplierProducts((r.data || []).filter((x) => x.id !== product.id).slice(0, 10)))
      .catch(() => setSupplierProducts([]));
  }, [product?.supplier_id, product?.id]);
  useEffect(() => {
    if (!product?.supplier_id) return;
    deliveryAPI.supplierRates(product.supplier_id).then((r) => setRates(r.data || [])).catch(() => setRates([]));
  }, [product?.supplier_id]);
  const [reviews, setReviews] = useState([]);
  const [relatedProducts, setRelatedProducts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [quantity, setQuantity] = useState(1);
  const [selectedImage, setSelectedImage] = useState(0);
  const [isFavorite, setIsFavorite] = useState(false);
  const [rfqDialogOpen, setRfqDialogOpen] = useState(false);
  const [contactDialogOpen, setContactDialogOpen] = useState(false);
  const [deliveryOpen, setDeliveryOpen] = useState(false);
  const [supplier, setSupplier] = useState(null);
  const [supplierProducts, setSupplierProducts] = useState([]);
  const [downloadingSheet, setDownloadingSheet] = useState(false);
  const [sheetDownloaded, setSheetDownloaded] = useState(false);
  const deliveryMsgRef = useRef(null);
  const [rfqData, setRfqData] = useState({
    quantity: '', target_price: '', delivery_location: '',
    delivery_deadline: '', specifications: '', notes: ''
  });
  const [contactMessage, setContactMessage] = useState('');
  const [city] = useDeliveryCity();
  const [variants, setVariants] = useState([]);
  useEffect(() => {
    productsAPI.variants(id).then((r) => setVariants(r.data || [])).catch(() => setVariants([]));
  }, [id]);

  useEffect(() => {
    const fetchProduct = async () => {
      try {
        setLoading(true);
        const [productRes, reviewsRes] = await Promise.all([
          productsAPI.getById(id, city ? { city } : undefined),
          reviewsAPI.getByProduct(id),
        ]);
        setProduct(productRes.data);
        setReviews(reviewsRes.data);
        setQuantity(productRes.data.min_order_quantity || 1);

        if (productRes.data.category_id) {
          const relatedRes = await productsAPI.getAll({
            category_id: productRes.data.category_id, limit: 11
          });
          setRelatedProducts(relatedRes.data.filter((p) => p.id !== id).slice(0, 10));
        }
      } catch {
        toast.error(t('product.notFound'));
        navigate('/products');
      } finally {
        setLoading(false);
      }
    };
    fetchProduct();
  }, [id, navigate, city]);

  const handleAddToCart = async () => {
    if (!isAuthenticated) { toast.error(t('common.loginRequired')); navigate('/login'); return; }
    try {
      const q = Math.max(product.min_order_quantity || 1, quantity);
      if (q !== quantity) setQuantity(q);
      await addToCart(product.id, q);
      toast.success(`${t('products.addToCart')} — ${tr('prix réservé 24 h', 'price held 24 h')}`);
    } catch { toast.error(t('common.error')); }
  };

  const handleToggleFavorite = async () => {
    if (!isAuthenticated) { toast.error(t('common.loginRequired')); return; }
    try {
      if (isFavorite) { await favoritesAPI.remove(product.id); setIsFavorite(false); }
      else { await favoritesAPI.add(product.id); setIsFavorite(true); }
    } catch { toast.error(t('common.error')); }
  };

  const handleSubmitRFQ = async () => {
    if (!isAuthenticated) { navigate('/login'); return; }
    if (!rfqData.quantity || !rfqData.delivery_location) {
      toast.error(t('rfq.quantityLocation')); return;
    }
    try {
      await rfqAPI.create({
        product_id: product.id, supplier_id: product.supplier_id,
        quantity: parseInt(rfqData.quantity),
        target_price: rfqData.target_price ? parseFloat(rfqData.target_price) : null,
        delivery_location: rfqData.delivery_location,
        delivery_deadline: rfqData.delivery_deadline || null,
        specifications: rfqData.specifications || null,
        notes: rfqData.notes || null,
      });
      toast.success(t('rfq.sent'));
      setRfqDialogOpen(false);
      setRfqData({ quantity: '', target_price: '', delivery_location: '', delivery_deadline: '', specifications: '', notes: '' });
    } catch (error) {
      toast.error(error.response?.data?.detail?.[0]?.msg || t('common.error'));
    }
  };

  const handleSendMessage = async () => {
    if (!isAuthenticated) { navigate('/login'); return; }
    if (!contactMessage.trim()) { toast.error(t('common.msg.required')); return; }
    try {
      await messagesAPI.send({ receiver_id: product.supplier_id, content: contactMessage.trim(), product_id: product.id });
      toast.success(t('common.sent'));
      setContactDialogOpen(false);
      setContactMessage('');
    } catch { toast.error(t('common.error')); }
  };

  // FIX: downloadSheet simplifié, ouverture dans nouvel onglet
  const handleDownloadSheet = () => {
    setDownloadingSheet(true);
    const url = productsAPI.getProductSheet(product.id);
    window.open(url, '_blank');
    setDownloadingSheet(false);
    setSheetDownloaded(true);
    setTimeout(() => setSheetDownloaded(false), 3000);
  };

  const name = product ? tf(product, 'name') : '';
  const supplierName = product ? localizeAnon(product.supplier_company || product.supplier_name) : '';
  const total = product ? unitPriceFor(product, quantity) * quantity : 0;
  // Galerie : photos puis vidéos, toutes dans le même cadre carré
  const media = product ? [...(product.images || []).map((src) => ({ kind: 'image', src })),
    ...(product.videos || []).map((v) => ({ kind: 'video', src: v.url, poster: v.poster }))] : [];
  const images = media;
  const current = media[selectedImage];
  // « Produits similaires » sans répéter ceux déjà montrés pour le même fournisseur
  const similar = relatedProducts.filter((x) => !supplierProducts.some((y) => y.id === x.id));

  if (loading) {
    return (
      <Layout>
        <PageShell>
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4">
            <div className="h-4 w-64 bg-slate-200 rounded animate-pulse mb-3" />
            <Panel className="p-4 sm:p-6 animate-pulse grid grid-cols-1 lg:grid-cols-2 gap-8">
              <div className="aspect-square bg-slate-200 rounded-xl" />
              <div className="space-y-4">
                <div className="h-4 bg-slate-200 rounded w-1/4" />
                <div className="h-8 bg-slate-200 rounded w-3/4" />
                <div className="h-28 bg-slate-200 rounded-xl" />
                <div className="h-11 bg-slate-200 rounded-full" />
              </div>
            </Panel>
          </div>
        </PageShell>
      </Layout>
    );
  }

  if (!product) return null;

  // Quantité toujours entre le minimum de commande et le stock
  const clampQty = (q) => Math.max(product.min_order_quantity || 1, Math.min(product.stock_quantity || Infinity, Number(q) || 0));

  return (
    <Layout>
      <PageShell>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4">
          <div className="flex items-center gap-3 mb-3 min-w-0">
            <button onClick={() => navigate(-1)} className="shrink-0 inline-flex items-center gap-1 text-sm text-slate-600 hover:text-accent" data-testid="back-button">
              <CaretLeft className="w-4 h-4" />{t('common.back')}
            </button>
            <span className="w-px h-4 bg-slate-300 shrink-0" />
            <Crumbs items={[[tr('Accueil', 'Home'), '/'], [tr('Produits', 'Products'), '/products'],
              ...(product.category_id ? [[L(product, 'category_name') || tr('Famille', 'Family'), `/products?category_id=${product.category_id}`]] : []), [name]]} />
          </div>

          {/* Bloc principal : galerie + informations d'achat */}
          <Panel className="p-4 sm:p-6 grid grid-cols-1 lg:grid-cols-2 gap-6 lg:gap-10">
            <div className="flex flex-col-reverse lg:flex-row gap-3 lg:self-start lg:sticky lg:top-[128px]">
              {images.length > 1 && (
                <div className="flex lg:flex-col gap-2 overflow-x-auto no-scrollbar lg:max-h-[30rem] lg:overflow-y-auto">
                  {media.map((m, i) => (
                    <button key={i} type="button" onClick={() => setSelectedImage(i)}
                      onMouseEnter={() => m.kind === 'image' && setSelectedImage(i)}
                      aria-label={m.kind === 'video' ? `${tr('Vidéo', 'Video')} ${i + 1}` : `Photo ${i + 1}`}
                      className={`relative shrink-0 w-16 h-16 lg:w-[72px] lg:h-[72px] rounded-lg overflow-hidden border-2 bg-white transition-colors ${selectedImage === i ? 'border-accent' : 'border-transparent hover:border-slate-300'}`}>
                      <img src={getImageUrl(m.kind === 'video' ? m.poster : m.src, 200)} alt="" className="w-full h-full object-cover" />
                      {m.kind === 'video' && (
                        <span className="absolute inset-0 flex items-center justify-center bg-black/25">
                          <Play size={18} weight="fill" className="text-white drop-shadow" />
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              )}
              <div className="relative flex-1 aspect-square bg-slate-100 rounded-xl overflow-hidden">
                {current?.kind === 'video' ? (
                  <video key={current.src} src={current.src} poster={getImageUrl(current.poster)} controls playsInline preload="none"
                    className="w-full h-full object-contain bg-black" />
                ) : current ? (
                  <img src={getImageUrl(current.src, 900)} alt={name} className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-slate-300"><Package className="w-24 h-24" /></div>
                )}
                {product.on_promo && Number(product.effective_price) < Number(product.price) && (
                  <span className="absolute top-3 left-3 bg-accent text-white text-xs font-bold px-2 py-1 rounded">
                    -{Math.round((1 - product.effective_price / product.price) * 100)}%
                  </span>
                )}
                {images.length > 1 && (
                  <span className="absolute bottom-3 right-3 rounded-full bg-slate-900/70 text-white text-[11px] px-2 py-0.5">{selectedImage + 1} / {images.length}</span>
                )}
              </div>
            </div>

            <div className="min-w-0">
              {product.category_name && (
                <Link to={`/products?category_id=${product.category_id}`} className="inline-flex items-center rounded-full bg-slate-100 hover:bg-accent/10 hover:text-accent text-slate-600 text-xs font-medium px-2.5 py-1">
                  {L(product, 'category_name')}
                </Link>
              )}

              <div className="flex items-start justify-between gap-3 mt-2">
                <h1 className="font-heading font-bold text-xl sm:text-2xl lg:text-[28px] leading-snug text-slate-900">{name}</h1>
                <ShareButton title={name} className="shrink-0 mt-1" />
              </div>

              <div className="mt-2 mb-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                {product.rating > 0 ? (
                  <span className="inline-flex items-center gap-1">
                    {[...Array(5)].map((_, i) => (
                      <Star key={i} className={`w-4 h-4 ${i < Math.round(product.rating) ? 'text-amber-400' : 'text-slate-200'}`} weight="fill" />
                    ))}
                    <span className="font-semibold ml-1">{product.rating.toFixed(1)}</span>
                    <span className="text-slate-500">({product.review_count} {t('products.reviews')})</span>
                  </span>
                ) : <span className="text-slate-400">{tr('Pas encore d\'avis', 'No reviews yet')}</span>}
                <Link to={`/suppliers/${product.supplier_id}`} className="inline-flex items-center gap-1 text-sky-700 hover:text-accent">
                  <SealCheck size={15} weight="fill" />{supplierName}
                </Link>
              </div>

              <PriceBlock product={product} quantity={quantity} t={t} onPick={canBuy ? (q) => setQuantity(clampQty(q)) : undefined} />

              {product.delivery_city && (
                <div className={`mb-4 rounded-lg border p-3 text-sm ${product.delivers_to_city ? 'bg-emerald-50 border-emerald-200' : 'bg-slate-50 border-slate-200'}`}>
                  {product.delivers_to_city ? (<>
                    <p className="font-semibold text-emerald-800">
                      {formatPrice(total + product.delivery_fee)} {tr('livrés à', 'delivered to')} {product.delivery_city} {tr('pour', 'for')} {quantity} {u(product.unit, quantity)}
                    </p>
                    <p className="text-xs text-emerald-700">
                      {tr('Livraison', 'Delivery')} {formatPrice(product.delivery_fee)} {tr('par commande', 'per order')}{product.delivery_lead_days != null ? tr(` · ${product.delivery_lead_days} jour(s) après expédition`, ` · ${product.delivery_lead_days} day(s) after dispatch`) : ''}
                      {' · '}{tr('soit', 'i.e.')} {formatPrice(Math.round((total + product.delivery_fee) / Math.max(1, quantity)))} / {u(product.unit)}
                    </p>
                  </>) : (
                    <p className="text-slate-600">Ce fournisseur n'a pas de tarif de livraison pour {product.delivery_city}. Demandez un devis ou contactez-le.</p>
                  )}
                </div>
              )}

              <div className={`inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-semibold mb-4 ${
                product.is_available ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                <span className={`w-2 h-2 rounded-full ${product.is_available ? 'bg-emerald-500' : 'bg-red-500'}`} />
                {product.is_available ? `${t('products.inStock')} (${product.stock_quantity})` : t('products.outOfStock')}
              </div>

              {canBuy ? (<>
                <div className="flex flex-wrap items-center gap-3 sm:gap-4">
                  <span className="text-sm font-semibold text-slate-700">{t('products.quantity')}</span>
                  <div className="flex items-center rounded-xl border border-slate-300 bg-white">
                    <button type="button" onClick={() => setQuantity((q) => clampQty(q - 1))}
                      className="w-10 h-10 flex items-center justify-center rounded-l-xl hover:bg-slate-50" aria-label={tr('Moins', 'Less')} data-testid="quantity-decrease"><Minus className="w-4 h-4" /></button>
                    <input type="number" inputMode="numeric" aria-label={t('products.quantity')} data-testid="quantity-input"
                      value={quantity || ''} min={product.min_order_quantity} max={product.stock_quantity}
                      onChange={(e) => setQuantity(Math.max(0, parseInt(e.target.value, 10) || 0))}
                      onBlur={() => setQuantity(clampQty(quantity))}
                      className="w-16 text-center font-semibold bg-transparent focus:outline-none [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none" />
                    <button type="button" onClick={() => setQuantity((q) => clampQty(q + 1))}
                      className="w-10 h-10 flex items-center justify-center rounded-r-xl hover:bg-slate-50" aria-label={tr('Plus', 'More')} data-testid="quantity-increase"><Plus className="w-4 h-4" /></button>
                  </div>
                  <span className="text-sm text-slate-500">{u(product.unit, quantity)} · total <strong className="text-slate-900 text-base">{formatPrice(total)}</strong></span>
                </div>
                <p className="mt-2 mb-5 text-xs text-slate-500" data-testid="vat-breakdown">
                  {product.supplier_vat_registered
                    ? (() => { const ht = Math.round(total / 1.1925); return tr(`Prix TTC — dont HT ${formatPrice(ht)} et TVA 19,25 % ${formatPrice(total - ht)}`, `Price incl. VAT — ${formatPrice(ht)} excl. VAT and 19.25% VAT ${formatPrice(total - ht)}`); })()
                    : tr('Fournisseur non assujetti à la TVA : prix sans TVA', 'Supplier not VAT-registered: price without VAT')}
                  {' · '}{tr(`Minimum ${product.min_order_quantity} ${product.unit} · prix réservé 24 h après ajout au panier`, `Minimum ${product.min_order_quantity} ${u(product.unit, product.min_order_quantity)} · price held 24 h after adding to cart`)}
                </p>

                {/* Bloc d'achat : même gabarit que les actions de la vitrine fournisseur */}
                <div className="rounded-2xl bg-slate-50 border border-slate-100 p-2.5 space-y-2">
                  <button type="button" onClick={handleAddToCart} disabled={!product.is_available || cartLoading} data-testid="add-to-cart-main"
                    className="group w-full inline-flex items-center gap-3 rounded-xl bg-accent hover:bg-accent-hover text-white font-semibold h-12 pl-2 pr-4 shadow-[0_8px_20px_-10px_rgba(255,106,0,0.7)] hover:-translate-y-px transition-all disabled:opacity-50 disabled:hover:translate-y-0">
                    <span className="w-8 h-8 shrink-0 rounded-lg bg-white/20 flex items-center justify-center"><ShoppingCart size={18} weight="bold" /></span>
                    <span className="flex-1 text-left whitespace-nowrap">{t('products.addToCart')}</span>
                    <span className="hidden sm:inline text-sm font-bold tabular-nums">{formatPrice(total)}</span>
                  </button>
                  <div className="grid grid-cols-[1fr_1fr_auto] gap-2">
                    <button type="button" onClick={() => setRfqDialogOpen(true)} data-testid="request-quote-btn"
                      className="inline-flex items-center justify-center sm:justify-start gap-1.5 sm:gap-2 rounded-xl bg-white border border-slate-200 hover:border-primary/40 hover:bg-primary/5 text-primary font-semibold text-sm h-11 px-2 sm:pl-1.5 sm:pr-3 transition-colors min-w-0">
                      <span className="w-7 h-7 sm:w-8 sm:h-8 shrink-0 rounded-lg bg-primary/10 flex items-center justify-center"><FileText size={17} weight="duotone" /></span>
                      <span className="truncate"><span className="sm:hidden">{tr('Devis', 'Quote')}</span><span className="hidden sm:inline">{t('products.requestQuote')}</span></span>
                    </button>
                    <button type="button" onClick={() => setContactDialogOpen(true)} data-testid="contact-supplier"
                      className="inline-flex items-center justify-center sm:justify-start gap-1.5 sm:gap-2 rounded-xl bg-white border border-slate-200 hover:border-primary/40 hover:bg-primary/5 text-primary font-semibold text-sm h-11 px-2 sm:pl-1.5 sm:pr-3 transition-colors min-w-0">
                      <span className="w-7 h-7 sm:w-8 sm:h-8 shrink-0 rounded-lg bg-primary/10 flex items-center justify-center"><ChatCircle size={17} weight="duotone" /></span>
                      <span className="truncate"><span className="sm:hidden">Message</span><span className="hidden sm:inline">{t('products.contact')}</span></span>
                    </button>
                    <button type="button" onClick={handleToggleFavorite} aria-label={tr('Favori', 'Favourite')} aria-pressed={isFavorite} data-testid="add-to-favorites"
                      className={`w-11 h-11 inline-flex items-center justify-center rounded-xl border transition-colors ${isFavorite ? 'bg-red-50 border-red-200 text-red-500' : 'bg-white border-slate-200 text-slate-500 hover:text-red-500 hover:border-red-200'}`}>
                      <Heart size={20} weight={isFavorite ? 'fill' : 'regular'} />
                    </button>
                  </div>
                </div>
              </>) : (
                <p className="text-sm text-slate-500 bg-slate-50 rounded-lg p-4">{t('products.buyersOnly')}</p>
              )}

              {variants.length > 0 && (
                <div className="mt-5" data-testid="product-variants">
                  <p className="text-sm font-semibold text-slate-700 mb-2">{tr('Autres variantes chez ce fournisseur', 'Other variants from this supplier')}</p>
                  <div className="flex flex-wrap gap-2">
                    {variants.map((v) => (
                      <Link key={v.id} to={`/products/${v.id}`}
                        className="text-xs border border-slate-200 rounded-full px-3 py-1.5 hover:border-accent hover:text-accent">
                        {L(v)} <span className="text-slate-400">· {formatPrice(v.price)}/{u(v.unit)}</span>
                      </Link>
                    ))}
                  </div>
                </div>
              )}

              <ul className="mt-6 pt-5 border-t border-slate-100 grid grid-cols-3 gap-3 text-center">
                {[[Shield, t('checkout.secure')], [Truck, t('product.delivery.cemac')], [MapPin, t('product.tracking.realtime')]].map(([Icon, l]) => (
                  <li key={l} className="flex flex-col items-center gap-1.5">
                    <span className="w-9 h-9 rounded-full bg-primary/5 text-primary flex items-center justify-center"><Icon size={18} weight="duotone" /></span>
                    <span className="text-[11px] sm:text-xs text-slate-600 leading-tight">{l}</span>
                  </li>
                ))}
              </ul>
            </div>
          </Panel>

          {/* Détails + colonne fournisseur */}
          <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem] items-start">
            <Panel className="p-4 sm:p-6">
              <Tabs defaultValue="description">
                <TabsList className="w-full justify-start border-b border-slate-200 rounded-none bg-transparent h-auto p-0 gap-6 overflow-x-auto no-scrollbar">
                  {[['description', t('products.description')], ['specifications', t('products.specifications')], ['reviews', `${t('product.reviews.tab')} (${reviews.length})`]].map(([v, l]) => (
                    <TabsTrigger key={v} value={v}
                      className="rounded-none px-0 pb-3 text-[15px] font-semibold text-slate-500 border-b-2 border-transparent data-[state=active]:border-accent data-[state=active]:text-slate-900 data-[state=active]:shadow-none data-[state=active]:bg-transparent">
                      {l}
                    </TabsTrigger>
                  ))}
                </TabsList>

                <TabsContent value="description" className="pt-5">
                  <p className="text-slate-700 leading-relaxed whitespace-pre-wrap">{tf(product, 'description') || '—'}</p>
                </TabsContent>

                <TabsContent value="specifications" className="pt-5">
                  {product.specifications && Object.keys(product.specifications).length > 0 ? (
                    <div className="rounded-lg border border-slate-200 overflow-hidden">
                      <table className="w-full text-sm">
                        <tbody>
                          {Object.entries(product.specifications).map(([key, value], i) => (
                            <tr key={key} className={i % 2 === 0 ? 'bg-slate-50' : 'bg-white'}>
                              <td className="px-4 py-2.5 font-medium text-slate-600 capitalize w-1/3">{key.replace(/_/g, ' ')}</td>
                              <td className="px-4 py-2.5 text-slate-900">{value}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="text-slate-500">{t('product.specs.empty')}</p>
                  )}
                </TabsContent>

                <TabsContent value="reviews" className="pt-5">
                  {reviews.length > 0 ? (
                    <div className="space-y-5">
                      {reviews.map((review) => (
                        <div key={review.id} className="border-b border-slate-100 pb-5 last:border-0">
                          <div className="flex items-center gap-3 mb-2">
                            <div className="w-10 h-10 bg-primary/10 rounded-full flex items-center justify-center">
                              <span className="font-semibold text-primary">{review.user_name?.[0]?.toUpperCase()}</span>
                            </div>
                            <div>
                              <p className="font-medium">{review.user_name}</p>
                              <p className="text-xs text-slate-500">{formatDate(review.created_at)}</p>
                            </div>
                          </div>
                          <div className="flex items-center gap-0.5 mb-2">
                            {[...Array(5)].map((_, i) => (
                              <Star key={i} className={`w-4 h-4 ${i < review.rating ? 'text-amber-400' : 'text-slate-200'}`} weight="fill" />
                            ))}
                          </div>
                          {review.comment && <p className="text-slate-700">{review.comment}</p>}
                          <ReviewExtras review={review} onReplied={(r) => setReviews((rs) => rs.map((x) => (x.id === r.id ? r : x)))} />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-slate-500">{t('product.reviews.empty')}</p>
                  )}
                  <div className="mt-6"><ReportProduct productId={product.id} /></div>
                </TabsContent>
              </Tabs>
            </Panel>

            <aside className="space-y-4 lg:sticky lg:top-[128px]">
              {/* Encart fournisseur */}
              <Panel className="p-5">
                <div className="flex items-start gap-3">
                  <SupplierAvatar name={supplier?.company_name || supplierName} />
                  <div className="min-w-0">
                    <Link to={`/suppliers/${product.supplier_id}`} className="block font-heading font-bold text-slate-900 hover:text-accent truncate">{supplierName}</Link>
                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                      <span className="inline-flex items-center gap-1 rounded-full bg-sky-50 text-sky-700 font-semibold px-2 py-0.5"><SealCheck size={12} weight="fill" /> {tr('Vérifié', 'Verified')}</span>
                      <span className="inline-flex items-center gap-1 text-slate-500"><MapPin size={12} />{supplier?.city || tr('Cameroun', 'Cameroon')}</span>
                    </div>
                  </div>
                </div>
                <dl className="mt-4 grid grid-cols-3 divide-x divide-slate-100 rounded-xl bg-slate-50 py-2.5 text-center">
                  <div><dd className="font-heading font-bold text-slate-900">{supplier?.product_count ?? '—'}</dd><dt className="text-[11px] text-slate-500">{tr('produits', 'products')}</dt></div>
                  <div><dd className="font-heading font-bold text-slate-900">{supplier?.orders_completed ?? '—'}</dd><dt className="text-[11px] text-slate-500">{tr('livrées', 'delivered')}</dt></div>
                  <div><dd className="font-heading font-bold text-slate-900 inline-flex items-center gap-0.5">{supplier?.rating ? <><Star size={12} weight="fill" className="text-amber-400" />{Number(supplier.rating).toFixed(1)}</> : '—'}</dd><dt className="text-[11px] text-slate-500">{supplier?.rating_count || 0} {tr('avis', 'reviews')}</dt></div>
                </dl>
                {supplier?.member_since && <p className="mt-3 text-xs text-slate-500">Sur AfriSupply depuis {new Date(supplier.member_since).getFullYear()}</p>}
                <div className="mt-4 flex gap-2">
                  <Link to={`/suppliers/${product.supplier_id}`} className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full border border-slate-300 hover:border-slate-900 text-sm font-semibold text-slate-800 h-10 transition-colors">
                    {tr('Voir le fournisseur', 'View supplier')}
                  </Link>
                  {canBuy && (
                    <button type="button" onClick={() => setContactDialogOpen(true)} className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-full bg-primary hover:bg-primary-light text-white text-sm font-semibold h-10 transition-colors">
                      <ChatCircle size={16} /> Écrire
                    </button>
                  )}
                </div>
              </Panel>

              {canBuy && (
                <Panel className="p-5">
                  <p className="font-bold text-slate-900 flex items-center gap-2"><Truck size={18} className="text-primary" />
                    {rates.length > 0 ? t('delivery.rates.public') : t('delivery.discuss')}</p>
                  {rates.length > 0 ? (
                    <ul className="mt-2 text-sm divide-y divide-slate-100" data-testid="product-delivery-rates">
                      {rates.slice(0, 5).map((r) => (
                        <li key={r.city} className="flex justify-between gap-3 py-1.5">
                          <span className="text-slate-600">{r.city === '*' ? t('delivery.rates.other') : r.city}</span>
                          <span className="whitespace-nowrap font-medium text-slate-900">
                            {formatPrice(r.fee)}{r.lead_days != null ? <span className="text-slate-500 font-normal"> · {t('delivery.days').replace('{n}', r.lead_days)}</span> : ''}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : <p className="text-xs text-slate-500 mt-1">{t('delivery.feeBySupplier')}</p>}
                  <button type="button" onClick={() => setDeliveryOpen(true)} className="mt-3 w-full h-9 rounded-full border border-slate-300 hover:border-slate-900 text-sm font-semibold text-slate-800 transition-colors">
                    {t('delivery.askPrice')}
                  </button>
                </Panel>
              )}

              <Panel className="p-5 flex items-center gap-3">
                <span className="w-10 h-10 shrink-0 rounded-lg bg-red-50 text-red-500 flex items-center justify-center"><FilePdf size={22} /></span>
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-sm text-slate-900">{t('sheet.title')}</p>
                  <p className="text-xs text-slate-500 truncate">{t('sheet.subtitle')}</p>
                </div>
                <button onClick={handleDownloadSheet} disabled={downloadingSheet} data-testid="download-sheet"
                  className="shrink-0 inline-flex items-center gap-1 rounded-full bg-slate-900 hover:bg-primary text-white text-xs font-semibold px-3 h-8 transition-colors disabled:opacity-60">
                  {sheetDownloaded ? (<><CheckCircle className="w-3.5 h-3.5" weight="fill" /> {t('sheet.downloaded')}</>)
                    : downloadingSheet ? t('sheet.generating') : t('sheet.download')}
                </button>
              </Panel>
            </aside>
          </div>

          {supplierProducts.length > 0 && (
            <section className="mt-8">
              <SectionTitle title={tr('Autres produits de ce fournisseur', 'More from this supplier')} to={`/suppliers/${product.supplier_id}`} label={tr('Voir la boutique', 'Visit the shop')} />
              <ProductGrid products={supplierProducts} loading={false} />
            </section>
          )}

          {similar.length > 0 && (
            <section className="mt-8">
              <SectionTitle title={t('products.related')} sub={product.category_name ? tr(`Dans ${product.category_name}`, `In ${L(product, 'category_name')}`) : undefined}
                to={product.category_id ? `/products?category_id=${product.category_id}` : '/products'} />
              <ProductGrid products={similar} loading={false} />
            </section>
          )}

          <div className="mt-8"><RfqBanner title={tr('Besoin d\'une grande quantité ?', 'Need a large quantity?')} initialProduct={name} /></div>
        </div>

        {/* Fenêtres : contact, demande de prix de livraison, demande de devis */}
        <Dialog open={contactDialogOpen} onOpenChange={setContactDialogOpen}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t('product.contact.title')}</DialogTitle>
              <DialogDescription>{t('product.contact.desc')} {supplierName}</DialogDescription>
            </DialogHeader>
            <div className="space-y-4 pt-4">
              <Textarea value={contactMessage} onChange={(e) => setContactMessage(e.target.value)}
                placeholder={t('product.contact.ph')} rows={4} data-testid="contact-message-input" />
              <Button className="w-full bg-accent hover:bg-accent-hover" onClick={handleSendMessage} data-testid="send-contact-message">
                {t('common.send')}
              </Button>
            </div>
          </DialogContent>
        </Dialog>

        <Dialog open={deliveryOpen} onOpenChange={setDeliveryOpen}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>{t('delivery.askPrice')}</DialogTitle>
              <DialogDescription>{t('delivery.feeBySupplier')}</DialogDescription>
            </DialogHeader>
            <div className="space-y-4 pt-4">
              <Textarea ref={deliveryMsgRef}
                defaultValue={t('delivery.askMsg').replace('{location}', user?.city || '...').replace('{qty}', '...')} rows={4} />
              <Button className="w-full bg-accent hover:bg-accent-hover" onClick={async () => {
                if (!isAuthenticated) { navigate('/login'); return; }
                const msg = deliveryMsgRef.current?.value;
                try {
                  await messagesAPI.send({ receiver_id: product.supplier_id, content: msg, product_id: product.id });
                  toast.success(t('common.sent'));
                  setDeliveryOpen(false);
                } catch (e) { toast.error(e.response?.data?.detail || t('common.error')); }
              }}>{t('common.send')}</Button>
            </div>
          </DialogContent>
        </Dialog>

        <Dialog open={rfqDialogOpen} onOpenChange={setRfqDialogOpen}>
          <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
            <DialogHeader>
              <DialogTitle>{t('rfq.new')} — {name}</DialogTitle>
              <DialogDescription>{t('product.rfq.desc')}</DialogDescription>
            </DialogHeader>
            <div className="space-y-5 py-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <Label>{t('rfq.quantity')} *</Label>
                  <Input type="number" min={product.min_order_quantity || 1}
                    value={rfqData.quantity} onChange={(e) => setRfqData({ ...rfqData, quantity: e.target.value })}
                    placeholder={`Min. ${product.min_order_quantity}`} />
                </div>
                <div>
                  <Label>{t('rfq.targetPrice')}</Label>
                  <Input type="number" value={rfqData.target_price}
                    onChange={(e) => setRfqData({ ...rfqData, target_price: e.target.value })} />
                </div>
              </div>
              <div>
                <Label>{t('rfq.location')} *</Label>
                <Input value={rfqData.delivery_location}
                  onChange={(e) => setRfqData({ ...rfqData, delivery_location: e.target.value })}
                  placeholder={t('product.location.ph')} />
              </div>
              <div>
                <Label>{t('rfq.deadline')}</Label>
                <Input type="date" value={rfqData.delivery_deadline}
                  onChange={(e) => setRfqData({ ...rfqData, delivery_deadline: e.target.value })} />
              </div>
              <div>
                <Label>{t('rfq.specs')}</Label>
                <Textarea value={rfqData.specifications}
                  onChange={(e) => setRfqData({ ...rfqData, specifications: e.target.value })} rows={3} />
              </div>
              <div>
                <Label>{t('rfq.notes')}</Label>
                <Textarea value={rfqData.notes}
                  onChange={(e) => setRfqData({ ...rfqData, notes: e.target.value })} rows={2} />
              </div>
              <Button onClick={handleSubmitRFQ} className="w-full bg-accent hover:bg-accent-hover" size="lg">
                {t('rfq.submit')}
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </PageShell>
    </Layout>
  );
};

export default ProductDetailPage;
