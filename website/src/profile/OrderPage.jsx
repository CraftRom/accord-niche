import { useEffect, useState } from 'react'
import { OnlinePayment } from '../checkout/OnlinePayment'
import { formatAmount } from '../format'
import { StateBlock } from '../ui/states'
import { OrderStages, Tracking } from './OrderHistory'

const PAYMENT = {cod:'Оплата при отриманні', card:'Переказ за реквізитами', online:'Карткою онлайн'}
const DELIVERY = {warehouse:'Нова пошта — відділення / поштомат', courier:'Нова пошта — кур’єр'}

/**
 * Сторінка одного замовлення: /order/<номер>. Статус, кнопки «Оплатити» й
 * «Скасувати» — з того самого сервера, що й історія покупок, тож давнє
 * замовлення показується так само, як нове.
 */
export function OrderPage({id, shop, go}) {
  const [order, setOrder] = useState(null)
  const [state, setState] = useState('loading')
  const [error, setError] = useState('')
  const [cancelling, setCancelling] = useState(false)
  const load = async () => {
    setState('loading'); setError('')
    try { setOrder(await shop.request(`/orders/${id}`)); setState('ready') }
    catch (failure) { setState(failure?.status === 404 || failure?.status === 401 ? 'missing' : 'error'); setError(failure?.message || '') }
  }
  // Сесія сайту підвантажується після старту: до того «не знайдено» було б передчасним.
  useEffect(() => { if (!shop.ready) return; if (shop.account.has_session) load(); else setState('missing') }, [id, shop.ready, shop.account.has_session])
  const cancel = async () => {
    if (!window.confirm(`Скасувати замовлення №${id}?`)) return
    setCancelling(true); setError('')
    try { await shop.request(`/orders/${id}/cancel`, 'POST'); await load() }
    catch (failure) { setError(failure?.message || 'Не вдалося скасувати замовлення.') }
    finally { setCancelling(false) }
  }
  const back = <button className="text-muted-button back-link" onClick={() => go('/profile')}>← Історія покупок</button>
  if (state === 'loading') return <main className="shell commerce-page order-page">{back}<StateBlock kind="loading" headingLevel={1}>Завантажуємо замовлення №{id}…</StateBlock></main>
  if (state === 'missing') return <main className="shell commerce-page order-page">{back}<h1>Замовлення №{id}</h1><div className="commerce-panel"><p>Замовлення не знайдено в цьому профілі. Якщо ви оформлювали його на іншому пристрої, увійдіть через Google або звʼяжіть Telegram у профілі.</p><button className="btn primary" onClick={() => go('/profile')}>ДО ПРОФІЛЮ</button></div></main>
  if (state === 'error') return <main className="shell commerce-page order-page">{back}<h1>Замовлення №{id}</h1><div className="commerce-panel" role="alert"><p>{error || 'Не вдалося завантажити замовлення.'}</p><button className="btn outline" onClick={load}>Спробувати ще раз</button></div></main>
  const items = order.items || []
  const money = value => formatAmount(value) + ' грн'
  return <main className="shell commerce-page order-page">
    {back}
    <div className="order-page-head"><h1>Замовлення №{order.id}</h1><span>{order.created_at ? new Date(order.created_at).toLocaleString('uk-UA', {dateStyle:'long', timeStyle:'short'}) : ''}</span></div>
    {error && <div className="notice" role="alert">{error}</div>}
    <section className="commerce-panel" aria-labelledby="order-status-title"><h2 id="order-status-title">Статус</h2>
      <OrderStages order={order}/>
      {order.tracking_number && <Tracking number={order.tracking_number}/>}
      {order.operator_name && <p className="shop-hint">Ваш менеджер: {order.operator_name}</p>}
      {order.can_pay && <OnlinePayment orderId={order.id} total={order.total} shop={shop}/>}
    </section>
    <section className="commerce-panel" aria-labelledby="order-items-title"><h2 id="order-items-title">Склад замовлення</h2>
      <ul className="order-page-items">{items.map((item, index) => <li key={index}><span>{item.name} × {item.qty}</span><strong>{money(Number(item.price) * Number(item.qty))}</strong></li>)}</ul>
      <dl className="order-page-totals">
        <div><dt>Товари</dt><dd>{money(order.subtotal)}</dd></div>
        {Number(order.discount) > 0 && <div><dt>Знижка</dt><dd>−{money(order.discount)}</dd></div>}
        {Number(order.bonus_used) > 0 && <div><dt>Оплачено бонусами</dt><dd>−{money(order.bonus_used)}</dd></div>}
        <div className="order-page-total"><dt>До сплати за товари</dt><dd>{money(order.total)}</dd></div>
      </dl>
      <p className="shop-hint">Доставку оплачують перевізнику за його тарифами.</p>
    </section>
    <section className="commerce-panel" aria-labelledby="order-delivery-title"><h2 id="order-delivery-title">Доставка й оплата</h2>
      <dl className="order-page-facts">
        {order.contact_name && <div><dt>Отримувач</dt><dd>{order.contact_name}{order.contact_phone ? ', ' + order.contact_phone : ''}</dd></div>}
        {order.delivery_method && <div><dt>Спосіб доставки</dt><dd>{DELIVERY[order.delivery_method] || order.delivery_method}</dd></div>}
        {(order.city || order.address) && <div><dt>Адреса</dt><dd>{[order.city, order.address].filter(Boolean).join(', ')}</dd></div>}
        {order.payment_method && <div><dt>Оплата</dt><dd>{PAYMENT[order.payment_method] || order.payment_method}</dd></div>}
      </dl>
    </section>
    {order.can_cancel && <div className="order-cancel"><button className="text-muted-button" disabled={cancelling} onClick={cancel}>{cancelling ? 'Скасовуємо…' : 'Скасувати замовлення'}</button></div>}
  </main>
}
