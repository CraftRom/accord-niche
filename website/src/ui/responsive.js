// Uploaded images come in WebP copies of these widths (backend image_variants).
// The browser picks the smallest one that fits the slot: phones no longer
// download multi-megabyte originals for a product card.
export const WIDTHS = [320, 640, 960, 1600]

export function responsiveSource(url) {
  if (!url) return null
  let base = null
  if (/^\/api\/public\/catalog\/\d+\/photo$/.test(url)) base = url
  const media = url.match(/^\/media\/([A-Za-z0-9_-]+\.(?:png|jpe?g|webp|gif))$/i)
  if (media) base = '/api/public/media/' + media[1]
  if (!base) return null
  return {src: base + '?w=960', srcSet: WIDTHS.map(width => `${base}?w=${width} ${width}w`).join(', ')}
}

export const RETRY_DELAY_MS = 700

// Second attempt after an image error: one 640 px copy, no srcset, and a
// different URL so the browser does not reuse a broken cache entry.
export function retrySource(url) {
  const responsive = responsiveSource(url)
  if (responsive) return responsive.src.replace(/\?w=\d+$/, '?w=640') + '&retry=1'
  if (!url || /^(blob|data):/.test(url)) return url
  return url + (url.includes('?') ? '&' : '?') + 'retry=1'
}
