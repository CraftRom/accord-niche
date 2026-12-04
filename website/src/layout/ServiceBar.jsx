import { SiteLink } from '../router'
import { Icon } from '../ui/Icon'

// v1.62.0, after the large perfume chains: a slim top line with the phone and
// the shop's channels (desktop), and a row of service facts above the footer.
// Only what the shop actually does — no unproven guarantees (W-17).
export function UtilityBar({site = {}}) {
  const phone = site.phone ? site.phone.replace(/[^+\d]/g, '') : ''
  const links = [site.miniapp_url && <a key="tg" href={site.miniapp_url} target="_blank" rel="noopener noreferrer">Магазин у Telegram</a>,
    site.instagram_url && <a key="ig" href={site.instagram_url} target="_blank" rel="noopener noreferrer">Instagram</a>,
    site.phone && <a key="phone" className="utility-phone" href={'tel:' + phone}>{site.phone}</a>].filter(Boolean)
  return <div className="utility-bar"><div className="shell utility-inner"><p>Нішева парфумерія на розпив · доставка Новою поштою</p>{links.length > 0 && <div className="utility-links">{links}</div>}</div></div>
}

export const SERVICE_FACTS = [
  ['drop', 'Розпив у малих об’ємах', 'Спробуйте аромат до покупки флакона'],
  ['scale', 'Ціна за мілілітр', 'Об’єми легко порівняти між собою'],
  ['truck', 'Доставка Новою поштою', 'Підсумок із доставкою — до підтвердження'],
  ['parcel', 'Статус і ТТН у кабінеті', 'Історія всіх замовлень в одному місці'],
]

export function ServiceStrip({go}) {
  return <section className="service-strip" aria-label="Як ми працюємо"><div className="shell service-inner">
    {SERVICE_FACTS.map(([icon, title, text]) => <div key={title} className="service-item"><Icon name={icon} size={28}/><p><b>{title}</b><span>{text}</span></p></div>)}
    <SiteLink className="section-link" to="/how" onNavigate={go}>ЯК ЦЕ ПРАЦЮЄ →</SiteLink></div></section>
}
