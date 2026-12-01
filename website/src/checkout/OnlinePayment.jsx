import { useEffect, useRef, useState } from 'react'
import { formatAmount } from '../format'

// Online card payment after the order: open the provider's page (LiqPay,
// WayForPay, plata by mono), then — back on /order/success — wait for the
// provider's confirmation. Only the provider's server callback marks an order
// paid; returning to the site proves nothing, so the page asks the server.
export function OnlinePayment({orderId, total, shop, auto = false, returned = false}) {
  const [state, setState] = useState({status: returned ? 'checking' : 'none'})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const started = useRef(false)
  async function pay() {
    setBusy(true); setError('')
    try {
      const {url} = await shop.request('/orders/' + orderId + '/pay', 'POST')
      if (!/^https:\/\//.test(url || '')) throw new Error('Платіжна система не повернула сторінку оплати.')
      window.location.assign(url)
    } catch (failure) { setError(failure.message || 'Не вдалося відкрити оплату. Спробуйте ще раз.'); setBusy(false) }
  }
  useEffect(() => {
    if (auto && !started.current) { started.current = true; pay() }
  }, [auto])
  useEffect(() => {
    if (!returned) return
    let live = true, tries = 0, timer
    async function poll() {
      try {
        const data = await shop.request('/orders/' + orderId + '/payment')
        if (!live) return
        setState(data)
        if (data.status === 'success' || data.status === 'failure' || data.status === 'expired' || data.status === 'reversed') return
      } catch { if (!live) return }
      if (++tries < 40) timer = setTimeout(poll, 3000)
      else setState(old => ({...old, status: 'waiting'}))
    }
    poll()
    return () => { live = false; clearTimeout(timer) }
  }, [orderId, returned])
  const paid = state.status === 'success'
  const amount = Number(total) || Number(state.total) || 0
  return <div className="online-payment" role="status" aria-live="polite">
    {paid ? <p><strong>Оплату отримано.</strong> Дякуємо! Замовлення №{orderId} оплачене{state.title ? ' через ' + state.title : ''}.</p>
      : state.status === 'checking' || state.status === 'processing' || state.status === 'created' ? <p>Перевіряємо оплату… Це займає кілька секунд після повернення з платіжної сторінки.</p>
      : state.status === 'waiting' ? <p>Платіжна система ще не підтвердила оплату. Якщо кошти списано, статус оновиться сам — перевірте профіль за кілька хвилин.</p>
      : state.status === 'failure' || state.status === 'expired' ? <p>Оплата не пройшла. Можна спробувати ще раз — замовлення збережене.</p>
      : <p>Замовлення чекає на оплату карткою{amount ? ': ' + formatAmount(amount) + ' грн' : ''}. Оплата відбувається на захищеній сторінці платіжної системи; дані картки магазин не бачить.</p>}
    {!paid && state.status !== 'checking' && state.status !== 'processing' && <button className="btn primary" disabled={busy} onClick={pay}>{busy ? 'ВІДКРИВАЄМО ОПЛАТУ…' : (amount ? 'ОПЛАТИТИ ' + formatAmount(amount) + ' ГРН' : 'ОПЛАТИТИ')}</button>}
    {error && <p className="review-error" role="alert">{error}</p>}
  </div>
}
