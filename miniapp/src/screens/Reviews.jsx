import { useEffect, useState } from 'react'
import { api } from '../api'
import { Field } from '../fields'
import { notify } from '../telegram'

// Aroma reviews in the Mini App: average, the latest reviews and the form.
// Same data and moderation as on the website.
const LONGEVITY = { 1: 'до 2 год', 2: '2–4 год', 3: '4–6 год', 4: '6–8 год', 5: 'понад 8 год' }
const SILLAGE = { 1: 'інтимний', 2: 'легкий', 3: 'помірний', 4: 'сильний', 5: 'дуже сильний' }

function reviewsWord(count) {
  const tens = count % 100, ones = count % 10
  if (tens >= 11 && tens <= 14) return 'відгуків'
  return ones === 1 ? 'відгук' : ones >= 2 && ones <= 4 ? 'відгуки' : 'відгуків'
}
const stars = (value) => '★'.repeat(value) + '☆'.repeat(5 - value)
// An unexpected answer (old API, proxy page) must not break the product page.
const valid = (data) => data && Array.isArray(data.items) && Number.isFinite(data.total) ? data : null

export function Reviews({ productId }) {
  const [page, setPage] = useState(null)
  const [mine, setMine] = useState(null)
  const [form, setForm] = useState({ rating: 0, longevity: '', sillage: '', body: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    setPage(null); setMine(null)
    api.reviews.list(productId).then((data) => live && setPage(valid(data))).catch(() => {})
    api.reviews.mine(productId).then((data) => live && setMine(data && typeof data === 'object' && !Array.isArray(data) ? data : { review: null })).catch(() => live && setMine({ review: null }))
    return () => { live = false }
  }, [productId])
  const more = async () => {
    setBusy(true)
    try { const data = valid(await api.reviews.list(productId, page.items.length)); if (data) setPage((old) => ({ ...old, items: [...old.items, ...data.items] })) }
    catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const submit = async (event) => {
    event.preventDefault()
    if (!form.rating) { setError('Оберіть оцінку від 1 до 5.'); return }
    setBusy(true); setError('')
    try {
      const review = await api.reviews.add(productId, { rating: form.rating, body: form.body,
        longevity: form.longevity ? Number(form.longevity) : null, sillage: form.sillage ? Number(form.sillage) : null })
      setMine((old) => ({ ...old, review })); notify('success')
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const set = (key, value) => setForm((old) => ({ ...old, [key]: value }))
  return <section className="detail-copy reviews" aria-labelledby="reviews-title">
    <h2 id="reviews-title">Відгуки</h2>
    {page && page.total > 0 && <p className="reviews-average"><strong>{page.average.toFixed(1).replace('.', ',')}</strong> з 5 · {page.total} {reviewsWord(page.total)}
      {page.longevity ? ` · стійкість ${LONGEVITY[Math.round(page.longevity)]}` : ''}{page.sillage ? ` · шлейф ${SILLAGE[Math.round(page.sillage)]}` : ''}</p>}
    {page && page.total === 0 && <p className="hint">Відгуків ще немає — будьте першими.</p>}
    {page?.items.map((review) => <article key={review.id} className="review">
      <p className="review-head"><strong>{review.author_name}</strong> <span className="review-stars" role="img" aria-label={`Оцінка ${review.rating} з 5`}>{stars(review.rating)}</span></p>
      {review.verified && <p className="review-badge">Купив(ла) в ACCORD NICHE</p>}
      <p className="hint">{new Date(review.created_at).toLocaleDateString('uk-UA')}{review.volume_ml ? ` · ${review.volume_ml} мл` : ''}{review.longevity ? ` · стійкість: ${LONGEVITY[review.longevity]}` : ''}{review.sillage ? ` · шлейф: ${SILLAGE[review.sillage]}` : ''}</p>
      {review.body && <p className="review-body">{review.body}</p>}
      {review.reply && <p className="review-reply"><strong>ACCORD NICHE:</strong> {review.reply}</p>}
    </article>)}
    {page && page.items.length < page.total && <button className="secondary" disabled={busy} onClick={more}>Показати ще</button>}
    {mine?.review ? <p className="hint" role="status">{mine.review.status === 'approved' ? 'Ваш відгук опубліковано. Дякуємо!' : mine.review.status === 'rejected' ? 'Ваш відгук не пройшов модерацію.' : 'Дякуємо! Відгук з’явиться після перевірки менеджером.'}</p>
      : mine && <form className="review-form" onSubmit={submit}>
        <h3>Ваш відгук</h3>
        <fieldset className="review-rating"><legend>Оцінка</legend>
          {[1, 2, 3, 4, 5].map((value) => <label key={value} className={form.rating >= value ? 'is-on' : ''}>
            <input type="radio" name="review-rating" value={value} checked={form.rating === value} onChange={() => set('rating', value)} />
            <span aria-hidden="true">{form.rating >= value ? '★' : '☆'}</span><span className="sr-only">{value} з 5</span></label>)}
        </fieldset>
        <label className="review-field">Стійкість<select className="input" value={form.longevity} onChange={(event) => set('longevity', event.target.value)}><option value="">Не вказувати</option>{Object.entries(LONGEVITY).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label className="review-field">Шлейф<select className="input" value={form.sillage} onChange={(event) => set('sillage', event.target.value)}><option value="">Не вказувати</option>{Object.entries(SILLAGE).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <label className="review-field" htmlFor="review-body">Враження</label>
        <Field id="review-body" multiline maxLength={2000} value={form.body} onChange={(event) => set('body', event.target.value)} placeholder="Як аромат розкривається, кому пасує" />
        {mine.verified && <p className="hint">Ви купували цей аромат у нас — відгук буде позначено.</p>}
        {error && <div className="banner warn" role="alert">{error}</div>}
        <button className="primary" disabled={busy}>Надіслати відгук</button>
      </form>}
  </section>
}
