/** Фото товару.
 *
 * Винесене окремо, бо потрібне і в списку, і на сторінці товару. Логіка
 * тут не декоративна: photo_url показуємо напряму, а фото, завантажене
 * через бота, тягнемо з нашого проксі — той запит потребує підпису, тож
 * просто підставити адресу в src не можна.
 */
import { useEffect, useRef, useState } from 'react'

import { api } from './api'
import { clientLog } from './logger'

// Перша помилка показу фото в вебвікні Telegram на iPhone здебільшого
// тимчасова (WebKit відкидає частину зображень, коли їх декодується багато
// разом). Тож спершу ще одна спроба з іншою адресою — щоб не взяти той самий
// запис із кешу — і лише потім заглушка.
export const RETRY_DELAY_MS = 700

export function retrySource(src) {
  const value = String(src || '')
  if (!value || value.startsWith('blob:')) return value
  return value + (value.includes('?') ? '&' : '?') + 'retry=1'
}

/** Адреса для журналу: наші шляхи повністю, чужі — без параметрів (підписи). */
function logSource(src) {
  const value = String(src || '')
  if (value.startsWith('blob:')) return 'blob'
  try {
    const url = new URL(value, window.location.href)
    return url.origin === window.location.origin ? url.pathname + url.search : url.origin + url.pathname
  } catch {
    return value.slice(0, 160)
  }
}

export function Photo({ product, className = 'product-photo', loading = 'lazy' }) {
  const [blobUrl, setBlobUrl] = useState(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const retryTimer = useRef(null)

  useEffect(() => () => clearTimeout(retryTimer.current), [])

  useEffect(() => {
    setBlobUrl(null)
    setFailed(false)
    setAttempt(0)
    clearTimeout(retryTimer.current)
    // has_photo приходить із ProductOut. Без цієї перевірки кожен товар без
    // картинки робив зайвий GET /photo → 404, що засмічувало мережу й журнал.
    if (product.photo_url || !product.has_photo) return undefined
    let revoked = null
    let cancelled = false

    api.productPhoto(product.id)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url)
          return
        }
        revoked = url
        setBlobUrl(revoked)
      })
      .catch((err) => {
        if (cancelled) return
        setFailed(true)
        clientLog('storefront.photo.failed', {
          level: 'warning',
          message: 'Не вдалося завантажити фото товару',
          productId: product.id,
          status: Number.isFinite(Number(err?.status)) ? Number(err.status) : null,
          errorName: err?.name || '',
          once: `photo-${product.id}`,
        })
      })

    return () => {
      cancelled = true
      if (revoked) URL.revokeObjectURL(revoked)
    }
  }, [product.id, product.photo_url, product.has_photo])

  if (!product.has_photo && !product.photo_url) return null
  const src = product.photo_url || blobUrl
  if (failed) return null
  if (!src) return <div className={`${className} skeleton`} />

  const shown = attempt === 0 ? src : retrySource(src)
  return (
    <img
      key={attempt}
      className={className}
      src={shown}
      alt={product.name}
      loading={attempt === 0 ? loading : 'eager'}
      onError={() => {
        if (attempt === 0) {
          retryTimer.current = setTimeout(() => setAttempt(1), RETRY_DELAY_MS)
          return
        }
        setFailed(true)
        clientLog('storefront.photo.render_failed', {
          level: 'warning', message: 'Браузер не зміг показати фото товару',
          productId: product.id, once: `photo-render-${product.id}`,
          src: logSource(shown), className, attempts: attempt + 1,
        })
      }}
    />
  )
}
