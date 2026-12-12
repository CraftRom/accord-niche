// Сторінка одного замовлення /order/<номер>: давнє замовлення має статус,
// склад, доставку й кнопки так само, як нове; чуже — «не знайдено».
import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync,readdirSync} from 'node:fs'
import {JSDOM} from 'jsdom'

const assets=new URL('../dist/assets/',import.meta.url)
const bundle=readFileSync(new URL(readdirSync(assets).find(name=>/^index-.*\.js$/.test(name)),assets),'utf8')
const response=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'content-type':'application/json'}})
async function waitFor(check,message='page did not become ready'){const until=Date.now()+4000;while(Date.now()<until){if(check())return;await new Promise(resolve=>setTimeout(resolve,15))}assert.ok(check(),message)}
const detail={id:7,status:'accepted',status_label:'Прийнято',status_source:'local',total:'270.00',subtotal:'300.00',discount:'30.00',bonus_used:'0',
  created_at:'2025-01-10T09:00:00Z',tracking_number:'20450000000001',operator_name:'Олена',can_cancel:true,can_pay:false,
  items:[{name:'Creed Aventus 5 мл',qty:2,price:'150.00'}],contact_name:'Шевченко Тарас Григорович',contact_phone:'+380501112233',
  city:'Київ',address:'Відділення №1',delivery_method:'warehouse',payment_method:'cod'}

function mount({path='/order/7',session=true,found=true}={}){
  const dom=new JSDOM('<html><body><div id="root"></div></body></html>',{url:'https://accordniche.pp.ua'+path,runScripts:'outside-only',pretendToBeVisual:true})
  const window=dom.window,calls=[]
  let cancelled=false
  window.scrollTo=()=>{};window.confirm=()=>true
  window.fetch=async(input,options={})=>{
    const url=new URL(input,window.location.href);calls.push([options.method||'GET',url.pathname])
    if(url.pathname==='/api/web/session')return response({account:{has_session:session,signed_in:false,account_key:'guest'},csrf:'a'.repeat(48)})
    if(url.pathname==='/api/public/site-config')return response({})
    if(url.pathname==='/api/web/orders/7/cancel'){cancelled=true;return response({cancelled:true})}
    if(url.pathname==='/api/web/orders/7')return found?response(cancelled?{...detail,status:'cancelled',can_cancel:false}:detail):response({detail:'Замовлення не знайдено'},404)
    if(url.pathname==='/api/web/orders')return response({items:[{...detail,id:7}],has_more:false})
    if(url.pathname==='/api/web/profile')return response({orders_count:1,bonus_balance:0})
    return response({},404)
  }
  window.eval(bundle)
  return {window,document:window.document,calls,close:()=>window.close()}
}

test('an old order shows status, items, totals, delivery and tracking',async()=>{
  const app=mount()
  try{
    await waitFor(()=>app.document.querySelector('.order-page h1')?.textContent.includes('№7')&&app.document.querySelector('.order-page-items'))
    const text=app.document.querySelector('.order-page').textContent
    assert.match(text,/Прийнято/)
    assert.match(text,/Creed Aventus 5 мл × 2/)
    assert.match(text,/Знижка/)
    assert.match(text,/20450000000001/)
    assert.match(text,/Шевченко Тарас Григорович/)
    assert.match(text,/Нова пошта — відділення/)
    assert.match(text,/Оплата при отриманні/)
    assert.match(text,/Олена/)
  }finally{app.close()}
})

test('cancelling from the order page asks the server and refreshes the status',async()=>{
  const app=mount()
  try{
    await waitFor(()=>[...app.document.querySelectorAll('button')].some(b=>b.textContent==='Скасувати замовлення'))
    ;[...app.document.querySelectorAll('button')].find(b=>b.textContent==='Скасувати замовлення').click()
    await waitFor(()=>app.document.querySelector('.status-chip.off'))
    assert.ok(app.calls.some(([method,path])=>method==='POST'&&path==='/api/web/orders/7/cancel'))
    assert.ok(![...app.document.querySelectorAll('button')].some(b=>b.textContent==='Скасувати замовлення'))
  }finally{app.close()}
})

test('a foreign or missing order says «not found» without details',async()=>{
  const app=mount({found:false})
  try{
    await waitFor(()=>/не знайдено/.test(app.document.querySelector('.order-page')?.textContent||''))
    assert.equal(app.document.querySelector('.order-page-items'),null)
  }finally{app.close()}
})

test('the order history links to the order page',async()=>{
  const app=mount({path:'/profile'})
  try{
    await waitFor(()=>app.document.querySelector('.order-open'))
    app.document.querySelector('.order-open').click()
    await waitFor(()=>app.window.location.pathname==='/order/7'&&app.document.querySelector('.order-page-items'))
  }finally{app.close()}
})
