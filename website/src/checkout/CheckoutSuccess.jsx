import { formatAmount } from '../format'
import { OnlinePayment } from './OnlinePayment'

export function CheckoutSuccess({result,go,shop,route}) {
  // Back from the payment page: /order/success?order=<id>&payment=1
  const query = new URLSearchParams(String(route || '').split('?')[1] || '')
  const returnedOrder = query.get('payment') === '1' ? Number(query.get('order')) : 0
  if(returnedOrder > 0 && !result?.order_id)return <main className="shell commerce-page success-page"><p className="eyebrow">ACCORD NICHE</p><h1>Оплата замовлення №{returnedOrder}</h1><div className="commerce-panel"><OnlinePayment orderId={returnedOrder} total={0} shop={shop} returned/><div className="success-actions"><button className="btn outline" onClick={()=>go('/profile')}>ІСТОРІЯ ЗАМОВЛЕНЬ</button></div></div></main>
  if(!result?.order_id)return <main className="shell commerce-page"><h1>Перевірка замовлення</h1><div className="commerce-panel"><p>На цій сторінці немає підтвердження нової покупки. Перевірте історію замовлень у своєму профілі.</p><button className="btn primary" onClick={()=>go('/profile')}>ІСТОРІЯ ЗАМОВЛЕНЬ</button></div></main>
  const online = result.payment_method === 'online' && Number(result.total) > 0
  return <main className="shell commerce-page success-page"><p className="eyebrow">ACCORD NICHE</p><h1>Дякуємо за замовлення</h1><div className="commerce-panel"><h2>Замовлення №{result.order_id} прийнято</h2><p>{online ? 'Залишилось оплатити його карткою.' : 'Менеджер опрацює його та зв’яжеться за вказаним номером телефону.'}</p><p className="order-success-total">За товари: <strong>{formatAmount(result.total)} грн</strong></p>{online && <OnlinePayment orderId={result.order_id} total={result.total} shop={shop} auto={!result.replayed}/>}<p className="shop-hint">Це підтвердження створення замовлення. Статус оплати й доставки доступний у профілі цього браузера; для доступу з інших пристроїв увійдіть через Google.</p><div className="success-actions"><button className="btn primary" onClick={()=>go('/order/'+result.order_id)}>ВІДКРИТИ ЗАМОВЛЕННЯ</button><button className="btn outline" onClick={()=>go('/profile')}>ІСТОРІЯ ЗАМОВЛЕНЬ</button><button className="btn outline" onClick={()=>go('/catalog')}>ПРОДОВЖИТИ ПОКУПКИ</button></div></div></main>
}
