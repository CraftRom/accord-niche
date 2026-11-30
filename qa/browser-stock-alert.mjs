// «Повідомити про наявність» on the website product page: a guest is sent to
// the profile, a profile without Telegram is asked to link it, a linked one
// subscribes and can cancel. axe on the sold-out page.
import { chromium } from 'playwright'
import { auditPage } from './a11y-audit.mjs'

const BASE = process.env.WEBSITE_URL || 'http://127.0.0.1:5175'
const variant = (id, ml, stock) => ({ id, name: `Aventus ${ml} мл`, brand: 'Creed', gender: 'male', volume_ml: ml, price: '590', stock, photo_url: null })
const aroma = { id: 42, key: 'a', name: 'Aventus', brand: 'Creed', gender: 'male', variants: [variant(42, 5, 0)], stock: 0, min_price: '590',
  price_per_ml: '118', image: '', volumes: [5], is_new: false, bestseller_rank: null, path: '/aroma/42-creed-aventus', slug: 'creed-aventus',
  fragrance_family: 'Шипрові фруктові', top_notes: 'Ананас, бергамот' }

const browser = await chromium.launch()
const failures = []
let checks = 0
const check = (ok, label) => { checks++; console.log(`${ok ? 'PASS' : 'FAIL'} ${label}`); if (!ok) failures.push(label) }

async function open(account) {
  const page = await browser.newPage({ viewport: { width: 390, height: 860 } })
  const errors = []
  const posts = []
  const waiting = new Set()
  page.on('pageerror', (error) => errors.push(error.message))
  await page.route('**/api/**', (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const json = (data, status = 200) => route.fulfill({ status, json: data })
    if (path === '/api/web/session') return json({ csrf: 'c'.repeat(48), account })
    if (path === '/api/public/aromas/42') return json({ item: aroma, related: [] })
    if (path === '/api/web/stock-alerts' && request.method() === 'GET') return json({ product_ids: [...waiting] })
    if (path === '/api/web/stock-alerts' && request.method() === 'POST') {
      posts.push({ body: request.postDataJSON(), csrf: request.headers()['x-csrf-token'] })
      if (!account.telegram_linked) return json({ detail: 'Під’єднайте Telegram у профілі — сповіщення про наявність надсилає наш бот' }, 409)
      waiting.add(42)
      return json({ product_id: 42, waiting: true }, 201)
    }
    if (path === '/api/web/stock-alerts/42' && request.method() === 'DELETE') { waiting.delete(42); return route.fulfill({ status: 204 }) }
    return json({})
  })
  await page.goto(BASE + '/aroma/42-creed-aventus')
  await page.getByRole('heading', { level: 1 }).waitFor()
  return { page, errors, posts }
}

try {
  {
    const { page, errors } = await open({ signed_in: false, has_session: true })
    const button = page.getByRole('button', { name: 'ПОВІДОМИТИ ПРО НАЯВНІСТЬ' })
    check(await button.isVisible(), 'sold-out volume offers «Повідомити про наявність» instead of a dead button')
    check(await page.getByRole('button', { name: 'ДОДАТИ В КОШИК' }).count() === 0, 'no buy button for a sold-out volume')
    await button.click()
    const note = page.getByRole('status').filter({ hasText: 'Увійдіть у' })
    await note.waitFor()
    check(await note.isVisible() && await note.getByRole('link', { name: 'профілі' }).getAttribute('href') === '/profile', 'a guest is sent to the profile')
    const cdp = await page.context().newCDPSession(page)
    await auditPage(page, cdp, 'sold-out product 390px', check, { errors })
    await page.close()
  }
  {
    const { page, posts } = await open({ signed_in: true, has_session: true, telegram_linked: false })
    await page.getByRole('button', { name: 'ПОВІДОМИТИ ПРО НАЯВНІСТЬ' }).click()
    const linkTelegram = page.getByRole('status').filter({ hasText: 'Під’єднайте Telegram' })
    await linkTelegram.waitFor()
    check(await linkTelegram.getByRole('link', { name: 'профілі' }).isVisible(), 'without Telegram the profile asks to link it')
    check(posts[0]?.body.product_id === 42 && posts[0]?.csrf === 'c'.repeat(48), 'subscription sends the SKU with the CSRF token')
    await page.close()
  }
  {
    const { page, errors } = await open({ signed_in: true, has_session: true, telegram_linked: true })
    await page.getByRole('button', { name: 'ПОВІДОМИТИ ПРО НАЯВНІСТЬ' }).click()
    const pressed = page.getByRole('button', { name: /ЧЕКАЄМО НАЯВНОСТІ/ })
    await pressed.waitFor()
    check(await pressed.getAttribute('aria-pressed') === 'true', 'subscribed state is announced (aria-pressed)')
    await page.getByRole('status').filter({ hasText: 'Повідомимо в Telegram' }).waitFor()
    check(true, 'confirmation tells where the message will come')
    await page.reload()
    await page.getByRole('button', { name: /ЧЕКАЄМО НАЯВНОСТІ/ }).waitFor()
    check(true, 'after reload the page remembers the subscription')
    await page.getByRole('button', { name: /ЧЕКАЄМО НАЯВНОСТІ/ }).click()
    await page.getByRole('button', { name: 'ПОВІДОМИТИ ПРО НАЯВНІСТЬ' }).waitFor()
    await page.getByRole('status').filter({ hasText: 'скасовано' }).waitFor()
    check(true, 'the subscription can be cancelled')
    check(errors.length === 0, 'no runtime errors')
    await page.close()
  }
} finally {
  await browser.close()
}
console.log(`STOCK ALERT: ${checks - failures.length}/${checks}`)
if (failures.length) process.exit(1)
