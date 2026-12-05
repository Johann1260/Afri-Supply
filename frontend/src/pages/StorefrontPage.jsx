import React from 'react';
import { useParams } from 'react-router-dom';
import SupplierStore from '../components/suppliers/SupplierStore';

// /store/:slug : même boutique que /suppliers/:id (le slug peut être l'identifiant du fournisseur).
const StorefrontPage = () => {
  const { slug } = useParams();
  return <SupplierStore slug={slug} />;
};

export default StorefrontPage;
