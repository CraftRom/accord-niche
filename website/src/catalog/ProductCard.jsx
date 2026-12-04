import { genderName } from '../catalog'
import { money } from '../format'
import { SiteLink } from '../router'
import { ImageTile } from '../ui/ImageTile'
import { aromaPath } from './aromaPath'
import { reviewsWord } from './Reviews'

// The deepest markdown among the volumes in stock, as whole percent (0 = none).
export function saleOf(item) {
  const off = (item.variants || []).filter(v => v.is_sale && v.stock > 0 && Number(v.old_price) > Number(v.price))
    .map(v => Math.round((1 - Number(v.price) / Number(v.old_price)) * 100))
  return off.length ? Math.max(...off) : 0
}

export function ProductCard({item, go}) {
  const hit = item.bestseller_rank > 0 && item.bestseller_rank <= 8
  const sale = saleOf(item)
  // The «from» price is the cheapest volume; show its old price when it is the one marked down.
  const cheapest = (item.variants || []).find(v => v.stock > 0 && Number(v.price) === Number(item.min_price))
  const oldPrice = cheapest?.is_sale && Number(cheapest.old_price) > Number(cheapest.price) ? cheapest.old_price : null
  return <article className="product-card available"><SiteLink className="product-link" to={aromaPath(item)} onNavigate={go}>
    <div className="product-visual"><ImageTile item={item}/><div className="product-badges">{item.stock <= 0 ? <span className="stock-badge">Немає в наявності</span> : <>{sale > 0 && <span className="sale-badge">−{sale}%</span>}{hit && <span className="hit-badge">Хіт продажів</span>}{item.is_new && <span>Новинка</span>}</>}</div></div>
    <div className="product-meta">{item.brand && <span className="product-brand">{item.brand}</span>}<h3>{item.name}</h3><p>{genderName[item.gender] || 'унісекс'}{item.volumes?.length > 0 ? ' · ' + item.volumes.join(' / ') + ' мл' : ''}</p>
      {item.rating_count > 0 && <span className="card-rating">★ {String(item.rating.toFixed(1)).replace('.', ',')} · {item.rating_count} {reviewsWord(item.rating_count)}</span>}
      <strong>{oldPrice && <del aria-label={'Стара ціна ' + money(oldPrice)}>{money(oldPrice)}</del>}від {money(item.min_price)}</strong>{item.price_per_ml != null && <span className="unit-price">від {money(item.price_per_ml)} / мл</span>}
      <span className={'availability ' + (item.stock > 0 ? 'in-stock' : '')}>{item.stock > 0 ? 'У наявності' : 'Тимчасово відсутній'}</span></div>
  </SiteLink></article>
}

export function ProductSection({title, description, items, go, to = '/catalog', rail = false}) {
  if (!items?.length) return null
  return <section className="featured shell"><div className="section-row"><div><h2 className="section-heading">{title}</h2>{description && <p className="section-description">{description}</p>}</div><SiteLink className="section-link" to={to} onNavigate={go}>ПЕРЕГЛЯНУТИ ВСІ →</SiteLink></div><div className={'products-grid' + (rail ? ' rail' : '')}>{items.map(item => <ProductCard key={item.key} item={item} go={go}/>)}</div></section>
}
