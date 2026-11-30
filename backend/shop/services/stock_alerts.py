"""«Повідомити про наявність» and low-stock reports for the shop admins.

Decants of popular aromas sell out; without a subscription the customer
leaves for another shop. A customer subscribes to one sold-out SKU; when it
is back the scheduler sends one Telegram message through the shop bot. The
same pass tells the admin channel which SKUs run low or have just sold out
(and how many customers wait for them).
"""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape

from sqlalchemy import delete, func, select

from shop import models as m

MAX_ACTIVE = 30          # waiting subscriptions per customer
DELIVERY_BATCH = 50      # messages per scheduler pass (Telegram limits)
LOW_STOCK = 3            # same threshold as «Огляд магазину»


class StockAlertError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _published():
    from shop.repo.sql._common import _published as rule
    return rule()


async def subscribe(repo, user_id: int, product_id: int) -> m.StockAlert:
    product = await repo.s.scalar(select(m.Product).where(m.Product.id == product_id, _published()))
    if product is None:
        raise StockAlertError(404, "Товар не знайдено")
    if product.stock > 0:
        raise StockAlertError(409, "Цей об’єм уже в наявності — його можна замовити")
    alert = await repo.s.scalar(select(m.StockAlert).where(
        m.StockAlert.user_id == user_id, m.StockAlert.product_id == product_id))
    if alert is not None:
        alert.notified_at = None  # notified earlier: wait again
    else:
        waiting = await repo.s.scalar(select(func.count()).select_from(m.StockAlert).where(
            m.StockAlert.user_id == user_id, m.StockAlert.notified_at.is_(None)))
        if waiting >= MAX_ACTIVE:
            raise StockAlertError(409, f"Можна чекати на наявність не більше {MAX_ACTIVE} товарів одночасно")
        alert = m.StockAlert(user_id=user_id, product_id=product_id)
        repo.s.add(alert)
    await repo.s.commit()
    return alert


async def unsubscribe(repo, user_id: int, product_id: int) -> None:
    await repo.s.execute(delete(m.StockAlert).where(
        m.StockAlert.user_id == user_id, m.StockAlert.product_id == product_id))
    await repo.s.commit()


async def waiting_ids(repo, user_ids: list[int]) -> list[int]:
    rows = await repo.s.scalars(select(m.StockAlert.product_id).where(
        m.StockAlert.user_id.in_(user_ids), m.StockAlert.notified_at.is_(None)).distinct())
    return sorted(rows.all())


def _url(product: m.Product) -> str:
    from shop.services.aroma_seo import aroma_slug
    from shop.services.storefront import aroma_name
    from shop.services.seo import ORIGIN
    return f"{ORIGIN}/aroma/{product.id}-{aroma_slug(product.brand or '', aroma_name(product))}"


def _title(product: m.Product) -> str:
    return " ".join(part for part in (product.brand, product.name) if part)


def _message(product: m.Product, shop_name: str) -> str:
    price = f"{product.price:.2f}".rstrip("0").rstrip(".")
    return (f"🔔 <b>{escape(_title(product))}</b> знову в наявності — {escape(price)} грн.\n\n"
            f'<a href="{escape(_url(product), quote=True)}">Відкрити аромат</a> · {escape(shop_name)}')


async def deliver(repo, send=None, *, shop_name: str = "ACCORD NICHE", limit: int = DELIVERY_BATCH) -> dict:
    """Send due alerts. A temporary Telegram failure is retried next pass."""
    if send is None:
        from shop.telegram import notify_user_detailed as send
    rows = (await repo.s.execute(
        select(m.StockAlert, m.Product, m.User.tg_id)
        .join(m.Product, m.Product.id == m.StockAlert.product_id)
        .join(m.User, m.User.id == m.StockAlert.user_id)
        .where(m.StockAlert.notified_at.is_(None), m.Product.stock > 0, _published())
        .order_by(m.StockAlert.created_at, m.StockAlert.id).limit(limit))).all()
    result = {"sent": 0, "failed": 0, "dropped": 0}
    for alert, product, tg_id in rows:
        if not tg_id or tg_id <= 0:
            alert.notified_at = datetime.now(timezone.utc)  # no Telegram to reach: nothing to retry
            result["dropped"] += 1
            continue
        outcome = await send(tg_id, _message(product, shop_name))
        if outcome.delivered or outcome.permanent:
            alert.notified_at = datetime.now(timezone.utc)
            result["sent" if outcome.delivered else "dropped"] += 1
        else:
            result["failed"] += 1
    await repo.s.commit()
    return result


async def stock_report(repo, seen: dict, *, threshold: int = LOW_STOCK) -> str | None:
    """Admin message about SKUs that newly ran low or sold out since the last call.

    ``seen`` maps product id to its last level ("low"/"out"). The first call
    only remembers the current state: a deploy must not repeat every
    shortage already visible on «Огляд магазину».
    """
    first = "__ready" not in seen
    rows = (await repo.s.execute(select(m.Product).where(_published(), m.Product.price > 0, m.Product.stock <= threshold)
                                 .order_by(m.Product.stock, m.Product.id))).scalars().all()
    waiting = dict((await repo.s.execute(select(m.StockAlert.product_id, func.count()).where(
        m.StockAlert.notified_at.is_(None)).group_by(m.StockAlert.product_id))).all())
    current = {product.id: ("out" if product.stock <= 0 else "low") for product in rows}
    worse = [p for p in rows if seen.get(p.id) != current[p.id] and not (seen.get(p.id) == "out" and current[p.id] == "low")]
    for key in [k for k in seen if k != "__ready"]:
        if key not in current:
            del seen[key]
    seen.update(current)
    seen["__ready"] = True
    if first or not worse:
        return None
    lines = []
    for product in worse[:20]:
        wait = f" · чекають {waiting[product.id]}" if waiting.get(product.id) else ""
        state = "закінчився" if current[product.id] == "out" else f"залишилось {product.stock} шт."
        lines.append(f"• {_title(product)} — {state}{wait}")
    more = f"\n… і ще {len(worse) - 20}" if len(worse) > 20 else ""
    return "Склад: " + str(len(worse)) + " поз. потребують поповнення\n" + "\n".join(lines) + more
