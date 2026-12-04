// v1.62.0: patterns adopted from large perfume stores — top line, quick picks,
// house ribbon, sale badge, gender switch, A–Z brands and service lines.
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync, readdirSync} from 'node:fs'
import {JSDOM} from 'jsdom'

const assets = new URL('../dist/assets/', import.meta.url)
const bundle = readFileSync(new URL(readdirSync(assets).find(name => /^index-.*\.js$/.test(name)), assets), 'utf8')
const variant = (id, ml, price, extra = {}) => ({id, name:'Aroma ' + ml + ' мл', brand:'Creed', gender:'male', volume_ml:ml, price:String(price), stock:3, photo_url:null, photo_endpoint:null, is_new:false, is_featured:false, ...extra})
const aroma = {id:42, key:'a', name:'Aventus', brand:'Creed', gender:'male', description:'', stock:6, min_price:'90', price_per_ml:'38', image:'', volumes:[2,5], is_new:false, is_featured:false, is_set:false, bestseller_rank:null,
  variants:[variant(42, 2, 90, {is_sale:true, old_price:'120'}), variant(43, 5, 200)]}
const plain = {...aroma, id:60, key:'b', name:'Naxos', brand:'Xerjoff', variants:[variant(60, 2, 100)], min_price:'100'}
const many = ['Zarkoperfume', '4160 Tuesdays', 'Amouage', 'Byredo', 'Creed', 'Diptyque', 'Ex Nihilo', 'Frederic Malle', 'Guerlain', 'Initio', 'Kilian', 'Le Labo', 'Xerjoff']
const response = data => new Response(JSON.stringify(data), {status:200, headers:{'content-type':'application/json'}})
async function waitFor(check) {
  const until = Date.now() + 4000
  while (Date.now() < until) {if (check()) return; await new Promise(resolve => setTimeout(resolve, 15))}
  assert.ok(check(), 'DOM state did not become ready')
}
function mount(path = '/', {brands = ['Creed', 'Xerjoff', 'Amouage', 'Byredo']} = {}) {
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {url:'https://accordniche.pp.ua' + path, runScripts:'outside-only', pretendToBeVisual:true})
  const window = dom.window
  window.scrollTo = () => {}
  window.fetch = async input => {
    const url = new URL(input, window.location.href)
    if (url.pathname === '/api/web/session') return response({account:{signed_in:false, has_session:false}, csrf:'a'.repeat(48)})
    if (url.pathname === '/api/public/site-config') return response({phone:'+38 (050) 123-45-67', instagram_url:'https://instagram.com/accord'})
    if (url.pathname === '/api/public/storefront') return response({hits:[aroma, plain], recommended:[], new_arrivals:[], selection:[aroma, plain], total:2, available:2, window_days:90})
    if (url.pathname === '/api/public/aromas/42') return response({item:aroma, related:[plain]})
    if (url.pathname === '/api/public/aromas') return response({items:[aroma, plain], total:2, limit:24, offset:0, brands, volumes:[2, 5], families:['Шипрові', 'Деревні'], notes:[], updated_at:new Date().toISOString()})
    return response({})
  }
  window.eval(bundle)
  return {window, document:window.document, close:() => window.close()}
}

test('home: top line with the phone, quick picks by gender and family, house ribbon', async () => {
  const app = mount('/')
  try {
    await waitFor(() => app.document.querySelector('.brand-ribbon a'))
    assert.equal(app.document.querySelector('.utility-phone').getAttribute('href'), 'tel:+380501234567')
    const tiles = [...app.document.querySelectorAll('.quick-tile')].map(a => [a.textContent.replace('→', '').trim(), a.getAttribute('href')])
    assert.deepEqual(tiles, [['Для неї', '/catalog?gender=female'], ['Для нього', '/catalog?gender=male'], ['Унісекс', '/catalog?gender=unisex']])
    assert.deepEqual([...app.document.querySelectorAll('.quick-families a')].map(a => a.getAttribute('href')), ['/catalog?family=%D0%A8%D0%B8%D0%BF%D1%80%D0%BE%D0%B2%D1%96', '/catalog?family=%D0%94%D0%B5%D1%80%D0%B5%D0%B2%D0%BD%D1%96'])
    assert.equal(app.document.querySelectorAll('.brand-ribbon a').length, 4)
    assert.ok(app.document.querySelector('.products-grid.rail'), 'home rows scroll sideways on a phone')
    assert.equal(app.document.querySelector('.service-strip'), null, 'home already explains the service in «Перед замовленням»')
  } finally {app.close()}
})

test('card: the deepest markdown in stock is a badge, the old «from» price is struck out', async () => {
  const app = mount('/')
  try {
    await waitFor(() => app.document.querySelector('.sale-badge'))
    const card = app.document.querySelector('.sale-badge').closest('.product-card')
    assert.equal(card.querySelector('.sale-badge').textContent, '−25%')
    assert.match(card.querySelector('.product-meta strong del').textContent, /120/)
    assert.equal(app.document.querySelectorAll('.sale-badge').length, 1, 'no badge without a markdown')
  } finally {app.close()}
})

test('catalog: a gender switch above the results keeps the other filters', async () => {
  const app = mount('/catalog?brand=Creed')
  try {
    await waitFor(() => app.document.querySelector('.gender-switch button'))
    const pressed = () => app.document.querySelector('.gender-switch [aria-pressed="true"]').textContent
    assert.equal(pressed(), 'Усі')
    ;[...app.document.querySelectorAll('.gender-switch button')].find(b => b.textContent === 'Для нього').click()
    await waitFor(() => app.window.location.search.includes('gender=male'))
    assert.match(app.window.location.search, /brand=Creed/)
    await waitFor(() => pressed() === 'Для нього')
    assert.ok(app.document.querySelector('.service-strip'), 'service facts above the footer')
  } finally {app.close()}
})

test('brands: from a dozen houses on, an A–Z index and letter groups, digits last', async () => {
  const app = mount('/brands', {brands:many})
  try {
    await waitFor(() => app.document.querySelector('.letter-index a'))
    const letters = [...app.document.querySelectorAll('.letter-index a')].map(a => a.textContent)
    assert.equal(letters[0], 'A'); assert.equal(letters.at(-1), '0–9')
    assert.equal(app.document.querySelector('.letter-index a').getAttribute('href'), '#letter-A')
    assert.ok(app.document.getElementById('letter-A'))
    assert.deepEqual([...app.document.querySelectorAll('#letter-X .brand-list a')].map(a => a.textContent), ['Xerjoff'])
  } finally {app.close()}
  const few = mount('/brands')
  try {
    await waitFor(() => few.document.querySelector('.brand-grid a'))
    assert.equal(few.document.querySelector('.letter-index'), null, 'a short list needs no index')
  } finally {few.close()}
})

test('product: the brand opens its aromas, discount and delivery lines next to the price', async () => {
  const app = mount('/aroma/42')
  try {
    await waitFor(() => app.document.querySelector('.detail-brand'))
    assert.equal(app.document.querySelector('.detail-brand').getAttribute('href'), '/catalog?brand=Creed')
    await waitFor(() => app.document.querySelector('.detail-off'))
    assert.equal(app.document.querySelector('.detail-off').textContent, '−25%')
    assert.match(app.document.querySelector('.detail-service').textContent, /Новою поштою/)
    assert.doesNotMatch(app.document.querySelector('.detail-service').textContent, /гаранті|оригінал|сертифік/i)
  } finally {app.close()}
})
