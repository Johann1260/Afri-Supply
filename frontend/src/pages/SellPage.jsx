import React from 'react';
import { Link } from 'react-router-dom';
import {
  UserPlus, IdentificationCard, Package, ShoppingCart, Truck, Wallet,
  ShieldCheck, Megaphone, FileText, Percent, Storefront, ArrowRight, Plus, CheckCircle,
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { PageShell, Panel, Crumbs, SectionTitle } from '../components/design';
import { useTr } from '../lib/tr';

/** Page publique « Vendre sur AfriSupply » : ce que coûte la plateforme et comment on est payé. */
const SellPage = () => {
  const tr = useTr();

  const steps = [
    [UserPlus, tr('Inscription', 'Sign up'), tr('Compte fournisseur gratuit, numéro de téléphone confirmé par SMS.', 'Free supplier account, phone confirmed by SMS.')],
    [IdentificationCard, tr('Vérification', 'Verification'), tr("Vous envoyez RCCM, NIU et pièce du dirigeant. L'équipe vérifie avant la mise en vente.", 'You upload your business registration, tax ID and ID. We check them before you can sell.')],
    [Package, tr('Catalogue', 'Catalogue'), tr('Produits illimités : prix dégressifs, délai d\'expédition, normes, fiches techniques.', 'Unlimited products: volume pricing, lead time, standards, data sheets.')],
    [ShoppingCart, tr('Commandes payées', 'Paid orders'), tr("Vous ne recevez que des commandes déjà payées. Vous les acceptez sous 72 h.", 'You only receive orders that are already paid. Accept them within 72 hours.')],
    [Truck, tr('Livraison', 'Delivery'), tr("Le client vous remet son code de réception à 6 chiffres quand il a vérifié la marchandise.", 'The customer gives you a 6-digit code once the goods are checked.')],
    [Wallet, tr('Paiement', 'Payout'), tr('Après réception conforme, votre part est versée par Mobile Money ou virement, avec un relevé mensuel.', 'After a conforming receipt, your share is paid by Mobile Money or bank transfer, with a monthly statement.')],
  ];

  const perks = [
    [Percent, tr('Commission de 5 % sur la marchandise', '5% fee on goods'), tr("Pas d'abonnement, pas de frais d'inscription. Les frais de livraison vous reviennent en entier.", 'No subscription, no sign-up fee. Delivery fees are yours in full.')],
    [ShieldCheck, tr('Paiement garanti', 'Guaranteed payment'), tr("L'argent est encaissé avant l'expédition et bloqué chez AfriSupply : pas d'impayé.", 'Money is collected before shipping and held by AfriSupply: no unpaid orders.')],
    [FileText, tr('Demandes de devis', 'Quote requests'), tr("Répondez aux appels d'offres des entreprises, lot par lot, avec questions-réponses.", 'Answer business tenders lot by lot, with Q&A.')],
    [Megaphone, tr('Promotions gratuites', 'Free promotions'), tr("Programmez un prix promotionnel daté sur vos produits, sans frais.", 'Schedule a dated promotional price on your products, free of charge.')],
  ];

  const faq = [
    [tr('Combien coûte AfriSupply ?', 'What does AfriSupply cost?'),
     tr("5 % du montant de la marchandise vendue, prélevés au moment du versement. Rien d'autre. Le taux peut être plus bas pour certaines familles de produits.", '5% of the goods sold, deducted at payout. Nothing else. Some product families have a lower rate.')],
    [tr('Quand suis-je payé ?', 'When do I get paid?'),
     tr("Dès que le client confirme une réception conforme, ou automatiquement 14 jours après la livraison s'il ne signale rien. Les versements partent par lots validés par deux personnes de l'équipe.", 'As soon as the customer confirms a conforming receipt, or automatically 14 days after delivery if nothing is reported. Payouts go out in batches approved by two team members.')],
    [tr('Et si le client conteste ?', 'What if the customer disputes?'),
     tr("L'équipe examine les preuves des deux côtés (photos, code de réception, échanges) et décide : versement, remboursement partiel ou total.", 'The team reviews both sides (photos, delivery code, messages) and decides: payout, partial or full refund.')],
    [tr('Puis-je contacter les clients directement ?', 'Can I contact customers directly?'),
     tr("La messagerie AfriSupply sert à tout organiser. Les coordonnées ne sont jamais échangées, ni avant ni après la commande : c'est ce qui protège votre paiement et vos clients.", 'AfriSupply messaging covers everything. Contact details are never exchanged, before or after an order: that is what protects your payment and your customers.')],
    [tr('Je ne suis pas assujetti à la TVA', 'I am not VAT-registered'),
     tr('Vos factures indiquent « TVA non applicable ». Si vous êtes assujetti, la TVA (19,25 %) apparaît sur chaque facture.', 'Your invoices say "VAT not applicable". If you are registered, VAT (19.25%) is shown on each invoice.')],
  ];

  const btn = 'inline-flex items-center justify-center gap-2 rounded-full font-semibold h-12 px-6 transition-colors';
  return (
    <Layout>
      <PageShell>
        {/* Bandeau photo */}
        <section className="relative overflow-hidden bg-primary text-white">
          <img src="/hero-bg1.webp" alt="" className="absolute inset-0 w-full h-full object-cover opacity-30" />
          <div className="absolute inset-0 bg-gradient-to-r from-primary via-primary/90 to-primary/40" />
          <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-14">
            <Crumbs light items={[[tr('Accueil', 'Home'), '/'], [tr('Vendre sur AfriSupply', 'Sell on AfriSupply')]]} />
            <div className="mt-5 grid lg:grid-cols-[1fr_22rem] gap-8 items-center">
              <div>
                <p className="text-accent-light text-xs font-semibold uppercase tracking-wider">{tr('Pour les fournisseurs', 'For suppliers')}</p>
                <h1 className="font-heading font-black text-3xl sm:text-5xl max-w-2xl leading-tight mt-2">
                  {tr('Vendez aux entreprises du Cameroun, payé à coup sûr.', 'Sell to businesses in Cameroon, with guaranteed payment.')}
                </h1>
                <p className="mt-4 text-white/80 max-w-xl text-lg">
                  {tr("Pas d'abonnement : 5 % sur la marchandise vendue, rien d'autre.", 'No subscription: 5% on goods sold, nothing else.')}
                </p>
                <div className="mt-7 flex flex-wrap gap-3">
                  <Link to="/register?type=supplier" className={`${btn} bg-accent hover:bg-accent-hover text-white`}><Storefront size={18} />{tr('Ouvrir mon compte fournisseur', 'Open my supplier account')}</Link>
                  <Link to="/rfq" className={`${btn} border border-white/40 hover:bg-white/10 text-white`}>{tr('Voir les demandes de devis', 'See quote requests')} <ArrowRight size={16} /></Link>
                </div>
              </div>
              <div className="grid grid-cols-3 lg:grid-cols-1 gap-2 sm:gap-3">
                {[['5 %', tr('de commission, rien d’autre', 'fee, nothing else')],
                  ['0 F', tr('d’abonnement ou d’inscription', 'subscription or sign-up')],
                  ['100 %', tr('des commandes déjà payées', 'of orders already paid')]].map(([v, l]) => (
                  <div key={l} className="rounded-xl bg-white/10 backdrop-blur border border-white/15 px-3 sm:px-5 py-3 sm:py-4">
                    <p className="font-heading font-black text-2xl sm:text-3xl">{v}</p>
                    <p className="text-xs sm:text-sm text-white/75 leading-tight">{l}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Comment ça marche */}
          <section className="mt-8">
            <SectionTitle title={tr('Comment ça marche', 'How it works')} sub={tr('De l’inscription au versement, en six étapes', 'From sign-up to payout, in six steps')} />
            <ol className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {steps.map(([Icon, title, text], i) => (
                <li key={title} className="bg-white border border-slate-200 rounded-xl p-5 flex gap-4">
                  <span className="relative shrink-0 w-12 h-12 rounded-xl bg-accent/10 text-accent flex items-center justify-center">
                    <Icon size={24} weight="duotone" />
                    <span className="absolute -top-1.5 -left-1.5 w-5 h-5 rounded-full bg-accent text-white text-[11px] font-bold flex items-center justify-center">{i + 1}</span>
                  </span>
                  <span>
                    <span className="block font-semibold text-slate-900">{title}</span>
                    <span className="block text-sm text-slate-600 mt-1">{text}</span>
                  </span>
                </li>
              ))}
            </ol>
          </section>

          {/* Avantages */}
          <section className="mt-8">
            <SectionTitle title={tr('Pourquoi vendre sur AfriSupply', 'Why sell on AfriSupply')} />
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {perks.map(([Icon, title, text]) => (
                <Panel key={title} className="p-5">
                  <Icon size={30} weight="duotone" className="text-primary" />
                  <h3 className="font-semibold text-slate-900 mt-3">{title}</h3>
                  <p className="text-sm text-slate-600 mt-1">{text}</p>
                </Panel>
              ))}
            </div>
          </section>

          {/* FAQ et contact */}
          <section className="mt-8 grid lg:grid-cols-[1fr_22rem] gap-4 items-start">
            <Panel className="p-5 sm:p-6">
              <h2 className="font-heading font-bold text-xl sm:text-2xl text-slate-900 mb-2">{tr('Questions fréquentes', 'FAQ')}</h2>
              <div className="divide-y divide-slate-100">
                {faq.map(([q, a]) => (
                  <details key={q} className="py-4 group">
                    <summary className="font-semibold text-slate-900 cursor-pointer list-none flex justify-between items-center gap-4">
                      {q}<span className="shrink-0 w-7 h-7 rounded-full bg-slate-100 text-slate-500 group-open:rotate-45 group-open:bg-accent group-open:text-white transition flex items-center justify-center"><Plus size={14} weight="bold" /></span>
                    </summary>
                    <p className="text-sm text-slate-600 mt-2 pr-10">{a}</p>
                  </details>
                ))}
              </div>
            </Panel>
            <Panel className="p-5 lg:sticky lg:top-[128px]">
              <p className="font-heading font-bold text-lg text-slate-900">{tr('Prêt à vendre ?', 'Ready to sell?')}</p>
              <p className="text-sm text-slate-500 mt-1">{tr('Compte gratuit. Préparez ces documents : l’équipe les vérifie avant votre mise en vente.', 'Free account. Have these documents ready: the team checks them before you can sell.')}</p>
              <ul className="mt-4 space-y-2 text-sm text-slate-700">
                {[tr('RCCM (registre du commerce)', 'Business registration (RCCM)'), tr('NIU (numéro fiscal)', 'Tax ID (NIU)'), tr('Pièce d’identité du dirigeant', 'Owner ID')].map((x) => (
                  <li key={x} className="flex items-center gap-2"><CheckCircle size={18} weight="fill" className="text-emerald-500 shrink-0" />{x}</li>
                ))}
              </ul>
              <Link to="/register?type=supplier" className={`${btn} mt-5 w-full bg-accent hover:bg-accent-hover text-white`}>{tr('Commencer', 'Get started')} <ArrowRight size={16} /></Link>
            </Panel>
          </section>
        </div>
      </PageShell>
    </Layout>
  );
};

export default SellPage;
