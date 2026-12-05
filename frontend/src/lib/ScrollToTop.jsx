import { useEffect } from 'react';
import { useLocation, useNavigationType } from 'react-router-dom';

// Chaque nouvelle page s'ouvre en haut. Le bouton « retour » du navigateur garde, lui, la position précédente.
export const ScrollToTop = () => {
  const { pathname } = useLocation();
  const type = useNavigationType();
  useEffect(() => {
    if (type !== 'POP') window.scrollTo({ top: 0, left: 0, behavior: 'instant' });
  }, [pathname, type]);
  return null;
};

export default ScrollToTop;
