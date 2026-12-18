// Малюнки новорічного оформлення ACCORD NICHE (Snow.jsx ставить їх CSS-змінними на <html>,
// лише в сезон). У JS, а не в CSS: стилі першого завантаження мають бюджет, а ці картинки
// потрібні кілька тижнів на рік.
//
// Палітра бренду — біле, чорне й теплий беж, тож сніг тут теплий: замість холодної
// блакитної тіні — пісочна, а кулька — кольору шампанського з золотим тримачем
// (як золото логотипу), а не червона.

const svg = (body, box, extra = '') => `url("data:image/svg+xml,${encodeURIComponent(
  `<svg xmlns='http://www.w3.org/2000/svg' viewBox='${box}' ${extra}>${body}</svg>`)}")`

// Нижній край снігу: хвиляста лінія з бурульками; плитка 64×18 безшовна.
const EDGE = '9 C6 10.2 9 8.4 13 9.6 S18 13.8 20.5 12.6 23 9 28 9.6 34 11.2 38 10.2 43 8.4 47 9.2 49.5 15.5 52 14.6 54 10 58 9.2 62 9 64 9'
export const cap = svg(
  "<defs><linearGradient id='g' x2='0' y2='1'><stop offset='.3' stop-color='#fff'/><stop offset='.7' stop-color='#f8f5f0'/><stop offset='1' stop-color='#e6ddd1'/></linearGradient></defs>"
  + `<path d='M0 0L0 ${EDGE} L64 0Z' fill='url(#g)'/><path d='M0 ${EDGE}' fill='none' stroke='#cbbfae' stroke-width='.9'/>`,
  '0 0 64 18', "width='64' height='18'")

// Замет над чорним підвалом.
const drift = svg(
  "<path d='M0 22V15C14 9 26 7 40 10 54 4 76 3 92 9 104 6 118 6 128 11 144 3 170 2 186 9 200 5 222 6 240 15V22Z' fill='#fff' stroke='#d8cebf' stroke-width='1' vector-effect='non-scaling-stroke'/>",
  '0 0 240 22', "preserveAspectRatio='none'")

// Кулька кольору шампанського на нитці: вушко й рифлений золотий тримач сидять на кульці,
// на склі — відблиск і теплий рефлекс знизу.
const ball = svg(
  "<defs><radialGradient id='b' cx='.36' cy='.32' r='.75'><stop offset='0' stop-color='#fff7e8'/><stop offset='.28' stop-color='#e7d2ad'/><stop offset='.7' stop-color='#b8955f'/><stop offset='1' stop-color='#6f5530'/></radialGradient>"
  + "<linearGradient id='c' x2='1'><stop offset='0' stop-color='#7a5a22'/><stop offset='.45' stop-color='#f3dc9e'/><stop offset='1' stop-color='#8c6a2a'/></linearGradient></defs>"
  + "<path d='M8 0V8.6' stroke='#b9ab98' stroke-width='.7'/><circle cx='8' cy='9.5' r='1.3' fill='none' stroke='#c9a75a' stroke-width='.8'/>"
  + "<circle cx='8' cy='20.6' r='7.4' fill='url(#b)'/>"
  + "<ellipse cx='10.6' cy='25' rx='2.6' ry='1.3' transform='rotate(-30 10.6 25)' fill='#fff0d6' fill-opacity='.35'/>"
  + "<ellipse cx='5.4' cy='17.6' rx='2' ry='1.2' transform='rotate(-35 5.4 17.6)' fill='#fff' fill-opacity='.9'/>"
  + "<rect x='5.3' y='10.4' width='5.4' height='4.1' rx='.9' fill='url(#c)'/><path d='M6.6 10.8v3.3M8 10.8v3.3M9.4 10.8v3.3' stroke='#5e4415' stroke-opacity='.45' stroke-width='.45'/>",
  '0 0 16 30')

/** CSS-змінні для Snow.css. */
export const FESTIVE_ART = { '--snow-cap': cap, '--snow-drift': drift, '--snow-ball': ball }
