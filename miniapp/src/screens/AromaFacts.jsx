// «Про аромат» in the Mini App: concentration, family, notes and character,
// plus the extra photos. The same words as on the website.
const CONCENTRATION = { parfum: 'Parfum', extrait: 'Extrait de Parfum', edp: 'Eau de Parfum', edt: 'Eau de Toilette', edc: 'Eau de Cologne', cologne: 'Cologne', oil: 'Парфумована олія' }
const SEASONS = { spring: 'весна', summer: 'літо', autumn: 'осінь', winter: 'зима' }
const DAY_TIMES = { day: 'день', evening: 'вечір' }
const LONGEVITY = { 1: 'до 2 год', 2: '2–4 год', 3: '4–6 год', 4: '6–8 год', 5: 'понад 8 год' }
const SILLAGE = { 1: 'інтимний', 2: 'легкий', 3: 'помірний', 4: 'сильний', 5: 'дуже сильний' }
const words = (raw, names) => String(raw || '').split(',').map((key) => names[key]).filter(Boolean).join(', ')

export function AromaFacts({ product }) {
  const rows = [['Концентрація', CONCENTRATION[product.concentration]], ['Сімейство', product.fragrance_family],
    ['Верхні ноти', product.top_notes], ['Ноти серця', product.heart_notes], ['Базові ноти', product.base_notes],
    ['Сезон', words(product.seasons, SEASONS)], ['Час доби', words(product.day_time, DAY_TIMES)],
    ['Стійкість', LONGEVITY[product.longevity]], ['Шлейф', SILLAGE[product.sillage]]].filter(([, value]) => value)
  const gallery = String(product.gallery || '').split('\n').map((line) => line.trim()).filter((url) => /^(\/media\/|https:\/\/)/.test(url))
  if (!rows.length && !gallery.length) return null
  return <section className="detail-copy aroma-facts" aria-labelledby="aroma-facts-title">
    <h2 id="aroma-facts-title">Про аромат</h2>
    {gallery.length > 0 && <div className="aroma-gallery" role="group" aria-label="Додаткові фото">{gallery.map((url, index) => <img key={url} src={url} alt={`${product.brand || ''} ${product.name} — фото ${index + 2}`.trim()} loading="lazy" decoding="async" referrerPolicy="no-referrer" />)}</div>}
    {rows.length > 0 && <dl>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
  </section>
}
