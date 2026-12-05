// Recherche par image : la photo choisie accompagne une demande de devis.
// Elle est réduite (1600 px, JPEG) et gardée dans l'onglet le temps de remplir la demande,
// y compris pendant la connexion, puis jointe à la demande une fois publiée.
const KEY = 'afs_rfq_photo';

export async function compressPhoto(file, max = 1600, quality = 0.82) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = url; });
    const scale = Math.min(1, max / Math.max(img.width, img.height));
    const c = document.createElement('canvas');
    c.width = Math.round(img.width * scale); c.height = Math.round(img.height * scale);
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL('image/jpeg', quality);
  } finally { URL.revokeObjectURL(url); }
}

export function savePhoto(dataUrl) { try { sessionStorage.setItem(KEY, dataUrl); return true; } catch { return false; } }
export function loadPhoto() { try { return sessionStorage.getItem(KEY); } catch { return null; } }
export function clearPhoto() { try { sessionStorage.removeItem(KEY); } catch { /* ignore */ } }

export function photoFile(dataUrl, name = 'photo-produit.jpg') {
  const [head, b64] = dataUrl.split(',');
  const type = (head.match(/data:(.*?);/) || [])[1] || 'image/jpeg';
  const bin = atob(b64); const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new File([bytes], name, { type });
}
