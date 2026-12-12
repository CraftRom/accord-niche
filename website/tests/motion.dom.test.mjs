// Mini-cart motion: it must never delay the action, never break without the
// animation APIs, and prefers-reduced-motion switches it off entirely.
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync, readdirSync} from 'node:fs'
import {JSDOM} from 'jsdom'

const assets = new URL('../dist/assets/', import.meta.url)
const bundle = readFileSync(new URL(readdirSync(assets).find(name => /^index-.*\.js$/.test(name)), assets), 'utf8')
const products = [
  {id:42,name:'Actual Aroma 2 мл',brand:'DB BRAND',gender:'unisex',volume_ml:2,price:'40',stock:4,photo_url:null,photo_endpoint:null},
  {id:43,name:'Actual Aroma 5 мл',brand:'DB BRAND',gender:'unisex',volume_ml:5,price:'75',stock:2,photo_url:null,photo_endpoint:null},
]
const aroma = {id:42,key:'db:actual',name:'Actual Aroma',brand:'DB BRAND',gender:'unisex',description:'Опис',variants:products,stock:6,min_price:'40',price_per_ml:'15',image:'',volumes:[2,5],is_new:false,is_featured:false,is_set:false,bestseller_rank:null}
const home = {hits:[aroma],recommended:[],new_arrivals:[],selection:[aroma],total:1,available:1,window_days:90}
const response = (data,status=200) => new Response(JSON.stringify(data),{status,headers:{'content-type':'application/json'}})

async function waitFor(check, message='DOM state did not become ready') {
  const until = Date.now()+4000
  while (Date.now()<until) {if (check()) return; await new Promise(resolve => setTimeout(resolve,15))}
  assert.ok(check(), message)
}

function mount({saved={}, path='/', setup=()=>{}}={}) {
  const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>',{url:'https://accordniche.pp.ua'+path,runScripts:'outside-only',pretendToBeVisual:true})
  const window = dom.window
  window.scrollTo = () => {}
  window.localStorage.setItem('accord:niche:cart', JSON.stringify(saved))
  window.fetch = async (input) => {
    const url = new URL(input, window.location.href)
    if (url.pathname==='/api/web/session') return response({account:{signed_in:false,has_session:false},csrf:'a'.repeat(48)})
    if (url.pathname==='/api/public/site-config') return response({phone:'+380501234567'})
    if (url.pathname==='/api/public/storefront') return response(home)
    if (url.pathname.startsWith('/api/public/aromas/')) return response({item:aroma,related:[]})
    if (url.pathname==='/api/public/products') return response(products.filter(p=>url.searchParams.get('ids').split(',').includes(String(p.id))))
    return response({},404)
  }
  setup(window)
  window.eval(bundle)
  return {window, document:window.document, close:()=>window.close()}
}

/** A browser with Web Animations: records what animates and lets the flight «finish». */
function withAnimations(flights) {
  return (window) => {
    window.HTMLElement.prototype.animate = function (keyframes, options) {
      const flight = {element:this, keyframes, options, onfinish:null}
      flights.push(flight)
      return flight
    }
    // jsdom has no layout: the bottle photo and the drawer thumbnail get sizes.
    window.HTMLElement.prototype.getBoundingClientRect = function () {
      const thumb = this.classList.contains('basket-thumb')
      return {left:thumb ? 900 : 100, top:thumb ? 120 : 200, width:thumb ? 80 : 400, height:thumb ? 80 : 400, right:0, bottom:thumb ? 200 : 600}
    }
  }
}
const reduced = (window) => { window.matchMedia = (q) => ({matches:q.includes('reduce'), media:q, addEventListener() {}, removeEventListener() {}}) }
const button = (document,text) => [...document.querySelectorAll('button')].find(item=>item.textContent.trim()===text)
const cart = (app) => JSON.parse(app.window.localStorage.getItem('accord:niche:cart'))

test('add to cart: the drawer opens at once and the bottle flies into its line', async () => {
  const flights = []
  const app = mount({path:'/aroma/42', setup:withAnimations(flights)})
  try {
    await waitFor(() => button(app.document,'ДОДАТИ В КОШИК'))
    button(app.document,'ДОДАТИ В КОШИК').click()
    await waitFor(() => app.document.querySelector('.basket [data-line="42"]'))
    assert.ok(!app.document.querySelector('.drawer-backdrop').classList.contains('leaving'))
    const line = app.document.querySelector('.basket [data-line="42"]')
    assert.ok(line.classList.contains('added'), 'the added line is highlighted')
    await waitFor(() => app.document.querySelector('.cart-fly'), 'the flying copy appears once the drawer is in')
    const flight = flights.find(item => item.element.classList.contains('cart-fly'))
    // centre 300,400 → centre 940,160; scale 80/400.
    assert.match(flight.keyframes.at(-1).transform, /translate\(640px, -240px\) scale\(0\.2\)/, 'lands on the line thumbnail')
    flight.onfinish()
    assert.equal(app.document.querySelector('.cart-fly'), null, 'the copy is removed after landing')
    assert.ok(line.classList.contains('landed'))
  } finally { app.close() }
})

test('closing the drawer plays the exit, then unmounts it; header open highlights nothing', async () => {
  const app = mount({saved:{42:1}})
  try {
    await waitFor(() => app.document.querySelector('.cart-button'))
    app.document.querySelector('.cart-button').click()
    await waitFor(() => app.document.querySelector('.basket [data-line="42"]'))
    assert.equal(app.document.querySelector('.basket .basket-line.added'), null)
    app.document.querySelector('[aria-label="Закрити кошик"]').click()
    await waitFor(() => app.document.querySelector('.drawer-backdrop.leaving'), 'the leaving state renders first')
    await waitFor(() => !app.document.querySelector('.basket'))
  } finally { app.close() }
})

test('removing a line animates it out before it leaves the cart', async () => {
  const app = mount({saved:{42:1, 43:1}})
  try {
    await waitFor(() => app.document.querySelector('.cart-button'))
    app.document.querySelector('.cart-button').click()
    await waitFor(() => app.document.querySelector('.basket [data-line="43"]'))
    app.document.querySelector('.basket [data-line="43"] .remove-btn').click()
    await waitFor(() => app.document.querySelector('.basket [data-line="43"].leaving'))
    assert.deepEqual(cart(app), {42:1, 43:1}, 'still in the cart while it animates')
    await waitFor(() => !app.document.querySelector('.basket [data-line="43"]'))
    assert.deepEqual(cart(app), {42:1})
  } finally { app.close() }
})

test('reduced motion: no flying copy, no exit delay, removal is immediate', async () => {
  const flights = []
  const app = mount({path:'/aroma/42', setup:(window) => { withAnimations(flights)(window); reduced(window) }})
  try {
    await waitFor(() => button(app.document,'ДОДАТИ В КОШИК'))
    button(app.document,'ДОДАТИ В КОШИК').click()
    await waitFor(() => app.document.querySelector('.basket [data-line="42"]'))
    await new Promise(resolve => setTimeout(resolve, 400))
    assert.equal(app.document.querySelector('.cart-fly'), null)
    assert.equal(flights.length, 0)
    app.document.querySelector('.basket [data-line="42"] .remove-btn').click()
    // No .leaving step: the line goes straight away.
    await waitFor(() => !app.document.querySelector('.basket [data-line="42"]'))
    assert.equal(app.document.querySelector('.basket-line.leaving'), null)
    await waitFor(() => JSON.stringify(cart(app)) === '{}')
  } finally { app.close() }
})
