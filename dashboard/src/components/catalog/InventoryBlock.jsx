import { useEffect, useState } from 'react'
import { api } from '../../api'
import { ErrorBar, Field, useToast } from '../ui'

// «Облік у мл»: one bottle serves every volume of the aroma. Receiving a bottle
// turns it on; the stock of 2/5/10 ml is then computed from the millilitres.
const money = (value) => value == null ? '—' : Number(value).toLocaleString('uk-UA', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' ₴'
const KINDS = { receipt: 'Надійшов флакон', writeoff: 'Списання', disabled: 'Облік вимкнено' }
const date = (value) => new Intl.DateTimeFormat('uk-UA', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))

export default function InventoryBlock({ productId, onChanged }) {
  const notify = useToast()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [receipt, setReceipt] = useState({ ml: '', cost: '', label: '' })
  const [writeOff, setWriteOff] = useState({ ml: '', label: '' })
  const valid = (value) => value && Array.isArray(value.skus) && Array.isArray(value.moves) ? value : null
  const load = () => api.inventory.get(productId).then((value) => { setData(valid(value)); if (!valid(value)) setError('Не вдалося прочитати облік флакона') }).catch((failure) => setError(failure.message))
  useEffect(() => { load() }, [productId])
  async function run(action, message) {
    setBusy(true); setError('')
    try { const value = valid(await action()); if (value) setData(value); notify(message); onChanged?.() } catch (failure) { setError(failure.message) } finally { setBusy(false) }
  }
  if (!data) return <section className="card catalog-inventory" aria-label="Облік у мл"><h2>Флакон і собівартість</h2><ErrorBar error={error} /></section>
  const margin = (sku) => sku.cost == null || !Number(sku.price) ? '—' : Math.round((Number(sku.price) - Number(sku.cost)) / Number(sku.price) * 100) + ' %'
  return <section className="card catalog-inventory" aria-label="Облік у мл">
    <h2>Флакон і собівартість</h2>
    <p className="muted">{data.enabled
      ? <>У флаконах: <strong>{data.ml} мл</strong>{data.cost_per_ml ? <> · {money(data.cost_per_ml)} за 1 мл</> : ' · ціну закупівлі не вказано'}. Залишки всіх обʼємів рахуються з мілілітрів і змінюються разом із кожним замовленням.</>
      : 'Облік у мл вимкнено: кожен обʼєм має свій залишок. Додайте флакон, щоб рахувати всі обʼєми з одного флакона й отримати собівартість.'}</p>
    <ErrorBar error={error} />
    <div className="catalog-inventory-scroll"><table className="catalog-inventory-table"><thead><tr><th>Обʼєм</th><th>Залишок</th><th>Ціна</th><th>Собівартість</th><th>Маржа</th></tr></thead>
      <tbody>{data.skus.map((sku) => <tr key={sku.id}><td>{sku.volume_ml ? sku.volume_ml + ' мл' : sku.name}</td><td>{sku.stock} шт.</td><td>{money(sku.price)}</td><td>{money(sku.cost)}</td><td>{margin(sku)}</td></tr>)}</tbody></table></div>
    <form className="catalog-inventory-form" onSubmit={(event) => { event.preventDefault(); run(() => api.inventory.receive(productId, { ml: Number(receipt.ml), cost: receipt.cost === '' ? null : receipt.cost, label: receipt.label }), 'Флакон додано').then(() => setReceipt({ ml: '', cost: '', label: '' })) }}>
      <h3>Надійшов флакон</h3>
      <div className="grid k3">
        <Field label="Обʼєм флакона, мл"><input className="input" aria-label="Обʼєм флакона, мл" type="number" min="1" max="100000" required value={receipt.ml} onChange={(e) => setReceipt({ ...receipt, ml: e.target.value })} /></Field>
        <Field label="Ціна закупівлі, ₴" hint="Для собівартості; можна не вказувати"><input className="input" aria-label="Ціна закупівлі" type="number" min="0" step="0.01" value={receipt.cost} onChange={(e) => setReceipt({ ...receipt, cost: e.target.value })} /></Field>
        <Field label="Примітка"><input className="input" aria-label="Примітка до флакона" maxLength={200} value={receipt.label} onChange={(e) => setReceipt({ ...receipt, label: e.target.value })} placeholder="Партія, постачальник" /></Field>
      </div>
      <button className="btn" disabled={busy}>Додати флакон</button>
    </form>
    {data.enabled && <form className="catalog-inventory-form" onSubmit={(event) => { event.preventDefault(); run(() => api.inventory.writeOff(productId, { ml: Number(writeOff.ml), label: writeOff.label }), 'Списано').then(() => setWriteOff({ ml: '', label: '' })) }}>
      <h3>Списати мілілітри</h3>
      <div className="grid k2">
        <Field label="Скільки мл"><input className="input" aria-label="Списати мл" type="number" min="1" max={data.ml || 1} required value={writeOff.ml} onChange={(e) => setWriteOff({ ...writeOff, ml: e.target.value })} /></Field>
        <Field label="Причина"><input className="input" aria-label="Причина списання" maxLength={200} value={writeOff.label} onChange={(e) => setWriteOff({ ...writeOff, label: e.target.value })} placeholder="Тестер, пролито, перерахунок" /></Field>
      </div>
      <div className="actions"><button className="btn ghost" disabled={busy}>Списати</button>
        <button type="button" className="btn ghost danger" disabled={busy} onClick={() => window.confirm('Вимкнути облік у мл? Обʼєми збережуть поточні залишки.') && run(() => api.inventory.disable(productId), 'Облік у мл вимкнено')}>Вимкнути облік у мл</button></div>
    </form>}
    {data.moves.length > 0 && <details><summary>Історія флакона ({data.moves.length})</summary><ul className="catalog-inventory-moves">{data.moves.map((move) => <li key={move.id}>{date(move.created_at)} · {KINDS[move.kind] || move.kind} · {move.ml > 0 ? '+' : ''}{move.ml} мл{move.cost ? ' · ' + money(move.cost) : ''}{move.label ? ' · ' + move.label : ''} · {move.actor}</li>)}</ul></details>}
  </section>
}
