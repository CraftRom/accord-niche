// Aroma reviews on the website: summary, list with the shop's reply, the form
// for a signed-in customer, a sign-in hint for a guest; axe on the page.
import { chromium } from 'playwright'
import { auditPage } from './a11y-audit.mjs'

const BASE = process.env.WEBSITE_URL || 'http://127.0.0.1:5175'
const variant = (id, ml) => ({ id, name: `Aventus ${ml} мл`, brand: 'Creed', gender: 'male', volume_ml: ml, price: '590', stock: 3, photo_url: null })
const aroma = { id: 42, key: 'a', name: 'Aventus', brand: 'Creed', gender: 'male', variants: [variant(42, 5)], stock: 3, min_price: '590',
  price_per_ml: '118', image: '', volumes: [5], is_new: false, bestseller_rank: null, path: '/aroma/42-creed-aventus', slug: 'creed-aventus',
  rating: 4.5, rating_count: 2, seasons: 'autumn,winter', day_time: 'evening', longevity: 5, sillage: 3,
  gallery: ['/media/box.webp', '/media/atomizer.webp'] }
const page1 = { total: 2, average: 4.5, distribution: { 5: 1, 4: 1, 3: 0, 2: 0, 1: 0 }, longevity: 4.5, sillage: 3,
  items: [{ id: 1, author_name: 'Олена К.', rating: 5, longevity: 5, sillage: 3, body: 'Тримається весь день.', verified: true, reply: 'Дякуємо!', volume_ml: 5, created_at: '2026-11-29T10:00:00Z' },
    { id: 2, author_name: 'Ігор', rating: 4, longevity: 4, sillage: null, body: '', verified: false, reply: '', volume_ml: 5, created_at: '2026-11-28T10:00:00Z' }] }

const browser = await chromium.launch()
const failures = []
let checks = 0
const check = (ok, label) => { checks++; console.log(`${ok ? 'PASS' : 'FAIL'} ${label}`); if (!ok) failures.push(label) }

async function open(account, width = 390) {
  const page = await browser.newPage({ viewport: { width, height: 900 } })
  const errors = []
  const sent = []
  page.on('pageerror', (error) => errors.push(error.message))
  const pixel = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64')
  await page.route('**/media/**', (route) => route.fulfill({ status: 200, contentType: 'image/png', body: pixel }))
  await page.route('**/api/**', (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const json = (data, status = 200) => route.fulfill({ status, json: data })
    if (path.startsWith('/api/public/media/')) return route.fulfill({ status: 200, contentType: 'image/png', body: pixel })
    if (path === '/api/web/session') return json({ csrf: 'c'.repeat(48), account })
    if (path === '/api/public/aromas/42') return json({ item: aroma, related: [] })
    if (path === '/api/public/aromas/42/reviews') return json(page1)
    if (path === '/api/web/aromas/42/reviews/mine') return json({ review: null, verified: true, signed_in: true })
    if (path === '/api/web/aromas/42/reviews' && request.method() === 'POST') { sent.push(request.postDataJSON()); return json({ id: 9, status: 'pending', verified: true }, 201) }
    if (path === '/api/web/stock-alerts') return json({ product_ids: [] })
    return json({})
  })
  await page.goto(BASE + '/aroma/42-creed-aventus')
  await page.getByRole('heading', { name: 'Відгуки' }).waitFor()
  return { page, errors, sent }
}

try {
  {
    const { page, errors } = await open({ signed_in: false, has_session: true })
    await page.getByText('4,5').first().waitFor()
    const section = page.getByRole('region', { name: 'Відгуки' })
    check((await section.innerText()).includes('з 5 · 2 відгуки'), 'average and Ukrainian plural')
    check(await section.getByRole('img', { name: 'Оцінка 5 з 5' }).isVisible(), 'stars have a text alternative')
    check(await section.getByText('Купив(ла) в ACCORD NICHE').isVisible(), 'verified buyer badge')
    check(await section.getByText('ACCORD NICHE: Дякуємо!').isVisible() || (await section.innerText()).includes('Дякуємо!'), 'shop reply shown')
    check((await section.innerText()).includes('Стійкість у середньому: понад 8 год'), 'average longevity in words')
    check(await section.getByRole('link', { name: 'профіль' }).getAttribute('href') === '/profile', 'a guest is invited to sign in')
    const facts = await page.getByRole('region', { name: 'Про аромат' }).innerText()
    check(/Сезон\s+осінь, зима/.test(facts) && /Час доби\s+вечір/.test(facts) && /Стійкість\s+понад 8 год/.test(facts) && /Шлейф\s+помірний/.test(facts), 'aroma character in words')
    const thumbs = page.getByRole('group', { name: 'Фото аромату' }).getByRole('button')
    check(await thumbs.count() === 2, 'gallery thumbnails (main photo absent in the fixture, two extra)')
    await thumbs.nth(1).click()
    check(await thumbs.nth(1).getAttribute('aria-pressed') === 'true' && (await page.locator('.detail-media .photo-tile img').getAttribute('src')).includes('atomizer'), 'a thumbnail switches the main photo')
    const cdp = await page.context().newCDPSession(page)
    await auditPage(page, cdp, 'reviews 390px', check, { errors })
    await page.close()
  }
  {
    const { page, errors, sent } = await open({ signed_in: true, has_session: true, telegram_linked: true }, 1280)
    const form = page.locator('form.review-form')
    await form.waitFor()
    await form.getByRole('button', { name: 'НАДІСЛАТИ ВІДГУК' }).click()
    await page.getByRole('alert').filter({ hasText: 'Оберіть оцінку' }).waitFor()
    check(sent.length === 0, 'no request without a rating')
    await form.getByText('4 з 5').click({ force: true })
    await form.getByRole('combobox', { name: 'Стійкість' }).selectOption('5')
    await form.getByRole('textbox', { name: 'Враження' }).fill('Шикарний на осінь')
    check(await form.getByText('Ви купували цей аромат у нас').isVisible(), 'a buyer is told the review will be marked')
    await form.getByRole('button', { name: 'НАДІСЛАТИ ВІДГУК' }).click()
    await page.getByRole('status').filter({ hasText: 'після перевірки' }).waitFor()
    check(sent[0]?.rating === 4 && sent[0]?.longevity === 5 && sent[0]?.sillage === null && sent[0]?.body === 'Шикарний на осінь', 'review payload')
    check(errors.length === 0, 'no runtime errors')
    await page.close()
  }
} finally {
  await browser.close()
}
console.log(`REVIEWS: ${checks - failures.length}/${checks}`)
if (failures.length) process.exit(1)
