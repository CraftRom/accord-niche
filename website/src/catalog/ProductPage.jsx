import { useEffect, useRef, useState } from 'react'
import { genderName } from '../catalog'
import { ProductSection } from './ProductCard'
import { money } from '../format'
import { ImageTile } from '../ui/ImageTile'
import { RequestStatus } from '../ui/RequestStatus'
import { useStoreRequest } from '../useStoreRequest'
import { AromaDetails, Breadcrumbs } from './AromaDetails'
import { aromaPath } from './aromaPath'
import { StockAlert } from './StockAlert'
import { Reviews } from './Reviews'
import { SiteLink } from '../router'
import { Icon } from '../ui/Icon'
import { TEST_VIEW } from '../layout/TestModeBanner'

export function Detail({id, go, add, shop}) {
  const request = useStoreRequest('/api/public/aromas/' + id)
  const group = request.data?.item
  const [sku, setSku] = useState(id)
  const picked = useRef(null)
  useEffect(() => {
    if (!group) return
    // The aroma address (first SKU) opens the best offer; a volume link opens that volume.
    const chosen = (id !== group.id || picked.current === id) && group.variants.find(product => product.id === id)
    setSku(chosen ? chosen.id : group.default_product_id || group.id)
    // Old /aroma/<id> links get the readable address without a new history entry.
    const wanted = chosen ? aromaPath(group, chosen.id) : group.path
    if (wanted && location.pathname.replace(/\/+$/, '').endsWith('/aroma/' + id) && !location.pathname.endsWith(wanted)) go(wanted + location.search, {replace: true, scroll: false})
  }, [group?.id, id])
  const current = group?.variants.find(product => product.id === Number(sku)) || group?.variants[0]
  // The server already sends this title on a direct visit (SSI); keep it in
  // step when the shopper arrives through in-app navigation.
  useEffect(() => {
    if (!group) return
    const previous = document.title
    // A direct visit already has the full SEO title from the server (SSI):
    // replacing it dropped «EDP, розпив 2, 5, 10 мл» and the [ТЕСТ] mark.
    if (!previous.includes(group.name)) document.title = (TEST_VIEW ? '[ТЕСТ] ' : '') + [group.brand, group.name].filter(Boolean).join(' ') + ' — ACCORD NICHE'
    return () => { document.title = previous }
  }, [group?.id])
  const crumbs = group ? [['Головна', '/'], ['Каталог', '/catalog'], ...(group.brand ? [[group.brand, '/catalog?brand=' + encodeURIComponent(group.brand)]] : []), [group.name]] : []
  return <main>{group ? <Breadcrumbs items={crumbs} go={go}/> : <div className="shell detail-back"><button onClick={() => go('/catalog')}>← Усі аромати</button></div>}<div className="shell"><RequestStatus request={request} errorHeading={1}/></div>
    {group && current && <><section className="shell detail-grid"><Gallery main={current.photo_url || current.photo_endpoint || group.image} extra={group.gallery || []} item={{...current, name: group.name, brand:group.brand, image_alt: group.image_alt}}/><div className="detail-text"><p className="eyebrow">{group.brand && <SiteLink className="detail-brand" to={'/catalog?brand=' + encodeURIComponent(group.brand)} onNavigate={go} title={'Усі аромати ' + group.brand}>{group.brand}</SiteLink>}</p><h1>{group.name}</h1><p className="detail-kind">{genderName[group.gender] || 'унісекс'}</p>
      {group.bestseller_rank && group.bestseller_rank <= 8 && <p className="detail-hit">Хіт продажів · за останні 90 днів</p>}{group.description && <p className="detail-description">{group.description}</p>}<AromaDetails group={group} go={go}/>
      <div className="variant-group"><h2 id="variant-title">Оберіть об’єм</h2><div className="variant-buttons" role="group" aria-labelledby="variant-title">{group.variants.map(product => <button key={product.id} aria-pressed={current.id === product.id} className={current.id === product.id ? 'selected' : ''} onClick={() => {picked.current = product.id;setSku(product.id);go(aromaPath(group, product.id), {replace:true, scroll:false})}}><span>{product.volume_ml ? product.volume_ml + ' мл' : product.name}</span><small>{product.stock > 0 ? money(product.price) : 'Немає'}</small></button>)}</div></div>
      <div className="detail-buy"><div><span>{current.volume_ml ? 'ЦІНА ЗА ' + current.volume_ml + ' МЛ' : 'ЦІНА'}</span>{current.is_sale && Number(current.old_price) > Number(current.price) && <del>{money(current.old_price)} <span className="detail-off">−{Math.round((1 - Number(current.price) / Number(current.old_price)) * 100)}%</span></del>}<strong>{money(current.price)}</strong>{current.volume_ml > 0 && <p>{money(Number(current.price) / current.volume_ml)} / мл</p>}<p className={'detail-stock' + (current.stock > 0 ? ' in-stock' : '')}>{current.stock > 0 ? 'У наявності' : 'Немає в наявності'}</p></div>{current.stock > 0 ? <button className="btn primary" onClick={event => add({...current, brand:group.brand}, event.currentTarget)}>ДОДАТИ В КОШИК</button> : <StockAlert product={current} shop={shop} go={go}/>}</div><ul className="detail-service"><li><Icon name="truck" size={18}/>Доставка Новою поштою, вартість — у підсумку до підтвердження</li><li><Icon name="parcel" size={18}/>Статус і номер ТТН — в особистому кабінеті</li></ul><p className="microcopy">Ціна й наявність перевіряються повторно під час оформлення.</p></div></section>
      <Reviews productId={group.id} shop={shop} go={go}/>
      <ProductSection rail title="Схожі аромати" description={group.fragrance_family ? 'Схожі ноти та сімейство: ' + group.fragrance_family.toLowerCase() : undefined} items={request.data.related} go={go} to={group.fragrance_family ? '/catalog?family=' + encodeURIComponent(group.fragrance_family) : '/catalog'}/></>}</main>
}


// Main photo with thumbnails of the extra photos (bottle, box, atomizer).
function Gallery({main, extra, item}) {
  const photos = [main, ...extra].filter((url, index, all) => url && all.indexOf(url) === index)
  const [shown, setShown] = useState(0)
  useEffect(() => setShown(0), [main, extra.join('\n')])
  const name = [item.brand, item.name].filter(Boolean).join(' ')
  const image = photos[shown] || main
  return <div className="detail-media">
    <ImageTile item={{...item, image, image_alt: shown ? name + ' — фото ' + (shown + 1) : item.image_alt}} priority sizes="(max-width: 750px) 100vw, 50vw"/>
    {photos.length > 1 && <div className="detail-thumbs" role="group" aria-label="Фото аромату">{photos.map((url, index) => <button key={url} type="button" aria-pressed={shown === index} aria-label={'Фото ' + (index + 1) + ' з ' + photos.length} onClick={() => setShown(index)}><img src={url} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer"/></button>)}</div>}
  </div>
}
