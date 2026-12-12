import { useEffect, useRef, useState } from 'react'
import { RETRY_DELAY_MS, responsiveSource, retrySource } from './responsive'

// W-38: bottles are never cropped (object-fit: contain on a light backdrop),
// the tile keeps its aspect ratio before the photo loads (no layout shift), and
// only the first-screen photo is fetched eagerly with high priority (LCP).
export function ImageTile({item, className = '', priority = false, sizes = '(max-width: 750px) 50vw, (max-width: 1200px) 33vw, 25vw'}) {
  const source = item?.image || item?.photo_url || item?.photo_endpoint || ''
  const [failed, setFailed] = useState(false)
  // Safari на iPhone зрідка відкидає фото, коли декодує багато одразу:
  // перша помилка — ще одна спроба однією копією 640 px з іншою адресою,
  // і лише друга ставить заглушку «Зображення недоступне».
  const [retry, setRetry] = useState(false)
  const timer = useRef(null)
  const responsive = responsiveSource(source)
  useEffect(() => { setFailed(false); setRetry(false); clearTimeout(timer.current) }, [source])
  useEffect(() => () => clearTimeout(timer.current), [])
  const retried = retrySource(source)
  const onError = () => {
    if (!retry) { timer.current = setTimeout(() => setRetry(true), RETRY_DELAY_MS); return }
    setFailed(true)
  }
  return <div className={'photo-tile ' + className}>{source && !failed
    ? <img key={retry ? 'retry' : 'first'} loading={priority || retry ? 'eager' : 'lazy'} fetchPriority={priority ? 'high' : 'auto'} decoding="async" src={retry ? retried : (responsive?.src || source)} srcSet={retry ? undefined : responsive?.srcSet} sizes={responsive && !retry ? sizes : undefined} alt={item.image_alt || [item.brand,item.name].filter(Boolean).join(' ')} referrerPolicy="no-referrer" onError={onError}/>
    : <div className="image-unavailable"><svg viewBox="0 0 80 100" fill="none" aria-hidden="true"><path d="M29 7h22v16H29zM34 23h12v12H34zM21 35h38v55H21zM28 48h24v24H28z" stroke="currentColor" strokeWidth="1.2"/></svg><span>Зображення недоступне</span></div>}</div>
}
