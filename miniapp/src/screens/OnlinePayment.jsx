import { useEffect, useState } from 'react'
import { api } from '../api'
import { money } from '../money'
import { notify, openExternal } from '../telegram'

// Online card payment of a fresh order: open the provider's page in Telegram's
// browser, then wait for the provider's confirmation (only its server callback
// marks the order paid).
export function OnlinePayment({ order }) {
  const [status, setStatus] = useState('none')
  const [opened, setOpened] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!opened || status === 'success') return
    let live = true, tries = 0, timer
    const poll = async () => {
      try {
        const data = await api.payments.status(order.order_id)
        if (!live) return
        setStatus(data.status)
        if (data.status === 'success') { notify('success'); return }
      } catch { if (!live) return }
      if (++tries < 60) timer = setTimeout(poll, 3000)
    }
    poll()
    return () => { live = false; clearTimeout(timer) }
  }, [opened, order.order_id])
  const pay = async () => {
    setBusy(true); setError('')
    try {
      const { url } = await api.payments.pay(order.order_id)
      if (!/^https:\/\//.test(url || '')) throw new Error('Платіжна система не повернула сторінку оплати.')
      openExternal(url)
      setOpened(true)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  if (status === 'success') return <div className="banner ok" role="status">Оплату отримано. Дякуємо!</div>
  return <div className="online-payment" role="status" aria-live="polite">
    <p className="hint">{opened ? (status === 'failure' || status === 'expired' ? 'Оплата не пройшла. Спробуйте ще раз — замовлення збережене.' : 'Після оплати поверніться сюди — статус оновиться сам.') : 'Замовлення чекає на оплату карткою.'}</p>
    <button className="primary" disabled={busy} onClick={pay}>{busy ? 'Відкриваємо…' : `Оплатити ${money(order.total)} ${order.currency || 'грн'}`}</button>
    {error && <div className="banner warn" role="alert">{error}</div>}
  </div>
}
