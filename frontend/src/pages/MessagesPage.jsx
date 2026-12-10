import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, useNavigate, useSearchParams, Link } from 'react-router-dom';
import { PaperPlaneTilt, User, ArrowLeft, WifiHigh, WifiSlash, Paperclip, CheckCircle } from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import api, { messagesAPI, contactAPI, productsAPI, extrasAPI } from '../lib/api';
import { startRealtime, onRealtime } from '../lib/realtime';
import { toast } from 'sonner';
import { useTr, useLoc } from '../lib/tr';

// P4-21: dériver l'URL WebSocket depuis REACT_APP_BACKEND_URL
const WS_BASE = (import.meta.env.VITE_BACKEND_URL ?? (import.meta.env.PROD ? '' : 'http://localhost:8000'))
  .replace(/^https/, 'wss')
  .replace(/^http/, 'ws');

const MAX_RECONNECT = 5;

const MessagesPage = () => {
  const tr = useTr();
  const { L } = useLoc();
  const navigate = useNavigate();
  const { partnerId } = useParams();
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const { t, localizeAnon } = useLocale();
  const [searchParams] = useSearchParams();

  // Premier contact acheteur → fournisseur : la question porte sur un de ses produits
  // (règle serveur : sans commande payée, un acheteur n'ouvre une conversation qu'à propos d'un produit).
  const [aboutProduct, setAboutProduct] = useState(searchParams.get('product') || '');
  const [partnerProducts, setPartnerProducts] = useState([]);
  // B8.1 : fil rattaché à une commande ou une demande de devis (lien depuis la commande / la demande)
  const aboutOrder = searchParams.get('order') || '';
  const aboutRfq = searchParams.get('rfq') || '';
  const report = async (msg) => {
    const reason = window.prompt(tr('Pourquoi signalez-vous ce message ? (propos déplacés, arnaque, tentative de contournement…)', 'Why are you reporting this message? (abuse, scam, attempt to bypass…)'), tr('Propos déplacés', 'Abusive language'));
    if (!reason || reason.trim().length < 2) return;
    try { await extrasAPI.report({ kind: 'message', target_id: msg.id, reason: reason.trim().slice(0, 80) }); toast.success(tr("Merci, l'équipe AfriSupply va examiner ce message.", 'Thank you, the AfriSupply team will review this message.')); }
    catch (err) { toast.error(err?.response?.data?.detail || tr('Signalement impossible', 'Could not report')); }
  };

  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [selectedPartner, setSelectedPartner] = useState(null);
  const [newMessage, setNewMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [partnerLoading, setPartnerLoading] = useState(false);
  const [contactUnlocked, setContactUnlocked] = useState(false);
  const [contactInfo, setContactInfo] = useState(null);

  // P4-21: WebSocket
  const [wsConnected, setWsConnected] = useState(false);
  const wsRef = useRef(null);
  const reconnectTimer = useRef(null);
  const reconnectCount = useRef(0);
  // Garder une ref sur partnerId pour l'utiliser dans les callbacks WS sans stale closure
  const partnerIdRef = useRef(partnerId);
  useEffect(() => { partnerIdRef.current = partnerId; }, [partnerId]);

  const messagesEndRef = useRef(null);

  // ── Message entrant (Supabase Realtime ou WebSocket) ──────────────
  const handleIncomingRef = useRef(() => {});
  handleIncomingRef.current = (data) => {
    // Message entrant : l'ajouter si c'est la conversation active
    const pid = partnerIdRef.current;
    const isActive =
      (data.sender_id === pid && data.receiver_id === user?.id) ||
      (data.sender_id === user?.id && data.receiver_id === pid);

    if (isActive) {
      setMessages((prev) => {
        if (prev.some((m) => m.id === data.id)) return prev;
        return [...prev, data];
      });
    }
    // Toujours mettre à jour la liste des conversations (badge non-lu, last_message)
    setConversations((prev) => {
      const idx = prev.findIndex((c) => c.partner_id === data.sender_id);
      if (idx === -1) return prev; // nouvelle conv — sera chargée au prochain fetchConversations
      const updated = [...prev];
      updated[idx] = {
        ...updated[idx],
        last_message: data.content,
        last_message_time: data.created_at,
        unread_count: isActive ? 0 : (updated[idx].unread_count || 0) + 1,
      };
      return updated;
    });
  };

  // ── WebSocket connection (repli sans Supabase Realtime) ───────────
  const connectWS = useCallback(() => {
    const token = localStorage.getItem('access_token');
    if (!token || !isAuthenticated) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    try {
      const ws = new WebSocket(`${WS_BASE}/ws/messages`);
      wsRef.current = ws;

      ws.onopen = () => {
        const token = localStorage.getItem('access_token') || '';
        ws.send(JSON.stringify({ type: 'auth', token }));
        setWsConnected(true);
        reconnectCount.current = 0;
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          // "sent" = accusé de réception de notre propre message (déjà ajouté de façon optimiste)
          if (data.type === 'sent') return;
          if (data.type === 'error') { toast.error(data.message || t('messages.send.error')); return; }
          if (data.type === 'pong') return;
          handleIncomingRef.current(data);
        } catch (e) {
          console.error('WS parse error:', e);
        }
      };

      ws.onclose = (event) => {
        setWsConnected(false);
        wsRef.current = null;
        // Reconnexion exponentielle (pas si fermeture volontaire code 1000)
        if (event.code !== 1000 && reconnectCount.current < MAX_RECONNECT) {
          const delay = Math.min(1000 * 2 ** reconnectCount.current, 30000);
          reconnectCount.current += 1;
          reconnectTimer.current = setTimeout(connectWS, delay);
        }
      };

      ws.onerror = () => { /* onclose handle reconnect */ };
    } catch (e) {
      console.error('WS init error:', e);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (authLoading || !isAuthenticated) return undefined;
    let cancelled = false;
    const unsubscribe = [];
    // Supabase Realtime si l'API le propose, sinon le WebSocket intégré
    startRealtime().then((realtime) => {
      if (cancelled) return;
      if (!realtime) { connectWS(); return; }
      unsubscribe.push(onRealtime('message', (data) => handleIncomingRef.current(data)));
      unsubscribe.push(onRealtime('status', setWsConnected));
      setWsConnected(true);
    });
    return () => {
      cancelled = true;
      unsubscribe.forEach((off) => off());
      reconnectCount.current = MAX_RECONNECT; // stoppe toute reconnexion
      clearTimeout(reconnectTimer.current);
      wsRef.current?.close(1000, 'unmount');
    };
  }, [authLoading, isAuthenticated, connectWS]);

  // ── Auth guard ────────────────────────────────────────────────────
  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated) { navigate('/login'); return; }
    fetchConversations();
  }, [isAuthenticated, authLoading, navigate]);

  const isBuyer = user?.user_type === 'buyer';
  const firstContact = isBuyer && !!partnerId && messages.filter((m) => !m.is_system_warning).length === 0;
  useEffect(() => {
    if (!firstContact) { setPartnerProducts([]); return; }
    productsAPI.getAll({ supplier_id: partnerId, limit: 50 })
      .then((r) => {
        const list = r.data || [];
        setPartnerProducts(list);
        setAboutProduct((cur) => (list.some((p) => p.id === cur) ? cur : (list[0]?.id || '')));
      })
      .catch(() => setPartnerProducts([]));
  }, [firstContact, partnerId]);

  // ── Actualisation périodique : conversations et fil ouvert (statut « Lu », messages reçus) ──
  useEffect(() => {
    if (authLoading || !isAuthenticated) return undefined;
    const tick = () => {
      if (document.hidden) return;
      fetchConversations();
      if (partnerIdRef.current) fetchMessages(partnerIdRef.current);
    };
    const id = setInterval(tick, 8000);
    return () => clearInterval(id);
  }, [authLoading, isAuthenticated]); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Partner resolution ────────────────────────────────────────────
  useEffect(() => {
    if (!partnerId) return;
    fetchMessages(partnerId);
    checkContactUnlocked(partnerId);
    const found = conversations.find((c) => c.partner_id === partnerId);
    if (found) setSelectedPartner(found);
  }, [partnerId, conversations]);

  useEffect(() => {
    if (!partnerId || selectedPartner) return;
    const found = conversations.find((c) => c.partner_id === partnerId);
    if (found) {
      setSelectedPartner(found);
    } else if (conversations.length > 0 && !partnerLoading) {
      fetchPartnerInfo(partnerId);
    }
  }, [conversations]);

  const fetchPartnerInfo = async (pid) => {
    setPartnerLoading(true);
    try {
      const res = await messagesAPI.getMessages(pid);
      const msgs = res.data?.messages ?? res.data ?? [];
      if (msgs.length > 0) {
        const msg = msgs[0];
        const isSender = msg.sender_id === user?.id;
        setSelectedPartner({
          partner_id: pid,
          partner_name: localizeAnon(isSender ? msg.receiver_name : msg.sender_name),
          partner_company: null,
          last_message: msg.content,
          unread_count: 0,
        });
        setMessages(msgs);
      }
    } catch (err) {
      console.error('fetchPartnerInfo error:', err);
    } finally {
      setPartnerLoading(false);
    }
  };

  // ── Auto-scroll ───────────────────────────────────────────────────
  useEffect(() => {
    // Fait défiler la zone de conversation seulement : scrollIntoView faisait aussi descendre toute la page jusqu'au pied.
    const box = messagesEndRef.current?.parentElement;
    if (box) box.scrollTo({ top: box.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  // ── API helpers ───────────────────────────────────────────────────
  const fetchConversations = async () => {
    try {
      const res = await messagesAPI.getConversations();
      setConversations(res.data || []);
    } catch (err) {
      console.error('fetchConversations error:', err);
    } finally {
      setLoading(false);
    }
  };

  const fetchMessages = async (pid) => {
    try {
      const res = await messagesAPI.getMessages(pid);
      setMessages(res.data?.messages ?? res.data ?? []);
    } catch (err) {
      console.error('fetchMessages error:', err);
    }
  };

  const checkContactUnlocked = async (pid) => {
    try {
      const res = await contactAPI.getUnlockStatus(pid);
      setContactUnlocked(res.data.contact_unlocked);
      setContactInfo(res.data);
    } catch {
      setContactUnlocked(false);
      setContactInfo(null);
    }
  };

  // ── Send ──────────────────────────────────────────────────────────
  const handleSendMessage = async (e) => {
    e.preventDefault();
    if (!newMessage.trim() || !partnerId) return;

    const content = newMessage.trim();
    setNewMessage('');
    setSending(true);

    try {
      // Toujours par l'API : on sait immédiatement si le message est accepté ou refusé
      const res = await messagesAPI.send({ receiver_id: partnerId, content,
        product_id: firstContact && aboutProduct ? aboutProduct : undefined,
        order_id: aboutOrder || undefined, rfq_id: aboutRfq || undefined });
      const sent = res.data;
      if (sent?.is_system_warning) {
        toast.error(tr('Message bloqué : les coordonnées ne peuvent jamais être échangées sur AfriSupply.', 'Message blocked: contact details can never be exchanged on AfriSupply.'));
      }
      if (sent?.id) setMessages((prev) => (prev.some((m) => m.id === sent.id) ? prev : [...prev, sent]));
      fetchConversations();
    } catch (err) {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === 'string' ? tr(`Message non envoyé : ${detail}`, `Message not sent: ${detail}`) : t('messages.send.error'));
      setNewMessage(content);
    } finally {
      setSending(false);
    }
  };

  // ── Pièce jointe (après commande payée) et « résolu » ─────────────
  const fileRef = useRef(null);
  const sendFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file || !partnerId) return;
    if (file.size > 10 * 1024 * 1024) { toast.error('10 Mo maximum'); return; }
    const form = new FormData();
    form.append('receiver_id', partnerId);
    form.append('file', file);
    if (newMessage.trim()) { form.append('content', newMessage.trim()); setNewMessage(''); }
    setSending(true);
    try {
      await messagesAPI.sendAttachment(form);
      await fetchMessages(partnerId);
      await fetchConversations();
    } catch (err) {
      toast.error(err?.response?.data?.detail || t('messages.send.error'));
    } finally {
      setSending(false);
    }
  };
  const openAttachment = async (msg) => {
    try {
      const r = await messagesAPI.attachment(msg.id);
      if (r.data?.type === 'application/json') {
        const { url } = JSON.parse(await r.data.text());
        window.open(url, '_blank', 'noopener');
      } else {
        const url = URL.createObjectURL(r.data);
        window.open(url, '_blank', 'noopener');
        setTimeout(() => URL.revokeObjectURL(url), 60000);
      }
    } catch {
      toast.error(tr('Pièce jointe indisponible', 'Attachment unavailable'));
    }
  };
  const currentConv = conversations.find((c) => c.partner_id === partnerId);
  const toggleResolved = async () => {
    const next = !currentConv?.resolved;
    try {
      await messagesAPI.setResolved(partnerId, next);
      setConversations((prev) => prev.map((c) => (c.partner_id === partnerId ? { ...c, resolved: next } : c)));
    } catch {
      toast.error(t('messages.send.error'));
    }
  };

  const selectConversation = (partner) => {
    setSelectedPartner(partner);
    navigate(`/messages/${partner.partner_id}`);
  };

  const partnerDisplayName =
    selectedPartner?.partner_name ?? (partnerLoading ? t('msg.loading') : 'Conversation');

  return (
    <Layout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Header avec indicateur WS */}
        <div className="flex items-center justify-between mb-6">
          <h1 className="section-heading">{t('messages.title')}</h1>
          <div className="flex items-center gap-1.5 text-xs">
            {wsConnected ? (
              <>
                <WifiHigh className="w-4 h-4 text-green-500" weight="fill" />
                <span className="text-green-600 font-medium">{t('messages.realtime')}</span>
              </>
            ) : (
              <>
                <WifiSlash className="w-4 h-4 text-slate-400" />
                <span className="text-slate-400">{t('messages.offline')}</span>
              </>
            )}
          </div>
        </div>

        <div
          className="bg-white border border-slate-200 rounded-lg overflow-hidden flex"
          style={{ height: 'calc(100vh - 220px)', minHeight: '400px' }}
        >
          {/* Conversations list */}
          <div className={`w-full md:w-80 border-r border-slate-200 flex flex-col ${partnerId ? 'hidden md:flex' : ''}`}>
            <div className="p-4 border-b border-slate-200">
              <h2 className="font-semibold">{t('messages.conversations')}</h2>
            </div>
            <div className="flex-1 overflow-y-auto">
              {loading ? (
                <div className="p-4 space-y-4">
                  {[...Array(5)].map((_, i) => (
                    <div key={i} className="animate-pulse flex gap-3">
                      <div className="w-10 h-10 bg-slate-200 rounded-full" />
                      <div className="flex-1 space-y-2">
                        <div className="h-4 bg-slate-200 rounded w-3/4" />
                        <div className="h-3 bg-slate-200 rounded w-1/2" />
                      </div>
                    </div>
                  ))}
                </div>
              ) : conversations.length === 0 ? (
                <div className="p-4 text-center text-slate-500">{t('messages.none')}</div>
              ) : (
                conversations.map((conv) => (
                  <button
                    key={conv.partner_id}
                    onClick={() => selectConversation(conv)}
                    className={`w-full p-4 flex items-center gap-3 hover:bg-slate-50 transition-colors border-b border-slate-100 ${
                      partnerId === conv.partner_id ? 'bg-primary/5' : ''
                    } ${conv.resolved ? 'opacity-60' : ''}`}
                    data-testid={`conversation-${conv.partner_id}`}
                  >
                    <div className="w-10 h-10 bg-primary/10 rounded-full flex items-center justify-center flex-shrink-0">
                      <User className="w-5 h-5 text-primary" />
                    </div>
                    <div className="flex-1 min-w-0 text-left">
                      <div className="flex items-center justify-between">
                        <p className="font-medium truncate flex items-center gap-1">
                          {localizeAnon(conv.partner_name)}
                          {conv.resolved && <CheckCircle className="w-4 h-4 text-emerald-600 flex-shrink-0" weight="fill" />}
                        </p>
                        {conv.unread_count > 0 && (
                          <span className="w-5 h-5 bg-accent text-white text-xs rounded-full flex items-center justify-center">
                            {conv.unread_count}
                          </span>
                        )}
                      </div>
                      <p className="text-sm text-slate-500 truncate">{conv.last_message}</p>
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>

          {/* Messages area */}
          <div className={`flex-1 min-w-0 min-h-0 flex flex-col ${!partnerId ? 'hidden md:flex' : ''}`}>
            {partnerId ? (
              <>
                <div className="p-4 border-b border-slate-200 flex items-center gap-3">
                  <button onClick={() => navigate('/messages')} className="md:hidden p-2 hover:bg-slate-100 rounded-lg">
                    <ArrowLeft className="w-5 h-5" />
                  </button>
                  <div className="w-10 h-10 bg-primary/10 rounded-full flex items-center justify-center">
                    <User className="w-5 h-5 text-primary" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="font-semibold">{partnerDisplayName}</p>
                    {selectedPartner?.partner_company && (
                      <p className="text-sm text-slate-500">{selectedPartner.partner_company}</p>
                    )}
                  </div>
                  {partnerId !== 'system' && currentConv && (
                    <button onClick={toggleResolved}
                            className={`text-sm inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border ${
                              currentConv.resolved ? 'border-emerald-300 text-emerald-700 bg-emerald-50' : 'border-slate-200 text-slate-600 hover:border-primary'}`}>
                      <CheckCircle className="w-4 h-4" weight={currentConv.resolved ? 'fill' : 'regular'} />
                      {currentConv.resolved ? tr('Résolu', 'Resolved') : tr('Marquer résolu', 'Mark resolved')}
                    </button>
                  )}
                </div>

                {/* ── Coordonnées : jamais partagées, quel que soit l'historique de commandes ── */}
                <div className="bg-slate-50 border-b border-slate-200 px-4 py-2.5">
                  <p className="text-sm font-semibold text-slate-800">{tr('Coordonnées protégées', 'Contact details protected')}</p>
                  <p className="text-xs text-slate-600">
                    {tr('Téléphone, e-mail et adresse ne sont jamais échangés entre acheteur et fournisseur. Tout passe par AfriSupply : paiement sous séquestre, suivi de livraison et litiges.', 'Phone, email and address are never exchanged between buyer and supplier. Everything goes through AfriSupply: escrow payment, delivery tracking and disputes.')}
                  </p>
                </div>
                <div className="flex-1 min-h-0 overflow-y-auto p-4 space-y-4 bg-slate-50">
                  {messages.map((msg) => {
                    const isSystem = msg.sender_id === 'system' || msg.is_system;
                    const isMine = !isSystem && msg.sender_id === user?.id;
                    return (
                      <div key={msg.id} className={`flex ${
                        isSystem ? 'justify-center' : isMine ? 'justify-end' : 'justify-start'
                      }`}>
                        <div className={`rounded-lg p-3 ${
                          isSystem
                            ? 'max-w-[90%] bg-red-50 border border-red-200 text-red-800 text-sm'
                            : isMine
                            ? 'max-w-[70%] bg-primary text-white'
                            : 'max-w-[70%] bg-white border border-slate-200'
                        }`}>
                          {isSystem && (
                            <p className="font-semibold text-xs mb-1">{t('contact.bypass.blocked')}</p>
                          )}
                          {!isSystem && (msg.order_id || msg.rfq_id) && (
                            <Link to={msg.order_id ? `/orders/${msg.order_id}` : `/rfq/${msg.rfq_id}`}
                                  className={`text-[11px] underline block mb-1 ${isMine ? 'text-white/80' : 'text-primary'}`}>
                              {msg.order_id ? tr('À propos de la commande', 'About the order') : tr('À propos de la demande de devis', 'About the quote request')}
                            </Link>
                          )}
                          <p className="break-words whitespace-pre-wrap">{msg.content}</p>
                          {msg.attachment_name && (
                            <button type="button" onClick={() => openAttachment(msg)}
                                    className={`mt-2 inline-flex items-center gap-1 text-sm underline ${isMine ? 'text-white' : 'text-primary'}`}>
                              <Paperclip className="w-4 h-4" /> {msg.attachment_name}
                            </button>
                          )}
                          <p className={`text-xs mt-1 ${
                            isSystem ? 'text-red-500' : isMine ? 'text-white/70' : 'text-slate-400'
                          }`}>
                            {new Date(msg.created_at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}
                            {isMine && <span className="ml-1.5">· {msg.is_read ? tr('Lu', 'Read') : tr('Envoyé', 'Sent')}</span>}
                            {!isMine && !isSystem && (
                              <button type="button" onClick={() => report(msg)} className="ml-2 underline hover:text-red-500">{tr('Signaler', 'Report')}</button>
                            )}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                  <div ref={messagesEndRef} />
                </div>

                {(aboutOrder || aboutRfq) && (
                  <div className="px-4 pt-2 text-xs text-slate-600 border-t border-slate-200 bg-slate-50">
                    {tr('Vos messages seront rattachés à', 'Your messages will be linked to')} {aboutOrder ? <Link className="underline" to={`/orders/${aboutOrder}`}>{tr('cette commande', 'this order')}</Link> : <Link className="underline" to={`/rfq/${aboutRfq}`}>{tr('cette demande de devis', 'this quote request')}</Link>}.
                  </div>
                )}
                {firstContact && partnerProducts.length > 0 && (
                  <div className="px-4 pt-3 border-t border-slate-200 bg-slate-50">
                    <label className="text-xs font-medium text-slate-600 block mb-1">{tr('Votre question concerne le produit :', 'Your question is about the product:')}</label>
                    <select value={aboutProduct} onChange={(e) => setAboutProduct(e.target.value)}
                      className="w-full border border-slate-200 rounded-lg px-3 py-2 text-sm bg-white mb-2">
                      {partnerProducts.map((p) => <option key={p.id} value={p.id}>{L(p)}</option>)}
                    </select>
                    <p className="text-xs text-slate-400 pb-2">{tr('Les coordonnées (téléphone, e-mail) sont masquées jusqu\'à une commande payée.', 'Contact details (phone, email) stay hidden until an order is paid.')}</p>
                  </div>
                )}
                <form onSubmit={handleSendMessage} className="p-4 border-t border-slate-200 flex gap-2">
                  {/* Pièces jointes : seulement avec l'équipe AfriSupply (un fichier pourrait porter des coordonnées) */}
                  {(user?.user_type === 'admin' || partnerId === 'system') && (
                    <>
                      <input ref={fileRef} type="file" accept="image/jpeg,image/png,application/pdf" className="hidden" onChange={sendFile} />
                      <Button type="button" variant="outline" disabled={sending} onClick={() => fileRef.current?.click()}
                              title={tr('Joindre une photo ou un PDF', 'Attach a photo or PDF')}>
                        <Paperclip className="w-5 h-5" />
                      </Button>
                    </>
                  )}
                  <Input
                    value={newMessage}
                    onChange={(e) => setNewMessage(e.target.value)}
                    placeholder={t('messages.placeholder')}
                    className="flex-1"
                    data-testid="message-input"
                  />
                  <Button
                    type="submit"
                    disabled={sending || !newMessage.trim()}
                    className="bg-accent hover:bg-accent-hover"
                    data-testid="send-message"
                  >
                    <PaperPlaneTilt className="w-5 h-5" />
                  </Button>
                </form>
              </>
            ) : (
              <div className="flex-1 flex items-center justify-center text-slate-500">
                <div className="text-center">
                  <User className="w-12 h-12 mx-auto mb-4 text-slate-300" />
                  <p>{t('messages.select')}</p>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </Layout>
  );
};

export default MessagesPage;