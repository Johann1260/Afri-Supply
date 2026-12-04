import React from 'react';
import { Link } from 'react-router-dom';
import {
  UserPlus, IdentificationCard, Package, ShoppingCart, Truck, Wallet,
  ShieldCheck, Megaphone, FileText, Percent,
} from '@phosphor-icons/react';
import { Layout } from '../components/layout';
import { Button } from '../components/ui/button';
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

  return (
    <Layout>
      <section className="bg-primary text-white">
        <div className="max-w-6xl mx-auto px-4 py-14 sm:py-20">
          <h1 className="font-heading font-bold text-3xl sm:text-5xl max-w-2xl leading-tight">
            {tr('Vendez aux entreprises du Cameroun, payé à coup sûr.', 'Sell to businesses in Cameroon, with guaranteed payment.')}
          </h1>
          <p className="mt-4 text-white/80 max-w-xl text-lg">
            {tr("Pas d'abonnement : 5 % sur la marchandise vendue, rien d'autre.", 'No subscription: 5% on goods sold, nothing else.')}
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/register?type=supplier"><Button size="lg" className="bg-accent hover:bg-accent-hover">{tr('Ouvrir mon compte fournisseur', 'Open my supplier account')}</Button></Link>
            <Link to="/rfq"><Button size="lg" variant="outline" className="bg-transparent text-white border-white/40 hover:bg-white/10">{tr('Voir les demandes de devis', 'See quote requests')}</Button></Link>
          </div>
        </div>
      </section>

      <section className="max-w-6xl mx-auto px-4 py-14">
        <h2 className="section-heading mb-8">{tr('Comment ça marche', 'How it works')}</h2>
        <ol className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {steps.map(([Icon, title, text], i) => (
            <li key={title} className="bg-white border border-slate-200 rounded-xl p-5">
              <div className="flex items-center gap-3 mb-2">
                <span className="w-8 h-8 rounded-full bg-accent/10 text-accent font-bold text-sm flex items-center justify-center">{i + 1}</span>
                <Icon className="w-5 h-5 text-primary" />
                <h3 className="font-semibold">{title}</h3>
              </div>
              <p className="text-sm text-slate-600">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="bg-slate-50 border-y border-slate-200">
        <div className="max-w-6xl mx-auto px-4 py-14 grid sm:grid-cols-2 gap-6">
          {perks.map(([Icon, title, text]) => (
            <div key={title} className="flex gap-4">
              <Icon className="w-8 h-8 text-accent flex-shrink-0" />
              <div><h3 className="font-semibold">{title}</h3><p className="text-sm text-slate-600 mt-1">{text}</p></div>
            </div>
          ))}
        </div>
      </section>

      <section className="max-w-3xl mx-auto px-4 py-14">
        <h2 className="section-heading mb-6">{tr('Questions fréquentes', 'FAQ')}</h2>
        <div className="divide-y divide-slate-200 border-y border-slate-200">
          {faq.map(([q, a]) => (
            <details key={q} className="py-4 group">
              <summary className="font-medium cursor-pointer list-none flex justify-between items-center">
                {q}<span className="text-slate-400 group-open:rotate-45 transition-transform text-xl">+</span>
              </summary>
              <p className="text-sm text-slate-600 mt-2">{a}</p>
            </details>
          ))}
        </div>
        <div className="text-center mt-10">
          <Link to="/register?type=supplier"><Button size="lg" className="bg-accent hover:bg-accent-hover">{tr('Commencer', 'Get started')}</Button></Link>
        </div>
      </section>
    </Layout>
  );
};

export default SellPage;
