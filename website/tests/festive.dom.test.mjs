// Новорічне оформлення: сніг лише в сезон (site-config.festive), прихований від читачів
// екрана, без падіння при «менше анімації», сніжок під мишкою тане з 40–60 % висоти кнопки.
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync, readdirSync} from 'node:fs'
import {JSDOM} from 'jsdom'

const assets = new URL('../dist/assets/', import.meta.url)
const bundle = readFileSync(new URL(readdirSync(assets).find(name => /^index-.*\.js$/.test(name)), assets), 'utf8')
const response = (data, status = 200) => new Response(JSON.stringify(data), {status, headers: {'content-type': 'application/json'}})
const home = {hits: [], recommended: [], new_arrivals: [], selection: [], total: 0, available: 0, window_days: 90}

async function waitFor(check, message = 'DOM state did not become ready') {
  const until = Date.now() + 4000
  while (Date.now() < until) { if (check()) return; await new Promise(resolve => setTimeout(resolve, 15)) }
  assert.ok(check(), message)
}

function mount({festive, setup = () => {}}) {
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {url: 'https://accordniche.pp.ua/', runScripts: 'outside-only', pretendToBeVisual: true})
  const window = dom.window
  window.scrollTo = () => {}
  window.fetch = async (input) => {
    const url = new URL(input, window.location.href)
    if (url.pathname === '/api/web/session') return response({account: {signed_in: false, has_session: false}, csrf: 'a'.repeat(48)})
    if (url.pathname === '/api/public/site-config') return response({festive})
    if (url.pathname === '/api/public/storefront') return response(home)
    return response({}, 404)
  }
  setup(window)
  window.eval(bundle)
  return {window, document: window.document, close: () => window.close()}
}
const html = (app) => app.document.documentElement

test('in season the site gets falling snow that screen readers skip, and the drawings as CSS variables', async () => {
  const app = mount({festive: true})
  try {
    await waitFor(() => app.document.querySelector('.snow') && html(app).classList.contains('festive'), 'snow did not appear')
    const snow = app.document.querySelector('.snow')
    assert.equal(snow.getAttribute('aria-hidden'), 'true')
    assert.ok(snow.querySelectorAll('i').length >= 18)
    assert.match(snow.querySelector('i').getAttribute('style'), /--duration: [\d.]+s/)
    for (const name of ['--snow-cap', '--snow-ball', '--snow-drift']) assert.match(html(app).style.getPropertyValue(name), /^url\("data:image\/svg\+xml,/, name)
  } finally { app.close() }
})

test('no snow outside the season', async () => {
  const app = mount({festive: false})
  try {
    await waitFor(() => app.document.querySelector('.footer'))
    await new Promise(resolve => setTimeout(resolve, 100))
    assert.equal(app.document.querySelector('.snow'), null)
    assert.ok(!html(app).classList.contains('festive'))
    assert.equal(html(app).style.getPropertyValue('--snow-cap'), '')
  } finally { app.close() }
})

test('visitors who asked for less motion get no falling snow, only the static decorations', async () => {
  const setup = (window) => { window.matchMedia = (query) => ({matches: query.includes('reduce'), media: query, addEventListener() {}, removeEventListener() {}}) }
  const app = mount({festive: true, setup})
  try {
    await waitFor(() => html(app).classList.contains('festive'))
    assert.equal(app.document.querySelector('.snow'), null)
  } finally { app.close() }
})

test('hovering a button lets fine snow fall from under its snow, each flake fading from its own 40–60 % line', async () => {
  const app = mount({festive: true})
  try {
    await waitFor(() => app.document.querySelector('.snow') && app.document.querySelector('.btn'))
    const button = app.document.querySelector('.btn')
    button.getBoundingClientRect = () => ({left: 10, top: 20, width: 200, height: 47, right: 210, bottom: 67})
    // Слухач ставиться в ефекті після першого малювання — наводимо, доки шар не зʼявиться.
    await waitFor(() => {
      button.dispatchEvent(new app.window.MouseEvent('pointerover', {bubbles: true}))
      return app.document.querySelector('.btn-flurry')
    }, 'flurry did not appear')
    const lanes = [...app.document.querySelectorAll('.btn-flurry span')]
    assert.ok(lanes.length >= 4 && lanes.length <= 16, 'сніжок рідкий')
    for (const lane of lanes) {
      const fade = Number(lane.getAttribute('style').match(/--fade: (\d+)%/)[1])
      assert.ok(fade >= 40 && fade <= 60, `fade ${fade}`)
    }
    button.dispatchEvent(new app.window.MouseEvent('pointerout', {bubbles: true, relatedTarget: app.document.body}))
    await waitFor(() => !app.document.querySelector('.btn-flurry'), 'flurry did not stop')
  } finally { app.close() }
})

test('festive styles live only on the page in season, never in the first stylesheet', async () => {
  const css = readdirSync(assets).filter(name => name.endsWith('.css')).map(name => readFileSync(new URL(name, assets), 'utf8')).join('')
  assert.doesNotMatch(css, /\.snow\b|btn-flurry|snow-cap/)
  const app = mount({festive: true})
  try {
    await waitFor(() => app.document.getElementById('festive-style'))
    assert.match(app.document.getElementById('festive-style').textContent, /\.festive \.btn::before/)
  } finally { app.close() }
})

test('snow falls only in the top of the screen: full to 40 %, melting by 60 %, none below; flake size follows the screen', async () => {
  const app = mount({festive: true})
  try {
    await waitFor(() => app.document.getElementById('festive-style'), 'festive styles missing')
    const css = app.document.getElementById('festive-style').textContent
    assert.match(css, /\.snow\{[^}]*height:60vh;[^}]*--flake:clamp\([^}]*mask-image:linear-gradient\(to bottom,#000 66\.6%,transparent 100%\)/)
    assert.match(css, /calc\(60vh \+ 24px\)/)
    assert.match(app.document.querySelector('.snow i').getAttribute('style'), /--k: [\d.]+/)
    // Кулька не гойдається безкінечно й не заходить на текст кнопки.
    assert.match(css, /animation:ball-settle /)
    assert.doesNotMatch(css, /ball-swing|infinite alternate\}@keyframes ball/)
    assert.match(css, /\.festive \.btn\.primary\{padding-right:max\(32px/)
  } finally { app.close() }
})

test('visitors can stop the falling snow from the footer, and the choice is remembered', async () => {
  const app = mount({festive: true})
  try {
    const toggle = () => app.document.querySelector('.footer .snow-toggle')
    await waitFor(() => app.document.querySelector('.snow') && toggle(), 'no snow switch in the footer')
    assert.equal(toggle().textContent, 'Вимкнути сніг')
    toggle().click()
    await waitFor(() => !app.document.querySelector('.snow'), 'snow kept falling')
    assert.ok(html(app).classList.contains('snow-off') && html(app).classList.contains('festive'), 'static snow stays')
    assert.equal(app.window.localStorage.getItem('accord.snow'), 'off')
    assert.equal(toggle().textContent, 'Увімкнути сніг')
    toggle().click()
    await waitFor(() => app.document.querySelector('.snow'), 'snow did not come back')
    assert.equal(app.window.localStorage.getItem('accord.snow'), null)
  } finally { app.close() }
})

test('no snow switch outside the season', async () => {
  const app = mount({festive: false})
  try {
    await waitFor(() => app.document.querySelector('.footer'))
    await new Promise(resolve => setTimeout(resolve, 100))
    assert.equal(app.document.querySelector('.snow-toggle'), null)
  } finally { app.close() }
})
