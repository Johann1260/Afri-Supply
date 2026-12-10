import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { Funnel, SortAscending, MagnifyingGlass, ArrowDown, X, Check, Lightning, CircleNotch, SquaresFour } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { ProductGrid } from '../components/products';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { Slider } from '../components/ui/slider';
import { productsAPI, categoriesAPI, deliveryAPI, extrasAPI } from '../lib/api';
import { useDeliveryCity } from '../lib/deliveryCity';
import { formatPrice } from '../lib/utils';
import { useLocale } from '../context/LocaleContext';
import { toast } from 'sonner';
import { categoryIcon } from '../lib/categoryIcons';
import { PageShell, PageBanner, Panel, RfqBanner } from '../components/design';
import { useLoc } from '../lib/tr';

const ITEMS_PER_PAGE = 24; // plus grand batch pour le load-more

const ProductsPage = () => {
  const { tr, L, locale: uiLocale } = useLoc();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const { t } = useLocale();

  const [products, setProducts]     = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading]       = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [totalCount, setTotalCount] = useState(0);
  const [hasMore, setHasMore]       = useState(false);
  const [afterCursor, setAfterCursor] = useState(null); // ISO datetime du dernier produit reçu
  const [showFilters, setShowFilters] = useState(false);

  const [search, setSearch] = useState(searchParams.get('search') || '');
  const [debouncedSearch, setDebouncedSearch] = useState(search);
  const debounceTimer = useRef(null);
  const [categoryId, setCategoryId] = useState(searchParams.get('category_id') || '');
  const [priceRange, setPriceRange] = useState([0, 10000000]);
  const [committedPrice, setCommittedPrice] = useState([0, 10000000]);
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState('desc');
  const promoOnly = searchParams.get('promo') === '1';
  const [city, setCity] = useDeliveryCity();
  const [cities, setCities] = useState([]);
  const [deliverableOnly, setDeliverableOnly] = useState(false);
  // Filtres techniques (B1.3) : norme et attribut de fiche (ex. Nuance = S275)
  const [norm, setNorm] = useState(searchParams.get('norm') || '');
  const [specKey, setSpecKey] = useState('');
  const [specValue, setSpecValue] = useState('');
  const [tech, setTech] = useState({ norm: searchParams.get('norm') || '', spec_key: '', spec_value: '' });
  const [catAttributes, setCatAttributes] = useState([]);
  useEffect(() => {
    if (!categoryId) { setCatAttributes([]); return; }
    extrasAPI.categoryAttributes(categoryId).then((r) => setCatAttributes(r.data?.attributes || [])).catch(() => setCatAttributes([]));
  }, [categoryId]);
  const applyTech = (e) => { e?.preventDefault(); setTech({ norm: norm.trim(), spec_key: specKey.trim(), spec_value: specValue.trim() }); };
  useEffect(() => { deliveryAPI.cities().then((r) => setCities(r.data?.cities || [])).catch(() => {}); }, []);
  // Le tri « prix livré » n'a de sens qu'avec une ville
  useEffect(() => { if (!city && sortBy === 'delivered_price') { setSortBy('created_at'); setSortOrder('desc'); } }, [city, sortBy]);
  const togglePromo = () => { const sp = new URLSearchParams(searchParams); if (promoOnly) sp.delete('promo'); else sp.set('promo', '1'); setSearchParams(sp); };

  // Cursor mode actif quand sort par date (défaut) et pas de recherche texte
  const useCursor = sortBy === 'created_at' && !debouncedSearch;

  const isRfqMode = searchParams.get('rfq') === 'true';
  const [selectedForRfq, setSelectedForRfq] = useState([]);

  useEffect(() => {
    clearTimeout(debounceTimer.current);
    debounceTimer.current = setTimeout(() => { setDebouncedSearch(search); }, 400);
    return () => clearTimeout(debounceTimer.current);
  }, [search]);

  useEffect(() => {
    categoriesAPI.getAll().then((r) => setCategories(r.data || [])).catch(() => {});
  }, []);

  // Fetch initial / reset (quand les filtres changent)
  const fetchProducts = useCallback(async () => {
    setLoading(true);
    setAfterCursor(null);
    try {
      const base = {
        search: debouncedSearch || undefined,
        category_id: categoryId || undefined,
        min_price: committedPrice[0] > 0 ? committedPrice[0] : undefined,
        max_price: committedPrice[1] < 10000000 ? committedPrice[1] : undefined,
        sort_by: sortBy, sort_order: sortOrder,
        promo_only: promoOnly || undefined,
        city: city || undefined,
        deliverable_only: (city && deliverableOnly) || undefined,
        norm: tech.norm || undefined,
        spec_key: (tech.spec_key && tech.spec_value) ? tech.spec_key : undefined,
        spec_value: (tech.spec_key && tech.spec_value) ? tech.spec_value : undefined,
        limit: ITEMS_PER_PAGE,
      };
      const [pageRes, countRes] = await Promise.all([
        productsAPI.getAll(base),
        productsAPI.getCount({
          search: base.search, category_id: base.category_id,
          min_price: base.min_price, max_price: base.max_price,
          promo_only: base.promo_only, city: base.city, deliverable_only: base.deliverable_only,
          norm: base.norm, spec_key: base.spec_key, spec_value: base.spec_value,
        }),
      ]);
      const fetched = pageRes.data || [];
      setProducts(fetched);
      setTotalCount(countRes.data?.count ?? 0);
      setHasMore(fetched.length === ITEMS_PER_PAGE);
      // Stocker le curseur = created_at du dernier élément
      if (fetched.length > 0 && useCursor) {
        setAfterCursor(fetched[fetched.length - 1].created_at);
      }
    } catch { setProducts([]); setTotalCount(0); setHasMore(false); }
    finally { setLoading(false); }
  }, [debouncedSearch, categoryId, committedPrice, sortBy, sortOrder, useCursor, promoOnly, city, deliverableOnly, tech]);

  useEffect(() => { fetchProducts(); }, [fetchProducts]);

  // Load More — cursor si possible, sinon skip
  const loadMore = useCallback(async () => {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    try {
      const params = {
        search: debouncedSearch || undefined,
        category_id: categoryId || undefined,
        min_price: committedPrice[0] > 0 ? committedPrice[0] : undefined,
        max_price: committedPrice[1] < 10000000 ? committedPrice[1] : undefined,
        sort_by: sortBy, sort_order: sortOrder,
        promo_only: promoOnly || undefined,
        city: city || undefined,
        deliverable_only: (city && deliverableOnly) || undefined,
        norm: tech.norm || undefined,
        spec_key: (tech.spec_key && tech.spec_value) ? tech.spec_key : undefined,
        spec_value: (tech.spec_key && tech.spec_value) ? tech.spec_value : undefined,
        limit: ITEMS_PER_PAGE,
        ...(useCursor && afterCursor
          ? { after_cursor: afterCursor }
          : { skip: products.length }),
      };
      const res = await productsAPI.getAll(params);
      const fetched = res.data || [];
      setProducts((prev) => [...prev, ...fetched]);
      setHasMore(fetched.length === ITEMS_PER_PAGE);
      if (fetched.length > 0 && useCursor) {
        setAfterCursor(fetched[fetched.length - 1].created_at);
      }
    } catch { toast.error(t('common.error')); }
    finally { setLoadingMore(false); }
  }, [loadingMore, hasMore, debouncedSearch, categoryId, committedPrice, sortBy, sortOrder, useCursor, afterCursor, products.length, promoOnly, city, deliverableOnly, tech]);

  const handleSearch = (e) => {
    e.preventDefault();
    clearTimeout(debounceTimer.current);
    setDebouncedSearch(search);
   
    setSearchParams((p) => { search ? p.set('search', search) : p.delete('search'); return p; });
  };

  const clearFilters = () => {
    setSearch(''); setDebouncedSearch(''); setCategoryId('');
    setPriceRange([0, 10000000]); setCommittedPrice([0, 10000000]);
    setSortBy('created_at'); setSortOrder('desc');
    setNorm(''); setSpecKey(''); setSpecValue(''); setTech({ norm: '', spec_key: '', spec_value: '' });
    setAfterCursor(null); setSearchParams({});
  };

  const handleFinishRfqSelection = () => {
    if (selectedForRfq.length === 0) { toast.error(t('product.selectAtLeastOne')); return; }
    navigate('/rfq', { state: { selectedProducts: selectedForRfq } });
  };

  // Les liens de l'en-tête (catégories, recherche) changent l'adresse sans recharger la page : on suit l'adresse.
  const urlCategory = searchParams.get('category_id') || '';
  const urlSearch = searchParams.get('search') || '';
  useEffect(() => { setCategoryId(urlCategory); }, [urlCategory]);
  useEffect(() => { setSearch(urlSearch); setDebouncedSearch(urlSearch); }, [urlSearch]);
  const chooseCategory = (id) => {
    setSearchParams((p) => { const sp = new URLSearchParams(p); id ? sp.set('category_id', id) : sp.delete('category_id'); return sp; });
    setShowFilters(false);
  };
  const clearSearch = () => { setSearch(''); setDebouncedSearch(''); setSearchParams((p) => { const sp = new URLSearchParams(p); sp.delete('search'); return sp; }); };

  const activeFiltersCount = [search, categoryId, committedPrice[0] > 0 || committedPrice[1] < 10000000, tech.norm, tech.spec_key && tech.spec_value].filter(Boolean).length;
  const currentCategoryName = (() => { const c = categories.find((x) => x.id === categoryId); return c ? L(c) : undefined; })();
  const title = debouncedSearch ? tr(`Résultats pour « ${debouncedSearch} »`, `Results for “${debouncedSearch}”`) : (currentCategoryName || t('products.title'));

  // Filtres actifs, retirables d'un clic
  const chips = [
    debouncedSearch && [`« ${debouncedSearch} »`, clearSearch],
    currentCategoryName && [currentCategoryName, () => chooseCategory('')],
    (committedPrice[0] > 0 || committedPrice[1] < 10000000) && [`${formatPrice(committedPrice[0])} – ${formatPrice(committedPrice[1])}`, () => { setPriceRange([0, 10000000]); setCommittedPrice([0, 10000000]); }],
    tech.norm && [`Norme ${tech.norm}`, () => { setNorm(''); setTech((x) => ({ ...x, norm: '' })); }],
    tech.spec_key && tech.spec_value && [`${tech.spec_key} = ${tech.spec_value}`, () => { setSpecKey(''); setSpecValue(''); setTech((x) => ({ ...x, spec_key: '', spec_value: '' })); }],
    promoOnly && [tr('En promotion', 'On sale'), togglePromo],
    city && deliverableOnly && [tr(`Livre à ${city}`, `Delivers to ${city}`), () => setDeliverableOnly(false)],
  ].filter(Boolean);

  const label = 'text-[13px] font-bold text-slate-900 mb-2 block';
  const section = 'py-4 border-t border-slate-100 first:border-t-0 first:pt-0';

  return (
    <Layout>
      <PageShell>
        <PageBanner
          crumbs={[[tr('Accueil', 'Home'), '/'], ...(currentCategoryName || debouncedSearch ? [[tr('Produits', 'Products'), '/products'], [currentCategoryName || tr('Recherche', 'Search')]] : [[tr('Produits', 'Products')]])]}
          title={title}
          sub={<>{loading ? '…' : totalCount.toLocaleString(uiLocale === 'en' ? 'en-US' : 'fr-FR')} {t('products.count')} · {tr('fournisseurs vérifiés du Cameroun', 'verified suppliers in Cameroon')}</>}
        >
          {categories.length > 0 && (
            <div className="mt-4 -mx-4 px-4 sm:mx-0 sm:px-0 flex gap-2 overflow-x-auto no-scrollbar" role="list" aria-label={tr('Catégories', 'Categories')}>
              {[{ id: '', name: tr('Toutes les catégories', 'All categories') }, ...categories].map((c) => {
                const on = (categoryId || '') === c.id;
                const Icon = c.id ? categoryIcon(c.icon) : SquaresFour;
                return (
                  <button key={c.id || 'all'} type="button" role="listitem" onClick={() => chooseCategory(c.id)}
                    className={`shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm transition-colors ${
                      on ? 'bg-slate-900 border-slate-900 text-white' : 'bg-white border-slate-200 text-slate-700 hover:border-accent hover:text-accent'}`}>
                    <Icon size={16} weight={on ? 'fill' : 'duotone'} />{L(c)}
                  </button>
                );
              })}
            </div>
          )}
        </PageBanner>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 mt-4 grid gap-4 lg:grid-cols-[16rem_minmax(0,1fr)]">
          {/* Filtres : colonne collante sur grand écran, panneau latéral sur mobile */}
          <aside className={showFilters ? 'fixed inset-0 z-[60] flex lg:static lg:z-auto lg:block' : 'hidden lg:block'}>
            {showFilters && <button type="button" aria-label={tr('Fermer les filtres', 'Close filters')} onClick={() => setShowFilters(false)} className="lg:hidden absolute inset-0 bg-slate-900/40" />}
            <div className="relative w-[86%] max-w-sm h-full overflow-y-auto bg-white p-5 lg:w-auto lg:max-w-none lg:h-auto lg:overflow-visible lg:rounded-xl lg:border lg:border-slate-200 lg:sticky lg:top-[128px]">
              <div className="flex items-center justify-between mb-4">
                <h2 className="font-heading font-bold text-base flex items-center gap-2"><Funnel size={18} />{t('common.filters')}</h2>
                <div className="flex items-center gap-3">
                  {activeFiltersCount > 0 && (
                    <button onClick={clearFilters} className="text-xs font-medium text-accent hover:underline">{t('products.filter.clear')}</button>
                  )}
                  <button type="button" onClick={() => setShowFilters(false)} className="lg:hidden p-1 text-slate-500" aria-label={tr('Fermer', 'Close')}><X size={18} /></button>
                </div>
              </div>

              <div className={section}>
                <label className={label}>{t('common.search')}</label>
                <form onSubmit={handleSearch} className="relative">
                  <Input placeholder={t('products.filter.search')} value={search} onChange={(e) => setSearch(e.target.value)} className="pr-10 rounded-full" />
                  <button type="submit" aria-label={t('common.search')} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-accent">
                    <MagnifyingGlass className="w-4 h-4" />
                  </button>
                </form>
              </div>

              <div className={section}>
                <span className={label}>{t('products.filter.category')}</span>
                <ul className="max-h-64 overflow-y-auto -mx-2 pr-1">
                  {[{ id: '', name: t('products.filter.all') }, ...categories].map((c) => {
                    const on = (categoryId || '') === c.id;
                    return (
                      <li key={c.id || 'all'}>
                        <button type="button" onClick={() => chooseCategory(c.id)}
                          className={`w-full text-left flex items-center justify-between gap-2 rounded-md px-2 py-1.5 text-sm ${on ? 'bg-accent/10 text-accent font-semibold' : 'text-slate-700 hover:bg-slate-50 hover:text-accent'}`}>
                          <span className="truncate">{L(c)}</span>{on && <Check size={14} weight="bold" />}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>

              <div className={section}>
                <label className={label}>{tr('Livrer à', 'Deliver to')}</label>
                <Select value={city || 'none'} onValueChange={(v) => setCity(v === 'none' ? '' : v)}>
                  <SelectTrigger data-testid="delivery-city"><SelectValue placeholder={tr('Choisir une ville', 'Choose a city')} /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">{tr('Toutes villes (prix départ)', 'All cities (ex-works price)')}</SelectItem>
                    {(cities.includes(city) || !city ? cities : [city, ...cities]).map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
                  </SelectContent>
                </Select>
                {city && (
                  <label className="flex items-center gap-2 text-sm text-slate-700 mt-2 cursor-pointer">
                    <input type="checkbox" className="accent-[#FF6A00]" checked={deliverableOnly} onChange={(e) => setDeliverableOnly(e.target.checked)} />
                    Seulement les fournisseurs qui livrent {city}
                  </label>
                )}
              </div>

              <div className={section}>
                <label className={label}>{t('products.filter.price')}</label>
                <Slider value={priceRange} onValueChange={setPriceRange} onValueCommit={(v) => { setCommittedPrice(v); }} min={0} max={10000000} step={50000} className="my-3" />
                <div className="flex justify-between text-xs text-slate-600">
                  <span>{formatPrice(priceRange[0])}</span><span>{formatPrice(priceRange[1])}</span>
                </div>
              </div>

              <form onSubmit={applyTech} className={`${section} space-y-2`} data-testid="tech-filters">
                <label className={label}>{tr('Caractéristiques techniques', 'Technical specifications')}</label>
                <Input placeholder={tr('Norme (ex. NF EN 10025)', 'Standard (e.g. NF EN 10025)')} value={norm} onChange={(e) => setNorm(e.target.value)} />
                {catAttributes.length > 0 ? (
                  <Select value={specKey || 'none'} onValueChange={(v) => setSpecKey(v === 'none' ? '' : v)}>
                    <SelectTrigger><SelectValue placeholder={tr('Attribut', 'Attribute')} /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">{tr('Attribut…', 'Attribute…')}</SelectItem>
                      {catAttributes.map((a) => <SelectItem key={a} value={a}>{a}</SelectItem>)}
                    </SelectContent>
                  </Select>
                ) : (
                  <Input placeholder={tr('Attribut (ex. Nuance)', 'Attribute (e.g. Grade)')} value={specKey} onChange={(e) => setSpecKey(e.target.value)} />
                )}
                <Input placeholder={tr('Valeur (ex. S275)', 'Value (e.g. S275)')} value={specValue} onChange={(e) => setSpecValue(e.target.value)} />
                <button type="submit" className="w-full h-9 rounded-full border border-slate-300 hover:border-slate-900 text-sm font-semibold text-slate-800 transition-colors">{tr('Appliquer', 'Apply')}</button>
              </form>

              <div className={section}>
                <label className="flex items-center gap-2 text-sm font-medium text-slate-700 cursor-pointer">
                  <input type="checkbox" className="accent-[#FF6A00]" checked={promoOnly} onChange={togglePromo} data-testid="promo-only" />
                  En promotion uniquement
                </label>
              </div>

              <button type="button" className="w-full lg:hidden mt-2 h-11 rounded-full bg-accent hover:bg-accent-hover text-white font-semibold text-sm" onClick={() => setShowFilters(false)}>
                {t('products.filter.apply')}{!loading ? ` · ${totalCount} ${t('products.count')}` : ''}
              </button>
            </div>
          </aside>

          <div className="min-w-0">
            {/* Barre d'outils : filtres actifs, promo, tri */}
            <Panel className="mb-3 px-3 sm:px-4 py-2.5 flex flex-wrap items-center gap-2">
              <button type="button" onClick={() => setShowFilters(true)}
                className="lg:hidden inline-flex items-center gap-1.5 rounded-full border border-slate-300 px-3 h-9 text-sm font-semibold text-slate-800">
                <Funnel size={16} />{t('common.filters')}{activeFiltersCount > 0 && <span className="ml-0.5 min-w-5 h-5 px-1 rounded-full bg-accent text-white text-[11px] flex items-center justify-center">{activeFiltersCount}</span>}
              </button>
              <div className="flex-1 min-w-0 flex flex-wrap items-center gap-1.5">
                {chips.length === 0 ? (
                  <span className="hidden sm:inline text-sm text-slate-500">{loading ? tr('Chargement…', 'Loading…') : `${totalCount.toLocaleString('fr-FR')} ${t('products.count')}`}</span>
                ) : chips.map(([text, remove]) => (
                  <span key={text} className="inline-flex items-center gap-1 rounded-full bg-accent/10 text-accent text-xs font-medium pl-2.5 pr-1 py-1">
                    {text}
                    <button type="button" onClick={remove} aria-label={`Retirer ${text}`} className="w-4 h-4 rounded-full hover:bg-accent/20 flex items-center justify-center"><X size={10} weight="bold" /></button>
                  </span>
                ))}
              </div>
              <button type="button" onClick={togglePromo}
                className={`hidden sm:inline-flex items-center gap-1.5 rounded-full border px-3 h-9 text-sm font-medium transition-colors ${promoOnly ? 'bg-accent border-accent text-white' : 'border-slate-300 text-slate-700 hover:border-accent hover:text-accent'}`}>
                <Lightning size={15} weight="fill" /> Promotions
              </button>
              <Select value={`${sortBy}-${sortOrder}`} onValueChange={(val) => {
                const [by, order] = val.split('-'); setSortBy(by); setSortOrder(order);
              }}>
                <SelectTrigger className="w-auto min-w-[150px] h-9 rounded-full text-sm">
                  <SortAscending className="w-4 h-4 mr-1.5 shrink-0" />
                  <SelectValue placeholder={t('common.sort')} />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="created_at-desc">{t('products.sort.recent')}</SelectItem>
                  <SelectItem value="price-asc">{t('products.sort.priceAsc')}</SelectItem>
                  <SelectItem value="price-desc">{t('products.sort.priceDesc')}</SelectItem>
                  <SelectItem value="rating-desc">{tr('Mieux notés', 'Top rated')}</SelectItem>
                  <SelectItem value="lead_time_days-asc">{tr('Délai le plus court', 'Shortest lead time')}</SelectItem>
                  {city && <SelectItem value="delivered_price-asc">{tr(`Prix livré à ${city}`, `Delivered price to ${city}`)}</SelectItem>}
                </SelectContent>
              </Select>
            </Panel>

            <ProductGrid products={products} loading={loading} cols="grid-cols-2 sm:grid-cols-3 xl:grid-cols-4" skeletons={12}
              empty={(
                <Panel className="text-center py-12 px-6">
                  <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><MagnifyingGlass size={22} /></span>
                  <p className="font-heading font-bold text-lg text-slate-900">{tr('Aucun produit ne correspond', 'No matching product')}</p>
                  <p className="text-sm text-slate-500 mt-1">{tr('Retirez un filtre, ou demandez un devis : les fournisseurs vous proposent leurs offres.', 'Remove a filter, or request a quote: suppliers will send you offers.')}</p>
                  {activeFiltersCount > 0 && <button type="button" onClick={clearFilters} className="mt-4 inline-flex items-center rounded-full border border-slate-300 hover:border-slate-900 px-5 h-10 text-sm font-semibold">{t('products.filter.clear')}</button>}
                </Panel>
              )} />

            {/* Voir plus : par curseur quand on trie par date, sinon par décalage */}
            {!loading && products.length > 0 && (
              <div className="mt-6 flex flex-col items-center gap-2">
                {hasMore ? (
                  <button type="button" onClick={loadMore} disabled={loadingMore}
                    className="inline-flex items-center gap-2 rounded-full bg-slate-900 hover:bg-primary text-white px-6 py-2.5 text-sm font-semibold transition-colors disabled:opacity-70">
                    {loadingMore ? <CircleNotch size={16} className="animate-spin" /> : <ArrowDown size={16} />}
                    {loadingMore ? tr('Chargement…', 'Loading…') : tr('Voir plus de produits', 'See more products')}
                  </button>
                ) : null}
                <p className="text-xs text-slate-500">
                  {hasMore ? tr(`${products.length} sur ${totalCount} produits`, `${products.length} of ${totalCount} products`) : tr(`${products.length} produit${products.length !== 1 ? 's' : ''} affiché${products.length !== 1 ? 's' : ''}`, `${products.length} product${products.length !== 1 ? 's' : ''} shown`)}
                </p>
              </div>
            )}

            <div className="mt-8"><RfqBanner initialProduct={debouncedSearch} title={debouncedSearch ? tr(`Pas exactement « ${debouncedSearch} » ?`, `Not quite “${debouncedSearch}”?`) : tr('Vous ne trouvez pas votre produit ?', 'Can’t find your product?')} /></div>
          </div>
        </div>

        {isRfqMode && selectedForRfq.length > 0 && (
          <div className="fixed bottom-6 right-6 bg-white shadow-2xl border border-accent rounded-2xl p-6 z-50 min-w-[320px]">
            <p className="font-medium mb-3">{selectedForRfq.length} produit(s) sélectionné(s)</p>
            <Button onClick={handleFinishRfqSelection} className="w-full bg-accent hover:bg-accent-hover">{tr('Terminer ma demande de devis', 'Finish my quote request')}</Button>
          </div>
        )}
      </PageShell>
    </Layout>
  );
};

export default ProductsPage;
