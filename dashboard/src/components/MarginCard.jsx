import { useEffect, useState } from 'react'
import { api } from '../api'

// Margin of completed sales over 30 days. Items sold without a known cost are
// shown apart, so a partly filled catalog never looks more profitable than it is.
const money = (value) => Number(value).toLocaleString('uk-UA', { maximumFractionDigits: 0 }) + ' ₴'

export default function MarginCard() {
  const [data, setData] = useState(null)
  useEffect(() => { api.inventory.margin(30).then((value) => setData(value && Array.isArray(value.top) && value.revenue != null ? value : false)).catch(() => setData(false)) }, [])
  if (!data) return null
  return <section className="card margin-card" aria-label="Маржа за 30 днів">
    <h3>Маржа за 30 днів</h3>
    {Number(data.covered_revenue) > 0 ? <p className="margin-card-value"><strong>{money(data.margin)}</strong> · {String(data.margin_percent).replace('.', ',')} % від продажів із відомою собівартістю</p>
      : <p className="muted">Немає продажів із відомою собівартістю. Додайте флакон із ціною закупівлі або собівартість товару в каталозі.</p>}
    <p className="muted">Виручка {money(data.revenue)} · собівартість {money(data.cost)}{Number(data.unknown_cost_revenue) > 0 ? ` · без собівартості: ${money(data.unknown_cost_revenue)}` : ''}</p>
    {data.top.length > 0 && <ol className="margin-card-top">{data.top.slice(0, 5).map((row) => <li key={row.name}><span>{row.name}</span><span>{money(row.margin)}</span></li>)}</ol>}
  </section>
}
