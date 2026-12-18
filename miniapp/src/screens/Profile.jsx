import { ResourceStatus } from '../useResource'
import { money } from '../money'
import { SnowToggle } from '../Snow.jsx'
import { useRef, useState } from 'react'

import { api } from '../api'
import { OnlinePayment } from './OnlinePayment'
import { confirm, haptic, notify, openLink } from '../telegram'

const STATUS = {
  new: 'Нове',
  confirmed: 'Підтверджено',
  accepted: 'Прийнято в роботу',
  paid: 'Оплачено',
  shipped: 'Відправлено',
  done: 'Виконано',
  cancelled: 'Скасовано',
}

// Відсоток із налаштувань: порожнє чи нечислове значення не має давати «NaN%».
function percent(value) {
  const number = Number(value)
  if (value === null || value === undefined || value === '' || !Number.isFinite(number) || number <= 0) return ''
  return `${number.toLocaleString('uk-UA', { maximumFractionDigits: 2 })}%`
}

export function Profile({ config, profile, profileFailed, orders, ordersState, onOrdersChange, onLoadMore, onOpenChat }) {
  const [copied, setCopied] = useState(false)
  const [linkCode, setLinkCode] = useState('')
  const [linkError, setLinkError] = useState('')
  const [linkBusy, setLinkBusy] = useState(false)
  const issueLinkCode = async () => {
    setLinkBusy(true); setLinkError('')
    try {
      const result = await api.websiteLinkCode()
      setLinkCode(result.code)
    } catch (err) { setLinkError(err.message || 'Не вдалося створити код') }
    finally { setLinkBusy(false) }
  }

  // Номер замовлення, яке саме скасовується. Не булеве значення: із
  // кількома замовленнями на екрані треба знати, на якій саме кнопці
  // показувати очікування.
  const [cancelling, setCancelling] = useState(null)
  const cancellingRef = useRef(null)
  const [cancelError, setCancelError] = useState('')

  const cancel = async (order) => {
    // Ref ставимо ДО confirm(): два дуже швидкі тапи інакше відкривають
    // два нативні діалоги ще до того, як React встигне перемалювати disabled.
    if (cancellingRef.current !== null) return
    cancellingRef.current = order.id
    setCancelling(order.id)
    try {
      // Питаємо підтвердження нативним вікном Telegram: скасування
      // повертає товар на склад і бонуси на рахунок, відкотити його
      // назад покупець уже не зможе.
      const sure = await confirm(
        `Скасувати замовлення №${order.id}? Повернути його потім не вийде — `
        + 'доведеться оформити наново.',
      )
      if (!sure) return

      setCancelError('')
      const data = await api.cancelOrder(order.id)
      await onOrdersChange?.(data.orders)
      notify('success')
    } catch (err) {
      // Найчастіша причина — менеджер устиг узяти замовлення в роботу
      // між тим, як екран намалювався, і натисканням кнопки.
      setCancelError(err.message)
      notify('error')
    } finally {
      cancellingRef.current = null
      setCancelling(null)
    }
  }

  const share = () => {
    haptic('light')
    if (!profile?.referral_link) return
    // Нативний шер Telegram: одразу відкриває вибір чату
    openLink(
      `https://t.me/share/url?url=${encodeURIComponent(profile.referral_link)}` +
        `&text=${encodeURIComponent('Раджу цей магазин')}`,
    )
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(profile.referral_link)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      share()
    }
  }


  return (
    <>
      <div className="head">
        <h1>Профіль</h1>
        <p>Бонуси, запрошення та історія замовлень</p>
        <SnowToggle />
      </div>

      {!profile && !profileFailed && <div className="list"><div className="skeleton" /></div>}
      {profile && <div className="stats">
        {config.bonus_enabled && (
          <div className="stat">
            <b className="num">
              {money(profile.bonus_balance)} {config.currency}
            </b>
            <span>Бонусний рахунок</span>
          </div>
        )}
        <div className="stat">
          <b className="num">{profile.orders_count}</b>
          <span>Усього замовлень</span>
        </div>
        <div className="stat">
          <b className="num">
            {money(profile.total_spent)} {config.currency}
          </b>
          <span>Витрачено</span>
        </div>
        {config.referral_enabled && (
          <div className="stat">
            <b className="num">{profile.referrals_count}</b>
            <span>Запрошено друзів</span>
          </div>
        )}
      </div>}

      {profile && config.referral_enabled && (
        <>
      <div className="section-head">
        <h2>Запрошуйте друзів</h2>
        <p>
          {percent(config.referral_percent)
            ? `Отримуйте ${percent(config.referral_percent)} бонусами з кожного виконаного замовлення запрошеного.`
            : 'Отримуйте бонуси з кожного виконаного замовлення запрошеного.'}
          {percent(config.bonus_max_percent) && ` Бонусами можна оплатити до ${percent(config.bonus_max_percent)} вартості.`}
        </p>
      </div>

      {profile.referral_link ? (
        <div className="link-box">
          <code>{profile.referral_link}</code>
          <div className="link-box-actions">
            <button className="secondary" onClick={copy}>
              {copied ? 'Скопійовано' : 'Копіювати'}
            </button>
            <button className="primary" onClick={share}>Поділитись</button>
          </div>
        </div>
      ) : (
        <div className="banner warn">
          Посилання зʼявиться, коли в налаштуваннях буде вказано імʼя бота.
        </div>
      )}
        </>
      )}

      {profile && <div className="link-box link-box-site">
        <b>Звʼязати покупки із сайтом ACCORD NICHE</b>
        <p className="hint link-box-hint">Створіть одноразовий код і введіть його у своєму Google-профілі на сайті. Код діє 5 хвилин.</p>
        {linkCode && <div className="link-box-actions"><code>{linkCode}</code><button className="secondary" onClick={()=>navigator.clipboard.writeText(linkCode).catch(()=>{})}>Копіювати</button></div>}
        {linkError && <p className="hint" role="alert">{linkError}</p>}
        <button className="secondary" disabled={linkBusy} onClick={issueLinkCode}>{linkBusy?'Створюємо…':'Створити код звʼязування'}</button>
      </div>}

      <div className="section-head">
        <h2>Історія замовлень</h2>
      </div>

      {/* Головне попередження профілю.
          У Mini App можна зайти з групи, купити й жодного разу не
          натиснути «Старт» — приватного чату з ботом тоді немає. Ззовні
          це виглядає як мовчазний магазин: ні статусів, ні реквізитів
          для оплати. Людина при цьому впевнена, що про неї забули, і йде
          в підтримку. Тому кажемо прямо й даємо кнопку, що це лікує. */}
      {profile && profile.bot_reachable === false && (
        <div className="banner warn">
          <b>Ви не отримуєте повідомлень від бота</b>
          <p>
            Статуси замовлень і реквізити для оплати не надходять у чат із ботом.
            Відкрийте чат кнопкою нижче й натисніть «Старт».
          </p>
          {profile.bot_link && (
            <div className="actions">
              <button className="primary" onClick={() => openLink(profile.bot_link)}>
                Відкрити чат із ботом
              </button>
            </div>
          )}
        </div>
      )}

      {cancelError && <div className="banner warn">{cancelError}</div>}

      <ResourceStatus resource={ordersState} label="Історія замовлень" />
      {orders === null ? (
        null
      ) : orders.length === 0 && ordersState.error ? null : orders.length === 0 ? (
        <div className="empty empty-compact">
          <h2>Історія замовлень поки порожня</h2>
          <p>Після першого оформлення покупки записи зʼявляться тут автоматично.</p>
        </div>
      ) : (
        orders.map((o) => (
          <div className="order" key={o.id}>
            <div className="order-head">
              <span className="num">№{o.id}</span>
              <span className="num">
                {money(o.total)} {config.currency}
              </span>
            </div>
            {/* Статус окремою плашкою, а не хвостом після дати: саме його
                шукають очима, коли відкривають історію. */}
            <div className="order-meta">
              <span className={`status-pill status-${o.status}`}>
                {o.status_label || STATUS[o.status] || o.status}
              </span>
              <span className="hint num">
                {new Date(o.created_at).toLocaleDateString('uk-UA')}
              </span>
            </div>
            <ul className="order-items">
              {o.items.map((i, idx) => (
                <li key={idx}>
                  {i.name} × {i.qty}
                </li>
              ))}
            </ul>
            <button className="secondary" onClick={() => onOpenChat(o)}>
              {o.can_chat ? 'Чат з менеджером' : 'Історія чату'}
            </button>
            {/* Кнопку показуємо лише там, де скасування ще можливе, і
                вирішує це сервер. Дві копії правила розійшлися б при
                першій зміні маршруту статусів. */}
            {o.can_pay && <OnlinePayment order={{ order_id: o.id, total: o.total }} />}
            {o.can_cancel && (
              <button
                className="order-cancel"
                disabled={cancelling === o.id}
                onClick={() => cancel(o)}
              >
                {cancelling === o.id ? 'Скасовуємо…' : 'Скасувати замовлення'}
              </button>
            )}
          </div>
        ))
      )}
      {orders && orders.length > 0 && <div className="actions">
        <span className="hint">Показано {orders.length} із {ordersState.data.total}</span>
        {ordersState.data.has_more && <button className="secondary" disabled={ordersState.loading} onClick={onLoadMore}>Показати ще</button>}
      </div>}

    </>
  )
}
