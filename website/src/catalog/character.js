// Aroma character in words — the same scale as on the dashboard, in reviews
// and in the JSON-LD (backend shop/services/aroma_character.py).
export const SEASONS = {spring: 'весна', summer: 'літо', autumn: 'осінь', winter: 'зима'}
export const DAY_TIMES = {day: 'день', evening: 'вечір'}
export const LONGEVITY = {1: 'до 2 год', 2: '2–4 год', 3: '4–6 год', 4: '6–8 год', 5: 'понад 8 год'}
export const SILLAGE = {1: 'інтимний', 2: 'легкий', 3: 'помірний', 4: 'сильний', 5: 'дуже сильний'}
const words = (raw, names) => String(raw || '').split(',').map(key => names[key]).filter(Boolean).join(', ')
export function character(group) {
  return [['Сезон', words(group.seasons, SEASONS)], ['Час доби', words(group.day_time, DAY_TIMES)],
    ['Стійкість', LONGEVITY[group.longevity] || ''], ['Шлейф', SILLAGE[group.sillage] || '']].filter(([, value]) => value)
}
