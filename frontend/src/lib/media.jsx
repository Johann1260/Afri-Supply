/* Photos et vidéos produits côté navigateur.
 *
 * Le format final des photos est fixé par le serveur (carré 1200 px, fond blanc, WebP :
 * backend/services/media_standard.py). Ici on réduit seulement les photos trop lourdes avant l'envoi
 * (une photo de téléphone fait 3 à 8 Mo, l'API refuse les requêtes de plus de 4,5 Mo) et on convertit
 * les formats que le serveur ne lit pas (HEIC d'iPhone) quand le navigateur sait les afficher.
 *
 * Les vidéos partent directement vers le stockage par une URL signée : elles ne passent pas par l'API. */
import api from './api';

export const VIDEO_MAX_MB = 50;
export const VIDEO_MAX_SECONDS = 60;
export const VIDEO_MAX_COUNT = 3;
const VIDEO_EXT = /\.(mp4|webm|mov)$/i;
const IMAGE_MAX_SIDE = 1600; // le serveur ramène tout à 1200 px : inutile d'envoyer plus

const canvasBlob = (canvas, type = 'image/jpeg', quality = 0.9) =>
  new Promise((resolve) => canvas.toBlob(resolve, type, quality));

/** Photo prête à l'envoi : réduite à 1600 px et en JPEG si elle est lourde ou dans un format exotique. */
export async function prepareImage(file) {
  const light = file.size < 1.5 * 1024 * 1024 && /^image\/(jpeg|png|webp)$/.test(file.type);
  if (light) return file;
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, IMAGE_MAX_SIDE / Math.max(bmp.width, bmp.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bmp.width * scale);
    canvas.height = Math.round(bmp.height * scale);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bmp, 0, 0, canvas.width, canvas.height);
    bmp.close?.();
    const blob = await canvasBlob(canvas, 'image/jpeg', 0.9);
    return blob ? new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' }) : file;
  } catch {
    return file; // le serveur dira si elle est illisible
  }
}

/** Lit une vidéo dans le navigateur : durée, dimensions et image de couverture (prise vers 1 s).
 * Rejette une vidéo que le navigateur ne sait pas lire (souvent du HEVC) : les acheteurs ne pourraient pas la voir. */
export function inspectVideo(file, tr) {
  return new Promise((resolve, reject) => {
    if (!VIDEO_EXT.test(file.name)) {
      reject(new Error(tr('Format accepté : MP4, WebM ou MOV.', 'Accepted formats: MP4, WebM or MOV.'))); return;
    }
    if (file.size > VIDEO_MAX_MB * 1024 * 1024) {
      reject(new Error(tr(`Vidéo trop lourde : ${VIDEO_MAX_MB} Mo maximum.`, `Video too large: ${VIDEO_MAX_MB} MB maximum.`))); return;
    }
    const url = URL.createObjectURL(file);
    const v = document.createElement('video');
    v.preload = 'auto'; v.muted = true; v.playsInline = true; v.src = url;
    const fail = () => {
      URL.revokeObjectURL(url);
      reject(new Error(tr('Vidéo illisible. Exportez-la en MP4 (H.264), réglage « le plus compatible » sur iPhone.',
        'Unreadable video. Export it as MP4 (H.264), “Most compatible” setting on iPhone.')));
    };
    const timer = setTimeout(fail, 20000);
    v.onerror = () => { clearTimeout(timer); fail(); };
    v.onloadedmetadata = () => {
      if (!v.videoWidth || !Number.isFinite(v.duration)) { clearTimeout(timer); fail(); return; }
      if (v.duration > VIDEO_MAX_SECONDS + 0.5) {
        clearTimeout(timer); URL.revokeObjectURL(url);
        reject(new Error(tr(`Vidéo trop longue : ${VIDEO_MAX_SECONDS} secondes maximum.`, `Video too long: ${VIDEO_MAX_SECONDS} seconds maximum.`)));
        return;
      }
      v.currentTime = Math.min(1, v.duration / 2);
    };
    v.onseeked = async () => {
      clearTimeout(timer);
      const scale = Math.min(1, 1200 / Math.max(v.videoWidth, v.videoHeight));
      const canvas = document.createElement('canvas');
      canvas.width = Math.round(v.videoWidth * scale);
      canvas.height = Math.round(v.videoHeight * scale);
      canvas.getContext('2d').drawImage(v, 0, 0, canvas.width, canvas.height);
      const poster = await canvasBlob(canvas, 'image/jpeg', 0.88);
      resolve({ preview: url, duration: v.duration, width: v.videoWidth, height: v.videoHeight,
        poster: poster && new File([poster], 'poster.jpg', { type: 'image/jpeg' }) });
    };
  });
}

const VIDEO_MIME = { mp4: 'video/mp4', webm: 'video/webm', mov: 'video/quicktime' };

/** Envoie une vidéo au stockage, renvoie son URL publique. `onProgress(0..1)`. */
export async function uploadVideo(file, duration, onProgress) {
  const { data } = await api.post('/products/videos/upload-url', { filename: file.name, size: file.size, duration });
  const type = file.type || VIDEO_MIME[file.name.split('.').pop().toLowerCase()] || 'video/mp4';
  await new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', data.upload_url);
    xhr.setRequestHeader('Content-Type', type);
    xhr.setRequestHeader('x-upsert', 'false');
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onload = () => (xhr.status < 300 ? resolve() : reject(new Error(`Upload ${xhr.status}`)));
    xhr.onerror = () => reject(new Error('Upload failed'));
    xhr.send(file);
  });
  return data.url;
}

/** Ajoute au formulaire les vidéos nouvellement choisies (envoyées d'abord au stockage). */
export async function appendVideos(form, items, setProgress) {
  const uploaded = [];
  for (let i = 0; i < items.length; i++) {
    const it = items[i];
    const url = await uploadVideo(it.file, it.duration, (p) => setProgress?.(i, p));
    uploaded.push({ url, duration: it.duration });
    form.append('video_posters', it.poster);
  }
  form.append('videos', JSON.stringify(uploaded));
}
