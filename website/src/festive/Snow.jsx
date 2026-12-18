import { useEffect, useMemo, useState, useSyncExternalStore } from 'react'
import { FESTIVE_ART } from './festiveArt.js'
import { FESTIVE_CSS } from './festiveStyles.js'

/*
 * Новорічне оформлення сайту: сніг, сніг на кнопках і картках, кулька на головних
 * кнопках, замет над підвалом і сніжок під мишкою. Вмикач і період — у панелі
 * («Сайт» → «Новорічний ефект (сніг)»); чи зараз сезон, вирішує сервер
 * (site-config.festive) за часом магазину. Сніг — лише transform, кліки проходять
 * крізь нього, а відвідувачам з «менше анімації» він не падає.
 */
const REDUCED = '(prefers-reduced-motion: reduce)'

// Вимикач снігу (WCAG 2.2.2: рух довше 5 с можна зупинити). Вибір памʼятаємо в браузері;
// сніг на кнопках лишається — він не рухається.
const KEY = 'accord.snow'
const listeners = new Set()
const readOff = () => { try { return localStorage.getItem(KEY) === 'off' } catch { return false } }
export function setSnowOff(off) {
  try { off ? localStorage.setItem(KEY, 'off') : localStorage.removeItem(KEY) } catch { /* приватний режим */ }
  listeners.forEach((fn) => fn())
}
const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }
const useSnowOff = () => useSyncExternalStore(subscribe, readOff, () => false)

function useMedia(query) {
  const [matches, setMatches] = useState(() => typeof window !== 'undefined' && !!window.matchMedia?.(query).matches)
  useEffect(() => {
    const list = window.matchMedia?.(query)
    if (!list) return undefined
    const update = () => setMatches(list.matches)
    list.addEventListener?.('change', update)
    return () => list.removeEventListener?.('change', update)
  }, [query])
  return matches
}

export function Snow({ festive }) {
  const reduced = useMedia(REDUCED)
  const off = useSnowOff()
  const narrow = useMedia('(max-width: 560px)')
  // Бренд стриманий: сніжинок менше, ніж зазвичай, — легкий сніг, а не хуртовина.
  const count = narrow ? 22 : 42
  const flakes = useMemo(() => Array.from({ length: count }, (_, i) => {
    // Глибина 0…1: дальні сніжинки дрібні, повільні й прозорі, ближні — більші й швидші.
    const depth = Math.random() ** 1.6
    // Шлях — 60 % висоти екрана, тож падіння коротке й неспішне: 6–13 с.
    const duration = 11 - depth * 5 + Math.random() * 2
    return {
      '--x': `${(i + Math.random()) * (100 / count)}vw`,
      // Розмір — у «одиницях сніжинки» (--flake у стилях залежить від розміру екрана).
      '--k': (1 + depth * 2.4).toFixed(2),
      '--drift': `${Math.round(Math.random() * 40 - 14)}px`,
      '--amp': `${(5 + depth * 13).toFixed(0)}px`,
      '--sway': `${(2.4 + Math.random() * 2.4).toFixed(1)}s`,
      '--opacity': (0.55 + depth * 0.4).toFixed(2),
      '--duration': `${duration.toFixed(1)}s`,
      // Відʼємна затримка: сніг уже йде, а не починається з порожнього екрана.
      '--delay': `${(-Math.random() * duration).toFixed(1)}s`,
    }
  }), [count])
  // Сніг на кнопках і кулька — статичні, тож лишаються і при «менше анімації».
  useEffect(() => {
    const root = document.documentElement
    root.classList.toggle('festive', Boolean(festive))
    let style = document.getElementById('festive-style')
    if (festive && !style) {
      style = document.createElement('style')
      style.id = 'festive-style'
      style.textContent = FESTIVE_CSS
      document.head.append(style)
    }
    if (!festive) style?.remove()
    for (const [name, value] of Object.entries(FESTIVE_ART)) {
      if (festive) root.style.setProperty(name, value)
      else root.style.removeProperty(name)
    }
    return () => {
      root.classList.remove('festive')
      document.getElementById('festive-style')?.remove()
      for (const name of Object.keys(FESTIVE_ART)) root.style.removeProperty(name)
    }
  }, [festive])
  useEffect(() => {
    document.documentElement.classList.toggle('snow-off', Boolean(festive) && off)
    return () => document.documentElement.classList.remove('snow-off')
  }, [festive, off])
  if (!festive || reduced || off) return null
  return <>
    <div className="snow" aria-hidden="true">{flakes.map((style, i) => <i key={i} style={style} />)}</div>
    <ButtonFlurry />
  </>
}

/** «Вимкнути сніг / Увімкнути сніг» у підвалі — лише в сезон і коли сніг рухається. */
export function SnowToggle({ festive }) {
  const reduced = useMedia(REDUCED)
  const off = useSnowOff()
  if (!festive || reduced) return null
  return <button type="button" className="snow-toggle" onClick={() => setSnowOff(!off)}>{off ? 'Увімкнути сніг' : 'Вимкнути сніг'}</button>
}

const rnd = (min, max) => min + Math.random() * (max - min)

/** Сніжинки для кнопки шириною width: рідко (≈ одна на 16px), кожна зі своєю межею зникання 40–60 %. */
export function flurryFlakes(width) {
  const count = Math.max(4, Math.min(16, Math.round(width / 16)))
  return Array.from({ length: count }, (_, i) => {
    const duration = rnd(1.5, 2.6)
    return {
      '--x': `${((i + Math.random()) * 100 / count).toFixed(1)}%`,
      '--size': `${rnd(1.6, 2.8).toFixed(1)}px`,
      '--drift': `${Math.round(rnd(-6, 6))}px`,
      '--fade': `${Math.round(rnd(40, 60))}%`,
      '--duration': `${duration.toFixed(2)}s`,
      '--delay': `${rnd(0, duration).toFixed(2)}s`,
    }
  })
}

/**
 * Під мишкою з-під снігу на кнопці сиплеться дрібний сніжок. Окремий шар над кнопкою
 * (position: fixed за її межами), тож розмітку кнопок не чіпаємо. Лише миша.
 */
function ButtonFlurry() {
  const [target, setTarget] = useState(null)
  useEffect(() => {
    const over = (event) => {
      if (event.pointerType && event.pointerType !== 'mouse') return
      const button = event.target.closest?.('.btn')
      if (!button || button.disabled) return
      setTarget((current) => current?.button === button ? current : { button })
    }
    const out = (event) => {
      setTarget((current) => current && !current.button.contains(event.relatedTarget) && event.target.closest?.('.btn') === current.button ? null : current)
    }
    const clear = () => setTarget(null)
    document.addEventListener('pointerover', over)
    document.addEventListener('pointerout', out)
    window.addEventListener('scroll', clear, { capture: true, passive: true })
    window.addEventListener('resize', clear)
    return () => {
      document.removeEventListener('pointerover', over)
      document.removeEventListener('pointerout', out)
      window.removeEventListener('scroll', clear, { capture: true })
      window.removeEventListener('resize', clear)
    }
  }, [])
  const layout = useMemo(() => {
    if (!target?.button.isConnected) return null
    const box = target.button.getBoundingClientRect()
    if (!box.width || !box.height) return null
    return {
      dark: target.button.classList.contains('primary'),
      style: { left: box.left, top: box.top, width: box.width, height: box.height, '--h': `${box.height}px` },
      flakes: flurryFlakes(box.width),
    }
  }, [target])
  if (!layout) return null
  return (
    <div className={layout.dark ? 'btn-flurry dark' : 'btn-flurry'} aria-hidden="true" style={layout.style}>
      {layout.flakes.map((style, i) => <span key={i} style={style}><i /></span>)}
    </div>
  )
}
