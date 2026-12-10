import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useLocale } from '../context/LocaleContext';
import { useTr } from '../lib/tr';
import { ArrowLeft } from '@phosphor-icons/react';
import { Layout } from '../components/layout';

// ─── Contenu ────────────────────────────────────────────────────────────────

const TERMS_CONTENT = {
  title: 'Conditions Générales d\'Utilisation',
  lastUpdated: '1er janvier 2025',
  sections: [
    {
      heading: 'Objet',
      body: `Les présentes Conditions Générales d'Utilisation (CGU) régissent l'accès et l'utilisation
de la plateforme AfriSupply, marketplace B2B industrielle opérée par AfriSupply SAS,
société enregistrée à Douala, Cameroun. En utilisant le service, vous acceptez sans
réserve les présentes CGU.`,
    },
    {
      heading: 'Inscription et comptes',
      body: `L'accès à certaines fonctionnalités nécessite la création d'un compte. Vous vous engagez
à fournir des informations exactes et à maintenir la confidentialité de vos identifiants.
AfriSupply se réserve le droit de suspendre tout compte en cas de violation des CGU.`,
    },
    {
      heading: 'Utilisation du service',
      body: `La plateforme est réservée aux transactions B2B entre professionnels. Toute utilisation
frauduleuse, publication de fausses informations produit ou tentative de contournement
des processus de paiement est strictement interdite et expose l'utilisateur à des
poursuites judiciaires.`,
    },
    {
      heading: 'Transactions et paiements',
      body: `AfriSupply facilite la mise en relation entre acheteurs et fournisseurs mais n'est pas
partie au contrat de vente. Les paiements sont traités par des prestataires certifiés
(Stripe, opérateurs Mobile Money). Toute contestation de transaction doit être signalée
dans les 14 jours suivant la livraison.`,
    },
    {
      heading: 'Responsabilité',
      body: `AfriSupply ne peut être tenu responsable des dommages indirects résultant de
l'utilisation de la plateforme, d'interruptions de service ou d'erreurs des fournisseurs
tiers. La responsabilité directe d'AfriSupply est limitée au montant des frais payés par
l'utilisateur au cours des 12 derniers mois.`,
    },
    {
      heading: 'Modification et résiliation',
      body: `AfriSupply peut modifier les présentes CGU à tout moment. Les utilisateurs seront
notifiés par email au moins 30 jours avant l'entrée en vigueur des modifications.
Tout utilisateur peut résilier son compte à tout moment depuis la page Profil.`,
    },
    {
      heading: 'Droit applicable',
      body: `Les présentes CGU sont régies par le droit camerounais. Tout litige sera soumis
à la compétence exclusive des tribunaux de Douala, Cameroun, sous réserve de toute
disposition impérative contraire.`,
    },
  ],
};

const PRIVACY_CONTENT = {
  title: 'Politique de Confidentialité',
  lastUpdated: '1er janvier 2025',
  sections: [
    {
      heading: 'Données collectées',
      body: `Nous collectons les informations que vous nous fournissez lors de l'inscription
(nom, email, téléphone, entreprise, localisation), les données de navigation (pages visitées,
recherches effectuées) et les données transactionnelles (commandes, paiements, messages).`,
    },
    {
      heading: 'Utilisation des données',
      body: `Vos données sont utilisées pour la fourniture du service, l'amélioration de la
plateforme, la personnalisation des recommandations, l'envoi de notifications transactionnelles
et, avec votre consentement, la communication marketing. Nous ne vendons jamais vos
données à des tiers.`,
    },
    {
      heading: 'Partage des données',
      body: `Vos données peuvent être partagées avec nos prestataires de services (hébergement,
paiement, email) dans le strict cadre de la fourniture du service, et avec les contreparties
de vos transactions (nom d'entreprise et ville uniquement). Aucune donnée personnelle
n'est cédée à des tiers à des fins commerciales.`,
    },
    {
      heading: 'Conservation',
      body: `Les données de compte sont conservées pendant la durée de la relation contractuelle
et 3 ans après la clôture du compte. Les données de transaction sont conservées 10 ans
conformément aux obligations comptables et fiscales.`,
    },
    {
      heading: 'Vos droits',
      body: `Conformément aux lois applicables sur la protection des données, vous disposez
d'un droit d'accès, de rectification, d'effacement, de portabilité et d'opposition.
Pour exercer ces droits, contactez-nous à privacy@afrisupply.com.`,
    },
    {
      heading: 'Cookies',
      body: `Nous utilisons des cookies techniques (indispensables au fonctionnement), analytiques
(mesure d'audience anonymisée via Posthog) et fonctionnels (préférences de langue,
session). Vous pouvez gérer vos préférences cookies via les paramètres de votre navigateur.`,
    },
    {
      heading: 'Contact',
      body: `Délégué à la Protection des Données : dpo@afrisupply.com
AfriSupply SAS, BP 1234, Douala, Cameroun.`,
    },
  ],
};

const LEGAL_CONTENT = {
  title: 'Mentions Légales',
  lastUpdated: '1er janvier 2025',
  sections: [
    {
      heading: 'Éditeur du site',
      body: `AfriSupply SAS
Siège social : Rue de la Douane, Bonanjo, Douala, Cameroun
Capital social : 10 000 000 XAF
RCCM : RC/DLA/2024/B/XXXX
Directeur de la publication : [Nom du dirigeant]`,
    },
    {
      heading: 'Hébergement',
      body: `Le site AfriSupply est hébergé par :
Amazon Web Services (AWS), région eu-west-1 (Irlande).
Amazon Web Services EMEA SARL, 38 avenue John F. Kennedy, L-1855, Luxembourg.`,
    },
    {
      heading: 'Propriété intellectuelle',
      body: `L'ensemble du contenu de ce site (textes, images, logos, icônes, données) est
la propriété exclusive d'AfriSupply SAS ou de ses partenaires et est protégé par
les lois applicables sur la propriété intellectuelle. Toute reproduction, distribution
ou utilisation sans autorisation écrite préalable est interdite.`,
    },
    {
      heading: 'Limitation de responsabilité',
      body: `AfriSupply s'efforce d'assurer l'exactitude et la mise à jour des informations
publiées. Toutefois, AfriSupply ne saurait être tenu responsable d'erreurs,
d'omissions ou des résultats obtenus par l'usage de ces informations.`,
    },
    {
      heading: 'Contact',
      body: `Pour toute question relative au site :
Email : contact@afrisupply.com
Téléphone : +237 655 90 42 33
Horaires : du lundi au vendredi, 8h–18h (WAT)`,
    },
  ],
};

// ─── English version (same content, translated) ─────────────────────────────

const TERMS_EN = {
  title: 'Terms of Use',
  lastUpdated: 'January 1, 2025',
  sections: [
    { heading: 'Purpose', body: `These Terms of Use govern access to and use of the AfriSupply platform, an industrial B2B
marketplace operated by AfriSupply SAS, a company registered in Douala, Cameroon. By using the
service, you accept these Terms without reservation.` },
    { heading: 'Registration and accounts', body: `Some features require an account. You agree to provide accurate information and to keep
your credentials confidential. AfriSupply may suspend any account that breaches these Terms.` },
    { heading: 'Use of the service', body: `The platform is reserved for B2B transactions between professionals. Any fraudulent use,
publication of false product information or attempt to bypass the payment process is strictly
prohibited and may lead to legal action.` },
    { heading: 'Transactions and payments', body: `AfriSupply connects buyers and suppliers but is not a party to the sales contract.
Payments are processed by certified providers (Stripe, Mobile Money operators). Any dispute about
a transaction must be reported within 14 days of delivery.` },
    { heading: 'Liability', body: `AfriSupply cannot be held liable for indirect damage resulting from use of the platform,
service interruptions or errors by third-party suppliers. AfriSupply's direct liability is limited
to the fees paid by the user over the last 12 months.` },
    { heading: 'Changes and termination', body: `AfriSupply may change these Terms at any time. Users will be notified by email at least
30 days before changes take effect. Any user may close their account at any time from the
Profile page.` },
    { heading: 'Governing law', body: `These Terms are governed by Cameroonian law. Any dispute falls under the exclusive
jurisdiction of the courts of Douala, Cameroon, subject to any mandatory provision to the contrary.` },
  ],
};

const PRIVACY_EN = {
  title: 'Privacy Policy',
  lastUpdated: 'January 1, 2025',
  sections: [
    { heading: 'Data collected', body: `We collect the information you give us when you sign up (name, email, phone, company,
location), browsing data (pages visited, searches) and transaction data (orders, payments,
messages).` },
    { heading: 'Use of data', body: `Your data is used to provide the service, improve the platform, personalise
recommendations, send transactional notifications and, with your consent, marketing messages.
We never sell your data to third parties.` },
    { heading: 'Data sharing', body: `Your data may be shared with our service providers (hosting, payment, email) strictly to
provide the service, and with the other parties to your transactions (company name and city
only). No personal data is passed to third parties for commercial purposes.` },
    { heading: 'Retention', body: `Account data is kept for the duration of the contractual relationship and 3 years after
the account is closed. Transaction data is kept for 10 years in line with accounting and tax
obligations.` },
    { heading: 'Your rights', body: `Under applicable data protection laws, you have the right to access, correct, erase and
port your data, and to object to its processing. To exercise these rights, contact us at
privacy@afrisupply.com.` },
    { heading: 'Cookies', body: `We use technical cookies (needed for the site to work), analytics cookies (anonymised
audience measurement via Posthog) and functional cookies (language preference, session). You can
manage cookies in your browser settings.` },
    { heading: 'Contact', body: `Data Protection Officer: dpo@afrisupply.com
AfriSupply SAS, PO Box 1234, Douala, Cameroon.` },
  ],
};

const LEGAL_EN = {
  title: 'Legal Notice',
  lastUpdated: 'January 1, 2025',
  sections: [
    { heading: 'Site publisher', body: `AfriSupply SAS
Registered office: Rue de la Douane, Bonanjo, Douala, Cameroon
Share capital: 10,000,000 XAF
Trade register (RCCM): RC/DLA/2024/B/XXXX
Publication director: [Name of the manager]` },
    { heading: 'Hosting', body: `The AfriSupply site is hosted by:
Amazon Web Services (AWS), eu-west-1 region (Ireland).
Amazon Web Services EMEA SARL, 38 avenue John F. Kennedy, L-1855, Luxembourg.` },
    { heading: 'Intellectual property', body: `All content on this site (text, images, logos, icons, data) is the exclusive property of
AfriSupply SAS or its partners and is protected by applicable intellectual property laws. Any
reproduction, distribution or use without prior written permission is prohibited.` },
    { heading: 'Limitation of liability', body: `AfriSupply strives to keep the information published accurate and up to date. However,
AfriSupply cannot be held responsible for errors, omissions or results obtained from using
this information.` },
    { heading: 'Contact', body: `For any question about the site:
Email: contact@afrisupply.com
Phone: +237 655 90 42 33
Hours: Monday to Friday, 8 am–6 pm (WAT)` },
  ],
};

const PAGES = {
  terms: { fr: TERMS_CONTENT, en: TERMS_EN },
  privacy: { fr: PRIVACY_CONTENT, en: PRIVACY_EN },
  legal: { fr: LEGAL_CONTENT, en: LEGAL_EN },
};

const BACK_LABELS = {
  terms: ['Conditions Générales', 'Terms of Use'],
  privacy: ['Confidentialité', 'Privacy'],
  legal: ['Mentions Légales', 'Legal Notice'],
};

// ─── Composant ──────────────────────────────────────────────────────────────

const LegalPage = () => {
  const { pathname } = useLocation();
  const type = Object.keys(PAGES).find((k) => pathname.includes(k)) || 'terms';
  const { locale } = useLocale();
  const tr = useTr();
  const en = locale === 'en';
  const page = (PAGES[type] || PAGES.terms)[en ? 'en' : 'fr'];

  return (
    <Layout>
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-10">
        {/* Back */}
        <Link
          to="/"
          className="inline-flex items-center gap-2 text-slate-500 hover:text-primary text-sm mb-8 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          {tr("Retour à l'accueil", 'Back to home')}
        </Link>

        {/* Header */}
        <div className="mb-10">
          <h1 className="font-heading font-bold text-3xl text-slate-900 mb-2">{page.title}</h1>
          <p className="text-sm text-slate-400">{tr('Dernière mise à jour :', 'Last updated:')} {page.lastUpdated}</p>
        </div>

        {/* Navigation rapide entre pages légales */}
        <div className="flex gap-3 mb-10 flex-wrap">
          {Object.entries(BACK_LABELS).map(([key, label]) => (
            <Link
              key={key}
              to={`/${key === 'terms' ? 'terms' : key === 'privacy' ? 'privacy' : 'legal'}`}
              className={`px-4 py-1.5 rounded-full text-sm font-medium border transition-colors ${
                type === key
                  ? 'bg-primary text-white border-primary'
                  : 'border-slate-200 text-slate-600 hover:border-primary hover:text-primary'
              }`}
            >
              {label[en ? 1 : 0]}
            </Link>
          ))}
        </div>

        {/* Contenu */}
        <div className="space-y-8">
          {page.sections.map((section, i) => (
            <section key={i}>
              <h2 className="font-heading font-semibold text-lg text-slate-900 mb-3">
                {i + 1}. {section.heading}
              </h2>
              <p className="text-slate-600 leading-relaxed whitespace-pre-line">{section.body}</p>
            </section>
          ))}
        </div>

        {/* Footer légal */}
        <div className="mt-12 pt-8 border-t border-slate-200">
          <p className="text-xs text-slate-400 text-center">
            © {new Date().getFullYear()} AfriSupply SAS — {tr('Tous droits réservés', 'All rights reserved')}
          </p>
          <div className="flex justify-center gap-6 mt-3 text-xs">
            <Link to="/terms" className="text-slate-400 hover:text-accent transition-colors">{tr('CGU', 'Terms')}</Link>
            <Link to="/privacy" className="text-slate-400 hover:text-accent transition-colors">{tr('Confidentialité', 'Privacy')}</Link>
            <Link to="/legal" className="text-slate-400 hover:text-accent transition-colors">{tr('Mentions légales', 'Legal notice')}</Link>
          </div>
        </div>
      </div>
    </Layout>
  );
};

export default LegalPage;