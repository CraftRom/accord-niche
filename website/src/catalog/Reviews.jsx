import { useEffect, useState } from 'react'
import { SiteLink } from '../router'

// Aroma reviews: average, distribution, longevity and sillage, the list and
// the form. Shown on the aroma page; Google reads the average from JSON-LD.
export const LONGEVITY = {1: 'до 2 год', 2: '2–4 год', 3: '4–6 год', 4: '6–8 год', 5: 'понад 8 год'}
export const SILLAGE = {1: 'інтимний', 2: 'легкий', 3: 'помірний', 4: 'сильний', 5: 'дуже сильний'}

export function reviewsWord(count) {
  const tens = count % 100, ones = count % 10
  if (tens >= 11 && tens <= 14) return 'відгуків'
  return ones === 1 ? 'відгук' : ones >= 2 && ones <= 4 ? 'відгуки' : 'відгуків'
}
const decimal = value => String(value).replace('.', ',')
const stars = value => '★'.repeat(value) + '☆'.repeat(5 - value)
const PAGE = 10
// An unexpected answer must not break the aroma page.
const valid = data => data && Array.isArray(data.items) && Number.isFinite(data.total) ? data : null

function ReviewForm({productId, shop, go, onSent}) {
  const [state, setState] = useState({loading: true})
  const [form, setForm] = useState({rating: 0, longevity: '', sillage: '', body: ''})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const signedIn = Boolean(shop?.account?.signed_in)
  useEffect(() => {
    if (!signedIn) { setState({loading: false}); return }
    let live = true
    shop.request('/aromas/' + productId + '/reviews/mine').then(data => { if (live) setState({loading: false, ...(data && typeof data === 'object' && !Array.isArray(data) ? data : {})}) }).catch(() => live && setState({loading: false}))
    return () => { live = false }
  }, [productId, signedIn])
  if (!signedIn) return <p className="review-note">Щоб залишити відгук, увійдіть у <SiteLink to="/profile" onNavigate={go}>профіль</SiteLink>.</p>
  if (state.loading) return null
  if (state.review) return <p className="review-note" role="status">{state.review.status === 'approved' ? 'Дякуємо! Ваш відгук опубліковано.' : state.review.status === 'rejected' ? 'Ваш відгук не пройшов модерацію.' : 'Дякуємо! Ваш відгук з’явиться після перевірки менеджером.'}</p>
  async function submit(event) {
    event.preventDefault()
    if (!form.rating) { setError('Оберіть оцінку від 1 до 5.'); return }
    setBusy(true); setError('')
    try {
      const review = await shop.request('/aromas/' + productId + '/reviews', 'POST', {rating: form.rating,
        longevity: form.longevity ? Number(form.longevity) : null, sillage: form.sillage ? Number(form.sillage) : null, body: form.body})
      setState({loading: false, review})
      onSent(review)
    } catch (failure) { setError(failure.message || 'Не вдалося надіслати відгук.') } finally { setBusy(false) }
  }
  const set = (key, value) => setForm(old => ({...old, [key]: value}))
  return <form className="review-form" onSubmit={submit}>
    <h3>Ваш відгук</h3>
    <fieldset className="review-stars"><legend>Оцінка</legend>
      {[1, 2, 3, 4, 5].map(value => <label key={value} className={form.rating >= value ? 'is-on' : ''}><input type="radio" name="rating" value={value} checked={form.rating === value} onChange={() => set('rating', value)}/><span aria-hidden="true">{form.rating >= value ? '★' : '☆'}</span><span className="sr-only">{value} з 5</span></label>)}
    </fieldset>
    <div className="review-form-row">
      <label>Стійкість<select value={form.longevity} onChange={event => set('longevity', event.target.value)}><option value="">Не вказувати</option>{Object.entries(LONGEVITY).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
      <label>Шлейф<select value={form.sillage} onChange={event => set('sillage', event.target.value)}><option value="">Не вказувати</option>{Object.entries(SILLAGE).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
    </div>
    <label>Враження<textarea maxLength={2000} rows={4} value={form.body} onChange={event => set('body', event.target.value)} placeholder="Як аромат розкривається, на який сезон, кому пасує"/></label>
    {state.verified && <p className="review-note">Ви купували цей аромат у нас — відгук буде позначено.</p>}
    {error && <p className="review-error" role="alert">{error}</p>}
    <button className="btn primary" disabled={busy}>НАДІСЛАТИ ВІДГУК</button>
  </form>
}

export function Reviews({productId, shop, go}) {
  const [page, setPage] = useState(null)
  const [more, setMore] = useState(false)
  useEffect(() => {
    let live = true
    setPage(null)
    fetch('/api/public/aromas/' + productId + '/reviews?limit=' + PAGE, {cache: 'no-store'})
      .then(response => response.ok ? response.json() : null).then(data => live && setPage(valid(data))).catch(() => {})
    return () => { live = false }
  }, [productId])
  async function loadMore() {
    setMore(true)
    try {
      const response = await fetch('/api/public/aromas/' + productId + '/reviews?limit=' + PAGE + '&offset=' + page.items.length, {cache: 'no-store'})
      if (response.ok) { const data = valid(await response.json()); if (data) setPage(old => ({...old, items: [...old.items, ...data.items]})) }
    } finally { setMore(false) }
  }
  return <section className="reviews shell" aria-labelledby="reviews-title">
    <h2 id="reviews-title" className="section-heading">Відгуки</h2>
    {page && page.total > 0 && <div className="reviews-summary">
      <p className="reviews-average"><strong>{decimal(page.average.toFixed(1))}</strong> з 5 · {page.total} {reviewsWord(page.total)}</p>
      <ul className="reviews-bars" aria-label="Розподіл оцінок">{Object.entries(page.distribution).map(([star, count]) => <li key={star}><span>{star} ★</span><span className="reviews-bar"><span style={{width: (page.total ? count / page.total * 100 : 0) + '%'}}/></span><span>{count}</span></li>)}</ul>
      {(page.longevity || page.sillage) && <p className="review-note">{page.longevity && <>Стійкість у середньому: {LONGEVITY[Math.round(page.longevity)]}. </>}{page.sillage && <>Шлейф: {SILLAGE[Math.round(page.sillage)]}.</>}</p>}
    </div>}
    {page && page.total === 0 && <p className="review-note">Відгуків ще немає — будьте першими.</p>}
    {page?.items.length > 0 && <ul className="reviews-list">{page.items.map(review => <li key={review.id}>
      <p className="review-head"><strong>{review.author_name}</strong> <span className="review-stars-static" role="img" aria-label={'Оцінка ' + review.rating + ' з 5'}>{stars(review.rating)}</span>{review.verified && <span className="review-badge">Купив(ла) в ACCORD NICHE</span>}</p>
      <p className="review-meta">{new Date(review.created_at).toLocaleDateString('uk-UA')}{review.volume_ml ? ' · ' + review.volume_ml + ' мл' : ''}{review.longevity ? ' · стійкість: ' + LONGEVITY[review.longevity] : ''}{review.sillage ? ' · шлейф: ' + SILLAGE[review.sillage] : ''}</p>
      {review.body && <p className="review-body">{review.body}</p>}
      {review.reply && <p className="review-reply"><strong>ACCORD NICHE:</strong> {review.reply}</p>}
    </li>)}</ul>}
    {page && page.items.length < page.total && <button type="button" className="btn outline" disabled={more} onClick={loadMore}>ПОКАЗАТИ ЩЕ</button>}
    <ReviewForm productId={productId} shop={shop} go={go} onSent={() => {}}/>
  </section>
}
