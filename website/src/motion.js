// Motion helpers for the storefront. Everything here is progressive
// enhancement: without the browser feature, or with «reduce motion» set in
// the system, the page behaves exactly as it does without animation and no
// content is ever hidden.
import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

export const prefersReducedMotion = () =>
  typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * Runs a route change inside a View Transition so the old and new page
 * cross-fade (the header keeps its own name and stays still). Falls back to a
 * plain update where the API is missing or motion is reduced.
 */
export function withViewTransition(update) {
  const start = typeof document !== 'undefined' && document.startViewTransition
  if (!start || prefersReducedMotion()) { update(); return }
  try {
    document.startViewTransition(() => flushSync(update))
  } catch {
    update()
  }
}

// Blocks that rise into view while scrolling. Things already on screen when
// they appear are left alone, so nothing above the fold blinks.
const TARGETS = [
  '.section-row', '.product-card', '.how-section .steps > article', '.blog-card',
  '.detail-grid > *', '.commerce-panel', '.order-summary', '.featured .product-grid', '.facts-grid > article',
].join(',')
const STAGGER_MS = 70
const STAGGER_MAX = 5

/**
 * Starts the scroll reveal and returns a cleanup function. Elements get
 * `reveal-pending` (hidden by CSS only under prefers-reduced-motion:
 * no-preference) and `revealed` once they enter the viewport; both classes
 * are removed after the transition so hover effects keep their own timing.
 */
export function startReveal(root = typeof document !== 'undefined' ? document.body : null) {
  if (!root || typeof IntersectionObserver !== 'function' || prefersReducedMotion()) return () => {}
  const seen = new WeakSet()
  const settle = (element) => {
    element.classList.remove('reveal-pending', 'revealed')
    element.style.removeProperty('--reveal-delay')
  }
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue
      const element = entry.target
      observer.unobserve(element)
      element.classList.add('revealed')
      const delay = parseFloat(element.style.getPropertyValue('--reveal-delay')) || 0
      // transitionend can be skipped (tab hidden, display change); the timer
      // makes sure the element always returns to its plain state.
      const done = () => settle(element)
      element.addEventListener('transitionend', done, { once: true })
      setTimeout(done, delay + 760)
    }
  }, { rootMargin: '0px 0px -6% 0px', threshold: 0.08 })
  const scan = () => {
    const viewport = window.innerHeight || 0
    for (const element of root.querySelectorAll(TARGETS)) {
      if (seen.has(element)) continue
      seen.add(element)
      if (element.getBoundingClientRect().top < viewport) continue
      const siblings = element.parentElement ? [...element.parentElement.children].filter((node) => node.matches(TARGETS)) : []
      const index = Math.min(Math.max(siblings.indexOf(element), 0), STAGGER_MAX)
      element.style.setProperty('--reveal-delay', `${(index % (STAGGER_MAX + 1)) * STAGGER_MS}ms`)
      element.classList.add('reveal-pending')
      observer.observe(element)
    }
  }
  let frame = 0
  const schedule = () => { if (!frame) frame = requestAnimationFrame(() => { frame = 0; scan() }) }
  const mutations = typeof MutationObserver === 'function' ? new MutationObserver(schedule) : null
  mutations?.observe(root, { childList: true, subtree: true })
  scan()
  return () => {
    observer.disconnect()
    mutations?.disconnect()
    if (frame) cancelAnimationFrame(frame)
    for (const element of root.querySelectorAll('.reveal-pending')) settle(element)
  }
}

// ------------------------------------------------------------------ mini cart
// Rules: the animation never delays the action (the item is already in the
// cart, the drawer is already opening); reduced motion switches it off; without
// the Web Animations API (old browsers, jsdom) everything works as before.
// Same as --motion-panel-in / --motion-panel-out in motion.css: the basket enters in
// 360 ms and leaves in 240 ms. The flight starts once the basket has (almost) arrived,
// so the target line is measured where it really is.
export const DRAWER_MS = 360
export const DRAWER_OUT_MS = 240
const FLIGHT_MS = 620
const FLIGHT_EASE = 'cubic-bezier(.16, 1, .3, 1)'

/**
 * Keeps the drawer mounted while its closing animation plays.
 * mounted — render it; leaving — already closing (CSS plays the exit).
 */
export function usePresence(open, ms = DRAWER_OUT_MS) {
  const [shown, setShown] = useState(open)
  useEffect(() => {
    if (open) { setShown(true); return }
    if (!shown) return
    const timer = setTimeout(() => setShown(false), prefersReducedMotion() ? 0 : ms)
    return () => clearTimeout(timer)
  }, [open, shown, ms])
  const mounted = open || shown
  return { mounted, leaving: mounted && !open }
}

/** A line that goes away: the exit animation first, then the real removal. */
export function useLeaving(remove, ms = 240) {
  const [leaving, setLeaving] = useState(() => new Set())
  const latest = useRef(remove)
  latest.current = remove
  const start = (id) => {
    if (prefersReducedMotion()) { latest.current(id); return }
    setLeaving((set) => new Set(set).add(id))
    setTimeout(() => {
      latest.current(id)
      setLeaving((set) => { const next = new Set(set); next.delete(id); return next })
    }, ms)
  }
  return [leaving, start]
}

// The last «add to cart»: the drawer uses it to know where the photo flies
// from and which line to highlight.
let lastAdd = null

/** Remembers the bottle photo next to the pressed button (product page). */
export function rememberAdd(id, source = null) {
  const scope = source?.closest?.('.detail-grid, .product-card, article')
  const photo = scope?.querySelector?.('.detail-media img, .photo-tile img, .photo-tile')
  const rect = photo?.getBoundingClientRect?.()
  const visible = rect && rect.width > 0 && rect.bottom > 0 && rect.top < (window.innerHeight || 0)
  lastAdd = {
    id, at: Date.now(), rect: visible ? rect : null,
    src: photo?.currentSrc || photo?.src || '',
  }
}

export function takeLastAdd(maxAge = 1500) {
  const value = lastAdd && Date.now() - lastAdd.at < maxAge ? lastAdd : null
  lastAdd = null
  return value
}

/**
 * A copy of the photo flies from the product page into its line in the
 * drawer. Starts once the drawer has slid in and ends with a soft «landed»
 * pulse on the line. Returns a cleanup function.
 */
export function flyToLine(add, drawer) {
  if (!add?.rect || !drawer || prefersReducedMotion() || typeof document.body.animate !== 'function') return () => {}
  let clone = null
  const timer = setTimeout(() => {
    const target = drawer.querySelector(`[data-line="${add.id}"] .basket-thumb`)
    if (!target) return
    target.scrollIntoView?.({ block: 'nearest' })
    const to = target.getBoundingClientRect()
    const from = add.rect
    clone = document.createElement(add.src ? 'img' : 'div')
    if (add.src) { clone.src = add.src; clone.alt = '' }
    clone.className = 'cart-fly'
    clone.setAttribute('aria-hidden', 'true')
    Object.assign(clone.style, { left: `${from.left}px`, top: `${from.top}px`, width: `${from.width}px`, height: `${from.height}px` })
    document.body.appendChild(clone)
    const dx = to.left + to.width / 2 - (from.left + from.width / 2)
    const dy = to.top + to.height / 2 - (from.top + from.height / 2)
    const scale = Math.max(0.08, to.width / from.width)
    // An arc: a little up first, then down into the line — reads as «placed in the bag».
    const flight = clone.animate([
      { transform: 'translate(0, 0) scale(1)', opacity: 0.95 },
      { transform: `translate(${dx * 0.55}px, ${dy * 0.35 - 60}px) scale(${(1 + scale) / 2})`, opacity: 0.9, offset: 0.55 },
      { transform: `translate(${dx}px, ${dy}px) scale(${scale})`, opacity: 0.25 },
    ], { duration: FLIGHT_MS, easing: FLIGHT_EASE, fill: 'forwards' })
    flight.onfinish = () => {
      clone?.remove(); clone = null
      const line = drawer.querySelector(`[data-line="${add.id}"]`)
      line?.classList.remove('landed'); void line?.offsetWidth; line?.classList.add('landed')
    }
  }, DRAWER_MS - 30)
  return () => { clearTimeout(timer); clone?.remove() }
}
