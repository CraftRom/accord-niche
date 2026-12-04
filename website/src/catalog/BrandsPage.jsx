import { SiteLink } from '../router'
import { Icon } from '../ui/Icon'
import { PageTitle } from '../ui/PageTitle'
import { RequestStatus } from '../ui/RequestStatus'
import { useStoreRequest } from '../useStoreRequest'

// Brands grouped by their first letter with an A–Z index on top (v1.62.0),
// as large perfume stores do: a long list stays scannable.
export function letterOf(brand) {
  const first = String(brand).trim().charAt(0).toLocaleUpperCase('uk')
  return /\p{L}/u.test(first) ? first : '0–9'
}

export function groupBrands(brands = []) {
  const groups = new Map()
  for (const brand of [...brands].sort((a, b) => a.localeCompare(b, 'uk'))) {
    const letter = letterOf(brand)
    if (!groups.has(letter)) groups.set(letter, [])
    groups.get(letter).push(brand)
  }
  return [...groups].sort(([a], [b]) => (a === '0–9') - (b === '0–9') || a.localeCompare(b, 'uk'))
}

export function Brands({go}) {
  const request = useStoreRequest('/api/public/aromas?limit=1')
  const brands = request.data?.brands || []
  // A short list reads at a glance; the A–Z index helps from a dozen houses on.
  const groups = brands.length >= 12 ? groupBrands(brands) : []
  const anchor = letter => 'letter-' + (letter === '0–9' ? 'digits' : encodeURIComponent(letter))
  return <main><PageTitle label="ПАРФУМЕРНІ БУДИНКИ" title="Бренди" detail="Бренди, представлені в актуальному каталозі."/><section className="shell"><RequestStatus request={request} empty={request.data?.brands?.length === 0}>
    {groups.length > 1 && <nav className="letter-index" aria-label="Бренди за літерою">{groups.map(([letter]) => <a key={letter} href={'#' + anchor(letter)}>{letter}</a>)}</nav>}
    {groups.length ? groups.map(([letter, list]) => <div key={letter} className="brand-letter" id={anchor(letter)}><h2>{letter}</h2><div className="brand-list">{list.map(brand => <SiteLink key={brand} to={'/catalog?brand=' + encodeURIComponent(brand)} onNavigate={go}>{brand}</SiteLink>)}</div></div>)
      : <div className="brand-grid">{brands.map(brand => <SiteLink key={brand} to={'/catalog?brand=' + encodeURIComponent(brand)} onNavigate={go}><span>{brand}</span><Icon name="arrow" size={18}/></SiteLink>)}</div>}
  </RequestStatus></section></main>
}
