import {useCallback,useEffect,useState} from 'react'
import {api} from '../api'
import {PageHeader} from '../components/page'
import {Empty,ErrorBar,Loading,useToast} from '../components/ui'
import './reviews.css'

// Aroma reviews from the website and the Mini App: publish, reject, answer.
const TABS={pending:'На перевірці',approved:'Опубліковані',rejected:'Відхилені'}
const FLAGS={stop_word:'Стоп-слово',link:'Посилання',contact:'Контакти'}
const LONGEVITY={1:'до 2 год',2:'2–4 год',3:'4–6 год',4:'6–8 год',5:'понад 8 год'}
const SILLAGE={1:'інтимний',2:'легкий',3:'помірний',4:'сильний',5:'дуже сильний'}
const date=value=>value?new Intl.DateTimeFormat('uk-UA',{dateStyle:'medium',timeStyle:'short'}).format(new Date(value)):'—'
const stars=value=>'★'.repeat(value)+'☆'.repeat(5-value)

function Review({review,onChanged}) {
  const notify=useToast()
  const [reply,setReply]=useState(review.reply||'')
  const [answering,setAnswering]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  async function act(action,message,extra={}) {
    if(action==='delete'&&!window.confirm('Видалити відгук назавжди з вітрини?'))return
    setBusy(true);setError('')
    try{await api.reviews.moderate(review.id,{action,...extra});notify(message);setAnswering(false);onChanged()}
    catch(failure){setError(failure.message)}
    finally{setBusy(false)}
  }
  const flags=(review.flags||'').split(',').filter(Boolean)
  return <article className="card review-card" aria-label={'Відгук '+review.author_name}>
    <header className="review-card-head"><div><strong>{review.product}</strong><span className="muted"> · {review.author_name} · {date(review.created_at)}</span></div>
      <span className="review-card-stars" role="img" aria-label={'Оцінка '+review.rating+' з 5'}>{stars(review.rating)}</span></header>
    <p className="review-card-meta">{review.verified?'Купував(ла) цей аромат':'Не купував(ла) у магазині'}{review.longevity?' · стійкість: '+LONGEVITY[review.longevity]:''}{review.sillage?' · шлейф: '+SILLAGE[review.sillage]:''}{flags.map(flag=><span key={flag} className="review-flag">{FLAGS[flag]||flag}</span>)}</p>
    {review.body?<p className="review-card-body">{review.body}</p>:<p className="muted">Без тексту, лише оцінка.</p>}
    {review.moderation_note&&<p className="muted">{review.moderation_note}</p>}
    {review.reply&&!answering&&<p className="review-card-reply"><strong>Відповідь магазину:</strong> {review.reply}</p>}
    <ErrorBar error={error}/>
    {answering&&<label className="review-card-answer">Відповідь магазину (бачать усі)<textarea className="input" maxLength={1000} rows={3} value={reply} onChange={event=>setReply(event.target.value)}/></label>}
    <div className="actions">
      {review.status!=='approved'&&<button className="btn" disabled={busy} onClick={()=>act('approve','Відгук опубліковано')}>Опублікувати</button>}
      {review.status!=='rejected'&&<button className="btn ghost" disabled={busy} onClick={()=>act('reject','Відгук відхилено')}>Відхилити</button>}
      {answering?<><button className="btn" disabled={busy} onClick={()=>act('reply','Відповідь збережено',{reply})}>Зберегти відповідь</button><button className="btn ghost" disabled={busy} onClick={()=>{setAnswering(false);setReply(review.reply||'')}}>Скасувати</button></>
        :<button className="btn ghost" disabled={busy} onClick={()=>setAnswering(true)}>{review.reply?'Змінити відповідь':'Відповісти'}</button>}
      <button className="btn ghost danger" disabled={busy} onClick={()=>act('delete','Відгук видалено')}>Видалити</button>
    </div>
  </article>
}

export default function Reviews() {
  const notify=useToast()
  const [status,setStatus]=useState('pending')
  const [data,setData]=useState(null)
  const [mode,setMode]=useState('')
  const [error,setError]=useState('')
  const load=useCallback(()=>api.reviews.list(status).then(setData).catch(failure=>setError(failure.message)),[status])
  useEffect(()=>{setData(null);setError('');load()},[load])
  useEffect(()=>{api.reviews.settings().then(value=>setMode(value.review_mode)).catch(()=>{})},[])
  async function saveMode(value) {
    try{const saved=await api.reviews.saveSettings({review_mode:value});setMode(saved.review_mode);notify('Правило публікації збережено')}
    catch(failure){setError(failure.message)}
  }
  return <div className="reviews-page">
    <PageHeader title="Відгуки" description="Відгуки покупців про аромати з сайту й Mini App. Стоп-слова, посилання й контакти завжди чекають перевірки; заблоковані в блозі автори не можуть писати й відгуки."/>
    <ErrorBar error={error}/>
    <label className="review-mode">Публікація<select className="input" aria-label="Правило публікації відгуків" value={mode} disabled={!mode} onChange={event=>saveMode(event.target.value)}>
      <option value="manual">Після перевірки менеджером</option>
      <option value="buyers">Покупцям аромату — одразу</option></select></label>
    <nav className="review-tabs" aria-label="Відгуки за станом">{Object.entries(TABS).map(([key,label])=><button key={key} type="button" className={'btn ghost small'+(status===key?' active':'')} aria-pressed={status===key} onClick={()=>setStatus(key)}>{label}{data?.counts?` (${data.counts[key]})`:''}</button>)}</nav>
    {!data?<Loading/>:data.items.length===0?<Empty title={status==='pending'?'Немає відгуків на перевірці':'Тут поки порожньо'}/>
      :data.items.map(review=><Review key={review.id+':'+review.status+':'+review.reply} review={review} onChanged={load}/>)}
  </div>
}
