import React, { useState, useEffect, useMemo } from 'react';
import { useLocale } from '../context/LocaleContext';
import { Link, useParams } from 'react-router-dom';
import { ArrowRight, ArrowLeft, BookOpen, Clock, Eye, User } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { blogAPI } from '../lib/api';
import { formatDate } from '../lib/utils';
import { useTr } from '../lib/tr';
import { coverSrc } from '../components/admin/shared';
import { PageShell, PageBanner, Panel, Crumbs, QuickRfq, RfqBanner, SectionTitle } from '../components/design';

/** Rendu Markdown minimal (titres, listes, gras) en éléments React, sans HTML injecté. */
const inline = (text) => text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
  part.startsWith('**') && part.endsWith('**') && part.length > 4
    ? <strong key={i} className="font-semibold text-slate-900">{part.slice(2, -2)}</strong> : part);

function Prose({ text = '' }) {
  const blocks = [];
  let list = null;
  text.replace(/\r\n/g, '\n').split('\n').forEach((raw) => {
    const line = raw.trim();
    const item = line.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (item) {
      if (!list) { list = { type: /^\d/.test(line) ? 'ol' : 'ul', items: [] }; blocks.push(list); }
      list.items.push(item[1]);
      return;
    }
    list = null;
    if (!line) return;
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) blocks.push({ type: h[1].length <= 2 ? 'h2' : 'h3', text: h[2] });
    else blocks.push({ type: 'p', text: line });
  });
  return (
    <div className="space-y-4 text-[17px] leading-relaxed text-slate-700">
      {blocks.map((b, i) => {
        if (b.type === 'h2') return <h2 key={i} className="font-heading font-bold text-xl sm:text-2xl text-slate-900 pt-3">{inline(b.text)}</h2>;
        if (b.type === 'h3') return <h3 key={i} className="font-heading font-bold text-lg text-slate-900 pt-2">{inline(b.text)}</h3>;
        if (b.type === 'ul' || b.type === 'ol') {
          const Tag = b.type;
          return <Tag key={i} className={`${b.type === 'ol' ? 'list-decimal' : 'list-disc'} pl-6 space-y-1.5 marker:text-accent`}>{b.items.map((it, j) => <li key={j}>{inline(it)}</li>)}</Tag>;
        }
        return <p key={i}>{inline(b.text)}</p>;
      })}
    </div>
  );
}

/** Vignette d'article (liste, encart « À lire aussi »). */
function PostCard({ post }) {
  const { t } = useLocale();
  return (
    <Link to={`/blog/${post.id}`} className="group bg-white border border-slate-200 rounded-xl overflow-hidden hover:border-accent/50 hover:shadow-[0_12px_32px_-16px_rgba(3,65,104,0.35)] transition-all flex flex-col">
      <div className="aspect-video bg-slate-100 overflow-hidden">
        {coverSrc(post)
          ? <img src={coverSrc(post)} alt={post.title} loading="lazy" className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500" />
          : <div className="w-full h-full flex items-center justify-center"><BookOpen className="w-10 h-10 text-slate-300" /></div>}
      </div>
      <div className="p-4 flex flex-col flex-1">
        {post.category && <span className="text-[11px] font-bold text-accent uppercase tracking-wider">{post.category}</span>}
        <h3 className="font-heading font-bold text-slate-900 mt-1 line-clamp-2 group-hover:text-accent transition-colors">{post.title}</h3>
        {post.excerpt && <p className="text-sm text-slate-500 line-clamp-2 mt-1.5">{post.excerpt}</p>}
        <div className="mt-auto pt-3 flex items-center gap-3 text-xs text-slate-400">
          <span className="flex items-center gap-1"><Clock className="w-3.5 h-3.5" />{formatDate(post.created_at)}</span>
          <span className="flex items-center gap-1"><Eye className="w-3.5 h-3.5" />{post.views || 0} {t('blog.views')}</span>
        </div>
      </div>
    </Link>
  );
}

const BlogDetail = ({ postId }) => {
  const tr = useTr();
  const [post, setPost] = useState(null);
  const [loading, setLoading] = useState(true);
  const [others, setOthers] = useState([]);

  useEffect(() => {
    setLoading(true);
    blogAPI.getById(postId)
      .then((res) => {
        setPost(res.data);
        if (res.data?.title) document.title = `${res.data.title} | AfriSupply`;
        // Vue comptée côté serveur (un lecteur distinct par 24 h) ; le compteur affiché suit
        blogAPI.recordView(postId)
          .then((v) => setPost((p) => (p ? { ...p, views: v.data?.views ?? p.views } : p)))
          .catch(() => {});
      })
      .catch(console.error)
      .finally(() => setLoading(false));
    blogAPI.getAll({ limit: 5 })
      .then((r) => setOthers((r.data?.posts || []).filter((p) => p.id !== postId).slice(0, 4)))
      .catch(() => setOthers([]));
    return () => { document.title = 'AfriSupply — Marketplace B2B Industrielle'; };
  }, [postId]);

  if (loading) {
    return (
      <PageShell>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 animate-pulse grid lg:grid-cols-[1fr_20rem] gap-6">
          <div className="bg-white rounded-xl border border-slate-200 p-6 space-y-4">
            <div className="h-6 bg-slate-200 rounded w-1/4" />
            <div className="h-10 bg-slate-200 rounded w-3/4" />
            <div className="aspect-video bg-slate-200 rounded-xl" />
            <div className="space-y-2">{[...Array(6)].map((_, i) => <div key={i} className="h-4 bg-slate-200 rounded" />)}</div>
          </div>
          <div className="hidden lg:block h-80 bg-white rounded-xl border border-slate-200" />
        </div>
      </PageShell>
    );
  }

  if (!post) {
    return (
      <PageShell>
        <div className="max-w-3xl mx-auto px-4 py-12">
          <Panel className="text-center py-14 px-6">
            <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><BookOpen size={22} /></span>
            <p className="font-heading font-bold text-lg text-slate-900">{tr('Article introuvable', 'Article not found')}</p>
            <Link to="/blog" className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-slate-900 hover:bg-primary text-white px-5 h-10 text-sm font-semibold">
              <ArrowLeft size={16} /> {tr('Retour aux actualités', 'Back to news')}
            </Link>
          </Panel>
        </div>
      </PageShell>
    );
  }

  return (
    <PageShell>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-5">
        <Crumbs items={[[tr('Accueil', 'Home'), '/'], [tr('Actualités', 'News'), '/blog'], [post.title]]} />
      </div>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 mt-4 grid lg:grid-cols-[1fr_20rem] gap-6 items-start">
        <Panel as="article" className="overflow-hidden min-w-0">
          {coverSrc(post) && (
            <div className="aspect-[21/9] bg-slate-100">
              <img src={coverSrc(post)} alt={post.title} className="w-full h-full object-cover" />
            </div>
          )}
          <div className="p-5 sm:p-8 lg:px-12">
            {post.category && (
              <span className="inline-block px-3 py-1 bg-accent/10 text-accent text-xs font-bold rounded-full mb-3">{post.category}</span>
            )}
            <h1 className="font-heading font-black text-2xl sm:text-3xl lg:text-4xl text-slate-900 leading-tight">{post.title}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-500 pb-5 border-b border-slate-100">
              {post.author_name && <span className="flex items-center gap-1 font-medium text-slate-700"><User className="w-4 h-4" />{post.author_name}</span>}
              <span className="flex items-center gap-1"><Clock className="w-4 h-4" />{formatDate(post.created_at)}</span>
              <span className="flex items-center gap-1"><Eye className="w-4 h-4" />{post.views || 0} {(post.views || 0) > 1 ? tr('vues', 'views') : tr('vue', 'view')}</span>
            </div>
            <div className="mt-6 max-w-3xl">
              <Prose text={post.content} />
            </div>
            {post.tags?.length > 0 && (
              <div className="flex flex-wrap gap-2 mt-8 pt-5 border-t border-slate-100">
                {post.tags.map((tag) => (
                  <span key={tag} className="px-3 py-1 bg-slate-100 text-slate-600 text-sm rounded-full">#{tag}</span>
                ))}
              </div>
            )}
            <Link to="/blog" className="mt-8 inline-flex items-center gap-1.5 rounded-full border border-slate-300 hover:border-slate-900 text-sm font-semibold text-slate-800 px-5 h-10">
              <ArrowLeft size={16} /> {tr('Toutes les actualités', 'All news')}
            </Link>
          </div>
        </Panel>

        <aside className="space-y-4 lg:sticky lg:top-[128px]">
          <Panel className="p-5">
            <p className="font-bold text-slate-900">{tr('Un besoin d’achat ?', 'Need to buy?')}</p>
            <p className="text-sm text-slate-500 mt-1 mb-3">{tr('Recevez des offres de fournisseurs vérifiés.', 'Get offers from verified suppliers.')}</p>
            <QuickRfq compact />
          </Panel>
          {others.length > 0 && (
            <Panel className="p-5">
              <p className="font-bold text-slate-900 mb-3">{tr('À lire aussi', 'Read next')}</p>
              <ul className="space-y-3">
                {others.map((p) => (
                  <li key={p.id}>
                    <Link to={`/blog/${p.id}`} className="group flex gap-3">
                      <span className="w-16 h-16 shrink-0 rounded-lg overflow-hidden bg-slate-100">
                        {coverSrc(p) && <img src={coverSrc(p)} alt="" loading="lazy" className="w-full h-full object-cover" />}
                      </span>
                      <span className="min-w-0">
                        <span className="block text-sm font-semibold text-slate-800 line-clamp-2 group-hover:text-accent">{p.title}</span>
                        <span className="block text-xs text-slate-400 mt-0.5">{formatDate(p.created_at)}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Panel>
          )}
        </aside>
      </div>
    </PageShell>
  );
};

const BlogList = () => {
  const { t } = useLocale();
  const tr = useTr();
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [cat, setCat] = useState('');

  useEffect(() => {
    blogAPI.getAll({ limit: 20 })
      .then((res) => setPosts(res.data?.posts || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  const cats = useMemo(() => {
    const m = new Map();
    posts.forEach((p) => p.category && m.set(p.category, (m.get(p.category) || 0) + 1));
    return [...m.entries()];
  }, [posts]);
  const shown = posts.filter((p) => !cat || p.category === cat);
  const [featured, ...rest] = shown;
  const chip = (on) => `shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm transition-colors ${on ? 'bg-slate-900 border-slate-900 text-white' : 'bg-white border-slate-200 text-slate-700 hover:border-accent hover:text-accent'}`;

  return (
    <PageShell>
      <PageBanner
        crumbs={[[tr('Accueil', 'Home'), '/'], [tr('Actualités', 'News')]]}
        title={t('blog.title')}
        sub={t('blog.subtitle')}
      >
        {cats.length > 1 && (
          <div className="mt-4 -mx-4 px-4 sm:mx-0 sm:px-0 flex gap-2 overflow-x-auto no-scrollbar">
            <button type="button" onClick={() => setCat('')} className={chip(!cat)}>{tr('Tous les articles', 'All articles')}</button>
            {cats.map(([c, n]) => (
              <button key={c} type="button" onClick={() => setCat(c)} className={chip(cat === c)}>{c} <span className={cat === c ? 'text-white/60' : 'text-slate-400'}>{n}</span></button>
            ))}
          </div>
        )}
      </PageBanner>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        {loading ? (
          <div className="mt-4 grid md:grid-cols-3 gap-4">
            {[...Array(6)].map((_, i) => (
              <div key={i} className="bg-white rounded-xl border border-slate-200 overflow-hidden animate-pulse">
                <div className="aspect-video bg-slate-200" />
                <div className="p-4 space-y-2"><div className="h-3 bg-slate-200 rounded w-1/3" /><div className="h-5 bg-slate-200 rounded w-3/4" /></div>
              </div>
            ))}
          </div>
        ) : posts.length === 0 ? (
          <Panel className="mt-4 text-center py-14 px-6">
            <span className="mx-auto mb-3 w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center"><BookOpen size={22} /></span>
            <p className="text-slate-500">{t('blog.none')}</p>
          </Panel>
        ) : (
          <>
            {featured && (
              <Link to={`/blog/${featured.id}`} className="mt-4 group grid md:grid-cols-[3fr_2fr] bg-white border border-slate-200 rounded-xl overflow-hidden hover:border-accent/50 hover:shadow-[0_12px_32px_-16px_rgba(3,65,104,0.35)] transition-all">
                <div className="aspect-video md:aspect-auto md:min-h-[20rem] bg-slate-100 overflow-hidden">
                  {coverSrc(featured)
                    ? <img src={coverSrc(featured)} alt={featured.title} className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500" />
                    : <div className="w-full h-full flex items-center justify-center"><BookOpen className="w-16 h-16 text-slate-300" /></div>}
                </div>
                <div className="p-6 sm:p-8 flex flex-col justify-center">
                  <span className="text-[11px] font-bold text-accent uppercase tracking-wider">{tr('À la une', 'Featured')}{featured.category ? ` · ${featured.category}` : ''}</span>
                  <h2 className="font-heading font-black text-2xl sm:text-3xl text-slate-900 mt-2 mb-3 group-hover:text-accent transition-colors line-clamp-3">{featured.title}</h2>
                  {featured.excerpt && <p className="text-slate-500 line-clamp-3">{featured.excerpt}</p>}
                  <div className="mt-4 flex items-center gap-4 text-sm text-slate-400">
                    <span className="flex items-center gap-1"><Clock className="w-4 h-4" />{formatDate(featured.created_at)}</span>
                    <span className="flex items-center gap-1"><Eye className="w-4 h-4" />{featured.views || 0} {t('blog.views')}</span>
                  </div>
                  <span className="mt-6 inline-flex w-fit items-center gap-1.5 rounded-full bg-slate-900 group-hover:bg-primary text-white px-5 h-10 text-sm font-semibold transition-colors">
                    {t('blog.read')} <ArrowRight className="w-4 h-4" />
                  </span>
                </div>
              </Link>
            )}
            {rest.length > 0 && (
              <div className="mt-8">
                <SectionTitle title={tr('Derniers articles', 'Latest articles')} />
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
                  {rest.map((post) => <PostCard key={post.id} post={post} />)}
                </div>
              </div>
            )}
          </>
        )}
        <div className="mt-8"><RfqBanner /></div>
      </div>
    </PageShell>
  );
};

const BlogPage = () => {
  const { id } = useParams();
  return (
    <Layout>
      {id ? <BlogDetail postId={id} /> : <BlogList />}
    </Layout>
  );
};

export default BlogPage;
