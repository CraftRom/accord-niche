import { SiteLink } from '../router'
import { useStoreRequest } from '../useStoreRequest'

// v1.62.0: quick ways in, like the «groups of aromas» and top-category rows of
// large perfume stores — but from the live assortment: who it is for, the
// fragrance families that exist in the catalog, and the houses we carry.
const FOR_WHOM = [['female', 'Для неї'], ['male', 'Для нього'], ['unisex', 'Унісекс']]

export function useFacets() {
  const request = useStoreRequest('/api/public/aromas?limit=1', 0)
  return request.data || null
}

export function QuickPicks({go, facets}) {
  const families = (facets?.families || []).slice(0, 8)
  return <section className="quick-picks shell" aria-labelledby="quick-title"><h2 id="quick-title" className="section-heading">Підберіть аромат</h2>
    <div className="quick-gender">{FOR_WHOM.map(([key, label]) => <SiteLink key={key} className={'quick-tile ' + key} to={'/catalog?gender=' + key} onNavigate={go}><span>{label}</span><i aria-hidden="true">→</i></SiteLink>)}</div>
    {families.length > 0 && <div className="quick-families"><p className="eyebrow">ЗА СІМЕЙСТВОМ</p><div>{families.map(family => <SiteLink key={family} className="catalog-chip" to={'/catalog?family=' + encodeURIComponent(family)} onNavigate={go}>{family}</SiteLink>)}</div></div>}
  </section>
}

export function BrandStrip({go, facets}) {
  const brands = (facets?.brands || []).slice(0, 12)
  if (brands.length < 3) return null
  return <section className="brand-strip shell" aria-labelledby="houses-title"><div className="section-row"><h2 id="houses-title" className="section-heading">Парфумерні будинки</h2><SiteLink className="section-link" to="/brands" onNavigate={go}>УСІ БРЕНДИ A–Z →</SiteLink></div>
    <div className="brand-ribbon">{brands.map(brand => <SiteLink key={brand} to={'/catalog?brand=' + encodeURIComponent(brand)} onNavigate={go}>{brand}</SiteLink>)}</div></section>
}
