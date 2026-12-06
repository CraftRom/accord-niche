// v1.62.1: fixes from the audit of the live site in test mode.
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync, readdirSync} from 'node:fs'
import {JSDOM, VirtualConsole} from 'jsdom'

const assets = new URL('../dist/assets/', import.meta.url)
const bundle = readFileSync(new URL(readdirSync(assets).find(name => /^index-.*\.js$/.test(name)), assets), 'utf8')
const response = (data, status = 200) => new Response(JSON.stringify(data), {status, headers: {'content-type': 'application/json'}})
const sandbox = data => new Response(JSON.stringify(data), {headers: {'content-type': 'application/json', 'x-accord-test-mode': '1'}})
const product = {id: 3, name: 'Aventus 5 мл', brand: 'Creed', gender: 'male', volume_ml: 5, price: '590', stock: 4, photo_url: null, photo_endpoint: null, is_new: false, is_featured: false}
const aroma = {id: 3, default_product_id: 3, key: 'a', name: 'Aventus', brand: 'Creed', gender: 'male', description: '', variants: [product], stock: 4, min_price: '590', price_per_ml: '118', image: '', volumes: [5], is_new: false, is_featured: false, is_set: false, bestseller_rank: null}
async function waitFor(check) {
  const until = Date.now() + 4000
  while (Date.now() < until) {if (check()) return; await new Promise(resolve => setTimeout(resolve, 15))}
  assert.ok(check(), 'state did not become ready')
}
function mount(path, {testMode = true, title = 'ACCORD NICHE', seasons = []} = {}) {
  const dom = new JSDOM(`<!doctype html><html><head><title>${title}</title></head><body><div id="root"></div></body></html>`, {url: 'https://accordniche.pp.ua' + path, runScripts: 'outside-only', pretendToBeVisual: true, virtualConsole: new VirtualConsole()})
  const window = dom.window
  window.scrollTo = () => {}
  if (testMode) window.document.cookie = 'accord_test_view=1; Path=/'
  window.localStorage.setItem(testMode ? 'accord:niche:cart:test' : 'accord:niche:cart', JSON.stringify({3: 1}))
  const answer = data => testMode ? sandbox(data) : response(data)
  window.fetch = async input => {
    const url = new URL(input, window.location.href)
    if (url.pathname === '/api/public/test-mode/status') return response(testMode ? {active: true, expires_at: '2026-12-04T20:00:00Z'} : {active: false, expires_at: null})
    if (url.pathname === '/api/web/session') return response({account: {signed_in: false, has_session: true}, csrf: 'a'.repeat(48), google_client_id: 'client.apps.googleusercontent.com'})
    if (url.pathname === '/api/public/site-config') return response({})
    if (url.pathname === '/api/public/products') return answer([product])
    if (url.pathname === '/api/public/aromas/3') return answer({item: aroma, related: []})
    if (url.pathname === '/api/public/aromas') return answer({items: [aroma], total: 1, limit: 24, offset: 0, brands: ['Creed'], volumes: [5], families: [], notes: [], seasons, day_times: [], updated_at: ''})
    if (url.pathname === '/api/web/profile' || url.pathname === '/api/web/orders') return response({items: [], has_more: false})
    return answer({})
  }
  window.eval(bundle)
  return {window, document: window.document}
}

test('test mode: checkout says ordering is off before the form, and the submit is disabled', async () => {
  const {window, document} = mount('/checkout')
  try {
    await waitFor(() => document.querySelector('.place-order'))
    assert.match(document.querySelector('.test-mode-note').textContent, /оформлення замовлень, вхід і сповіщення тимчасово вимкнено/)
    assert.equal(document.querySelector('.place-order').disabled, true)
  } finally {window.close()}
})

test('test mode: no Google button the server would refuse', async () => {
  const {window, document} = mount('/profile')
  try {
    await waitFor(() => /тест-режимі/.test(document.querySelector('main')?.textContent || ''))
    assert.equal(document.querySelector('.google-slot'), null)
    assert.equal(document.querySelector('script[data-accord-google]'), null, 'the Google script is not even loaded')
  } finally {window.close()}
})

test('a direct visit keeps the server SEO title; an empty character facet hides its filter', async () => {
  const seo = '[ТЕСТ] Creed Aventus EDP — розпив 5 мл від 590 ₴ | ACCORD NICHE'
  const page = mount('/aroma/3', {title: seo})
  try {
    await waitFor(() => page.document.querySelector('.detail-text h1'))
    assert.equal(page.document.title, seo)
  } finally {page.window.close()}
  const catalog = mount('/catalog', {testMode: false})
  try {
    await waitFor(() => catalog.document.querySelector('.product-card'))
    // Картки можуть зʼявитися раніше за фасети: до їх приходу фільтр сезону ще видно.
    const seasonal = () => [...catalog.document.querySelectorAll('.catalog-filters label')]
      .some(label => label.textContent.startsWith('СЕЗОН') || label.textContent.startsWith('ЧАС ДОБИ'))
    await waitFor(() => !seasonal()).catch(() => {})
    assert.ok(!seasonal(), 'no season or time filter without data')
    assert.equal(catalog.document.querySelector('.catalog-results h2.sr-only').textContent, 'Аромати', 'h1 → h2 → card h3')
  } finally {catalog.window.close()}
  const withSeasons = mount('/catalog', {testMode: false, seasons: ['winter']})
  try {
    await waitFor(() => withSeasons.document.querySelector('.product-card'))
    const season = [...withSeasons.document.querySelectorAll('.catalog-filters label')].find(label => label.textContent.startsWith('СЕЗОН'))
    assert.deepEqual([...season.querySelectorAll('option')].map(option => option.value), ['', 'winter'])
  } finally {withSeasons.window.close()}
})

test('test banner height is published for the sticky header under it', async () => {
  const {window, document} = mount('/catalog')
  try {
    await waitFor(() => document.querySelector('.test-mode-banner'))
    await waitFor(() => document.documentElement.style.getPropertyValue('--test-banner-h') !== '')
  } finally {window.close()}
  const css = readdirSync(assets).filter(name => name.endsWith('.css')).map(name => readFileSync(new URL(name, assets), 'utf8')).join('')
  assert.match(css, /\.header\{[^}]*top:var\(--test-banner-h,0px\)/)
})
