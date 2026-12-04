import { useEffect, useState } from 'react'
import { SiteLink } from '../router'
import { TEST_MODE_NOTE, TEST_VIEW } from '../layout/TestModeBanner'

// «Повідомити про наявність»: the shop bot writes to the customer's Telegram
// when this volume is back. Needs a profile linked to Telegram.
export function StockAlert({product, shop, go}) {
  const [waiting, setWaiting] = useState(false)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState(null)
  const signedIn = Boolean(shop?.account?.signed_in)
  useEffect(() => {
    setNote(null)
    if (!signedIn) { setWaiting(false); return }
    let live = true
    shop.request('/stock-alerts').then(data => { if (live) setWaiting((data.product_ids || []).includes(product.id)) }).catch(() => {})
    return () => { live = false }
  }, [product.id, signedIn])
  const toProfile = <SiteLink to="/profile" onNavigate={go}>профілі</SiteLink>
  async function toggle() {
    if (TEST_VIEW) { setNote(TEST_MODE_NOTE); return }
    if (!signedIn) { setNote(<>Увійдіть у {toProfile} та під’єднайте Telegram — бот напише, щойно аромат з’явиться.</>); return }
    setBusy(true); setNote(null)
    try {
      if (waiting) {
        await shop.request('/stock-alerts/' + product.id, 'DELETE')
        setWaiting(false); setNote('Сповіщення скасовано.')
      } else {
        await shop.request('/stock-alerts', 'POST', {product_id: product.id})
        setWaiting(true); setNote('Повідомимо в Telegram, щойно цей об’єм з’явиться.')
      }
    } catch (error) {
      setNote(error.status === 409 && /Telegram/.test(error.message || '') ? <>Під’єднайте Telegram у {toProfile} — сповіщення надсилає наш бот.</> : (error.message || 'Не вдалося зберегти. Спробуйте ще раз.'))
    } finally { setBusy(false) }
  }
  return <div className="stock-alert">
    <button type="button" className={'btn ' + (waiting ? 'outline' : 'primary')} disabled={busy} aria-pressed={waiting} onClick={toggle}>{waiting ? 'ЧЕКАЄМО НАЯВНОСТІ · СКАСУВАТИ' : 'ПОВІДОМИТИ ПРО НАЯВНІСТЬ'}</button>
    {note && <p className="stock-alert-note" role="status">{note}</p>}
  </div>
}
