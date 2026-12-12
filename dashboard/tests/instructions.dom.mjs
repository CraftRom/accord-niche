// «Інструкції»: розділи за роллю, ?topic= з інших сторінок, пошук за формами слова.
import test from 'node:test'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
import {readFileSync} from 'node:fs'
import {build} from 'esbuild'
import {JSDOM} from 'jsdom'

const root=fileURLToPath(new URL('../',import.meta.url))
const app=`
import React from 'react';import {createRoot} from 'react-dom/client';import {MemoryRouter,useLocation} from 'react-router-dom';
import Instructions from './src/pages/Instructions';import {setSession} from './src/api';
setSession({role:window.__ROLE,csrf_token:'x'})
function Where(){const l=useLocation();return <output data-where="1">{l.pathname+l.search}</output>}
createRoot(document.getElementById('root')).render(<MemoryRouter initialEntries={[window.__ENTRY]}><Instructions/><Where/></MemoryRouter>)`
const bundle=(await build({stdin:{contents:app,resolveDir:root,loader:'jsx'},bundle:true,write:false,format:'iife',jsx:'automatic',loader:{'.css':'empty'},define:{'import.meta.env.VITE_API_URL':'""','process.env.NODE_ENV':'"test"'}})).outputFiles[0].text
const {GUIDES,guidesFor,searchGuides}=await import('../src/guides.js')

async function render(role,entry='/instructions'){
  const dom=new JSDOM('<div id="root"></div>',{url:'https://dashboard.example.test/',runScripts:'outside-only',pretendToBeVisual:true})
  dom.window.__ROLE=role;dom.window.__ENTRY=entry
  dom.window.requestAnimationFrame=(fn)=>setTimeout(fn,0)
  dom.window.eval(bundle)
  const until=Date.now()+3000
  while(!dom.window.document.querySelector('#guide-title')&&Date.now()<until)await new Promise(r=>setTimeout(r,10))
  return dom
}
const tick=()=>new Promise(r=>setTimeout(r,30))
const topics=(dom)=>[...dom.window.document.querySelectorAll('.guide-nav-item')].map(n=>n.dataset.topic)
const title=(dom)=>dom.window.document.querySelector('#guide-title').textContent
function type(dom,input,value){
  const setter=Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype,'value').set
  setter.call(input,value);input.dispatchEvent(new dom.window.Event('input',{bubbles:true}))
}

test('every page help link points at an existing topic',()=>{
  const keys=new Set(GUIDES.map(g=>g.key))
  const pages=['Overview','Orders','Customers','Support','Catalog','Promos','Broadcasts','Settings','Operators']
  for(const name of pages){
    const code=readFileSync(new URL(`../src/pages/${name}.jsx`,import.meta.url),'utf8')
    const used=[...code.matchAll(/help="([\w-]+)"|HelpLink topic="([\w-]+)"/g)].map(m=>m[1]||m[2])
    assert.ok(used.length,`${name} links to its instruction`)
    for(const key of used)assert.ok(keys.has(key),`${name}: unknown topic ${key}`)
  }
})

test('every section has a group, an icon and headed blocks',()=>{
  for(const g of GUIDES){
    assert.ok(g.group&&g.icon&&g.title&&g.lead,g.key)
    assert.ok(g.blocks.length>0&&g.blocks.every(b=>b.h),g.key)
  }
})

test('sections follow the role: manager, administrator, system administrator',()=>{
  const manager=guidesFor({admin:false,sysadmin:false}).map(g=>g.key)
  const admin=guidesFor({admin:true,sysadmin:false}).map(g=>g.key)
  const sys=guidesFor({admin:true,sysadmin:true}).map(g=>g.key)
  for(const k of ['operators','website','promos','broadcasts','settings','backups','logs'])assert.ok(!manager.includes(k),k)
  assert.ok(admin.includes('operators')&&admin.includes('promos')&&!admin.includes('backups')&&!admin.includes('logs'))
  assert.equal(sys.length,GUIDES.length)
  assert.ok(manager.includes('catalog')&&manager.includes('sku')&&manager.includes('support')&&manager.includes('customers'))
})

test('the page opens the requested topic and falls back when the role cannot see it',async()=>{
  let dom=await render('operator','/instructions?topic=support')
  try{
    assert.equal(title(dom),'Підтримка')
    assert.ok(!topics(dom).includes('backups'))
  }finally{dom.window.close()}
  dom=await render('operator','/instructions?topic=backups')
  try{assert.equal(title(dom),GUIDES[0].title)}finally{dom.window.close()}
  dom=await render('admin','/instructions?topic=logs')
  try{assert.equal(title(dom),'Журнал');assert.match(dom.window.document.body.textContent,/requestId/)}finally{dom.window.close()}
})

test('navigation updates the address, search finds word forms and jumps to the block',async()=>{
  const dom=await render('shop_admin')
  const doc=dom.window.document
  try{
    doc.querySelector('[data-topic="promos"]').click();await tick()
    assert.equal(title(dom),'Промокоди')
    assert.equal(doc.querySelector('[data-where]').textContent,'/instructions?topic=promos')
    type(dom,doc.querySelector('input[aria-label="Пошук в інструкції"]'),'накладна');await tick()
    const hits=[...doc.querySelectorAll('.guide-hit')]
    assert.ok(hits.some(h=>h.textContent.includes('Накладна (ТТН)')),'«накладна» finds «Накладна (ТТН)»')
    hits.find(h=>h.textContent.includes('Накладна (ТТН)')).click();await tick()
    assert.equal(title(dom),'Замовлення')
    assert.equal(doc.querySelector('[data-where]').textContent,'/instructions?topic=orders')
  }finally{dom.window.close()}
  assert.equal(searchGuides(guidesFor({admin:false,sysadmin:false}),'x').length,0)
})

test('SKU decoder matches the server check digit and explains a typo',async()=>{
  const {checkDigit,decodeSku}=await import('../src/skuCode.js')
  // backend/shop/services/sku.py: build(12, 4571) == "A-0012-004571-4"
  assert.equal(checkDigit('0012004571'),4)
  assert.equal(decodeSku(' a 0012 004571 4 ')?.canonical,'A-0012-004571-4')
  assert.equal(decodeSku('ELF-CREE-G452A25H'),null)
  const dom=await render('operator','/instructions?topic=sku')
  const doc=dom.window.document
  try{
    assert.equal(title(dom),'Артикули (SKU)')
    const input=doc.querySelector('input[aria-label="Артикул для перевірки"]')
    assert.match(doc.querySelector('.sku-verdict').textContent,/коректний/)
    type(dom,input,'A-0012-004571-7');await tick()
    assert.match(doc.querySelector('.sku-verdict').textContent,/має бути 4/)
    type(dom,input,'ELF-CREE-G452A25H');await tick()
    assert.match(doc.querySelector('.sku-verdict').textContent,/не стандарт/)
  }finally{dom.window.close()}
})
