"""Aroma reviews: rating, longevity, sillage and text, moderated like blog comments.

For perfume the decisive questions are «how long does it last» and «how far
does it project»; a review answers them next to the star rating. Reviews
are written by signed-in customers (website profile or Mini App), one per
aroma. A customer who bought the aroma here gets «Купив(ла) в ACCORD NICHE».
Stop words, links and contacts hold a review for the manager (the blog's
rules); bans from commenting apply to reviews too.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from shop import models as m
from shop.services import comment_moderation as rules

HOURLY_LIMIT = 5
PUBLIC = "approved"
STATUSES = ("pending", "approved", "rejected", "deleted")


class ReviewError(Exception):
    def __init__(self, status: int, message: str, headers: dict | None = None):
        super().__init__(message)
        self.status = status
        self.headers = headers


def now():
    return datetime.now(timezone.utc)


def public_name(name: str) -> str:
    """«Олена Коваль» → «Олена К.»: a public review never shows a surname."""
    parts = (name or "").split()
    if not parts:
        return "Покупець"
    return (parts[0][:60] + (" " + parts[1][0] + "." if len(parts) > 1 else ""))[:120]


async def aroma(repo, product_id: int):
    """The public aroma group that contains this SKU and the ids of all its volumes."""
    from api.routers.public_catalog import public_product
    from shop.services.storefront import snapshot
    groups = (await snapshot(repo, public_product))["groups"]
    group = next((g for g in groups if any(p.id == product_id for p in g["variants"])), None)
    if group is None:
        raise ReviewError(404, "Аромат не знайдено")
    return group, [p.id for p in group["variants"]]


async def bought(repo, identity_ids, variant_ids) -> bool:
    from shop.services.order_business import BUSINESS_SALE
    found = await repo.s.scalar(select(m.OrderItem.id).join(m.Order, m.Order.id == m.OrderItem.order_id).where(
        m.Order.user_id.in_(list(identity_ids)), m.OrderItem.product_id.in_(list(variant_ids)),
        m.Order.business_state == BUSINESS_SALE).limit(1))
    return found is not None


async def own(repo, identity_ids, variant_ids) -> m.ProductReview | None:
    return await repo.s.scalar(select(m.ProductReview).where(
        m.ProductReview.user_id.in_(list(identity_ids)), m.ProductReview.product_id.in_(list(variant_ids)),
        m.ProductReview.status != "deleted").order_by(m.ProductReview.id.desc()).limit(1))


async def submit(repo, product_id: int, *, user_id: int, identity_ids, name: str, rating: int,
                 longevity: int | None, sillage: int | None, body: str) -> m.ProductReview:
    group, variants = await aroma(repo, product_id)
    identities = [i for i in identity_ids if i] or [user_id]
    ban = await rules.active_ban(repo, identities)
    if ban:
        raise ReviewError(403, rules.ban_message(ban).replace("коментувати", "залишати відгуки"))
    if await own(repo, identities, variants):
        raise ReviewError(409, "Ви вже залишили відгук про цей аромат")
    recent = await repo.s.scalar(select(func.count()).select_from(m.ProductReview).where(
        m.ProductReview.user_id.in_(identities), m.ProductReview.created_at > now() - timedelta(hours=1)))
    if recent >= HOURLY_LIMIT:
        raise ReviewError(429, "Забагато відгуків за годину. Спробуйте пізніше", {"Retry-After": "3600"})
    verified = await bought(repo, identities, variants)
    settings = await rules.load_settings(repo)
    flags = rules.scan(body, settings)
    status, note = "pending", ""
    if "stop_word" in flags and settings["stop_word_action"] == "reject":
        status, note = "rejected", "Автоматично: стоп-слово"
    elif not flags and settings.get("review_mode") == "buyers" and verified:
        status, note = "approved", "Автоматично: покупець цього аромату"
    review = m.ProductReview(
        product_id=product_id, user_id=user_id, author_name=public_name(name),
        rating=rating, longevity=longevity, sillage=sillage, body=body.strip(), verified=verified,
        status=status, flags=",".join(flags), moderation_note=note,
        moderated_by="auto" if status != "pending" else None, moderated_at=now() if status != "pending" else None)
    repo.s.add(review)
    await repo.s.commit()
    return review


def _aware(value):
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


def public_out(review: m.ProductReview, volumes: dict[int, int | None]) -> dict:
    return {"id": review.id, "author_name": review.author_name, "rating": review.rating,
            "longevity": review.longevity, "sillage": review.sillage, "body": review.body,
            "verified": review.verified, "reply": review.reply, "volume_ml": volumes.get(review.product_id),
            "created_at": _aware(review.created_at)}


async def public_page(repo, product_id: int, *, offset: int = 0, limit: int = 10) -> dict:
    group, variants = await aroma(repo, product_id)
    volumes = {p.id: p.volume_ml for p in group["variants"]}
    where = (m.ProductReview.product_id.in_(variants), m.ProductReview.status == PUBLIC)
    stats = dict((await repo.s.execute(select(m.ProductReview.rating, func.count()).where(*where)
                                       .group_by(m.ProductReview.rating))).all())
    total = sum(stats.values())
    averages = (await repo.s.execute(select(func.avg(m.ProductReview.longevity), func.avg(m.ProductReview.sillage))
                                     .where(*where))).one()
    rows = (await repo.s.scalars(select(m.ProductReview).where(*where)
                                 .order_by(m.ProductReview.created_at.desc(), m.ProductReview.id.desc())
                                 .offset(offset).limit(limit))).all()
    return {"items": [public_out(r, volumes) for r in rows], "total": total,
            "average": round(sum(k * v for k, v in stats.items()) / total, 2) if total else None,
            "distribution": {str(star): int(stats.get(star, 0)) for star in range(5, 0, -1)},
            "longevity": round(float(averages[0]), 1) if averages[0] is not None else None,
            "sillage": round(float(averages[1]), 1) if averages[1] is not None else None}


async def ratings(repo) -> dict[int, tuple[int, int]]:
    """product id → (sum of stars, number of published reviews), for the catalog snapshot."""
    rows = await repo.s.execute(select(m.ProductReview.product_id, func.sum(m.ProductReview.rating), func.count())
                                .where(m.ProductReview.status == PUBLIC).group_by(m.ProductReview.product_id))
    return {product_id: (int(total), int(count)) for product_id, total, count in rows.all()}


def attach(groups: list[dict], scores: dict[int, tuple[int, int]]) -> None:
    for group in groups:
        total = count = 0
        for product in group["variants"]:
            stars, reviews = scores.get(product.id, (0, 0))
            total, count = total + stars, count + reviews
        group["rating_count"] = count
        group["rating"] = round(total / count, 2) if count else None


async def moderate(repo, review_id: int, *, action: str, actor: str, note: str = "", reply: str | None = None) -> m.ProductReview:
    review = await repo.s.get(m.ProductReview, review_id)
    if review is None or review.status == "deleted":
        raise ReviewError(404, "Відгук не знайдено")
    if action in ("approve", "reject", "delete"):
        review.status = {"approve": "approved", "reject": "rejected", "delete": "deleted"}[action]
        review.moderated_by, review.moderated_at, review.moderation_note = actor, now(), note[:300]
    if reply is not None:
        review.reply = reply.strip()[:1000]
    await repo.s.commit()
    return review
