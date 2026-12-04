import { useEffect, useRef } from 'react'
import { useStoreRequest } from '../useStoreRequest'

// While test mode is on, the API sets accord_test_view=1. It only chooses the
// browser cart: test goods have their own ids (1–30), so a shared cart would
// show live products with the same ids once test mode ends.
export const TEST_VIEW = typeof document !== 'undefined' && /(?:^|;\s*)accord_test_view=1(?:;|$)/.test(document.cookie)
export const CART_KEY = TEST_VIEW ? 'accord:niche:cart:test' : 'accord:niche:cart'

// One automatic reload per direction per tab, so a missing marker never loops.
function reloadOnce(direction) {
  try {
    const key = 'accord:test-mode:reloaded:' + direction
    if (sessionStorage.getItem(key)) return
    sessionStorage.setItem(key, '1')
  } catch {return}
  location.reload()
}

// What test mode switches off on the server (api/test_mode_middleware.py):
// the site says so before a shopper fills a form, not after it is rejected.
export const TEST_MODE_NOTE = 'Сайт у тест-режимі: оформлення замовлень, вхід і сповіщення тимчасово вимкнено. Каталог і кошик працюють як звичайно.'

// Shown to every visitor while the system administrator has test mode on.
export function TestModeBanner() {
  const request = useStoreRequest('/api/public/test-mode/status')
  const active = Boolean(request.data?.active)
  const banner = useRef(null)
  // v1.62.1: the banner and the phone's sticky header both stuck to top:0 and
  // the banner covered the header (cart, menu). The header now sticks right
  // under the banner: its height, which wraps on phones, is a CSS variable.
  useEffect(() => {
    const root = document.documentElement
    const node = banner.current
    if (!active || !node) { root.style.removeProperty('--test-banner-h'); return }
    const measure = () => root.style.setProperty('--test-banner-h', Math.ceil(node.getBoundingClientRect().height) + 'px')
    measure()
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null
    observer?.observe(node)
    window.addEventListener('resize', measure)
    return () => { observer?.disconnect(); window.removeEventListener('resize', measure); root.style.removeProperty('--test-banner-h') }
  }, [active])
  useEffect(() => {
    if (!request.data) return
    if (active && !TEST_VIEW) reloadOnce('on')  // switch to the test cart
    if (!active && TEST_VIEW) {                 // test mode ended: back to the live cart
      try {localStorage.removeItem('accord:niche:cart:test')} catch {}
      document.cookie = 'accord_test_view=; Max-Age=0; Path=/; Secure; SameSite=Lax'
      reloadOnce('off')
    }
  }, [request.data, active])
  if (!active) return null
  const until = new Intl.DateTimeFormat('uk-UA', {timeStyle: 'short'}).format(new Date(request.data.expires_at))
  return <div className="test-mode-banner" role="status" ref={banner}><span><b>ТЕСТ-РЕЖИМ</b> · на сайті тестові аромати й статті, оформлення замовлень тимчасово вимкнено · до {until}</span></div>
}
