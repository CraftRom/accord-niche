"""Aroma reviews: writing (website profile, Mini App) and moderation in the dashboard."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from api.auth import Principal, require_admin
from api.webapp_auth import require_webapp_user
from shop import models as m
from shop.repo.base import Repository
from shop.repo.factory import get_repo
from shop.services import comment_moderation as rules
from shop.services import reviews

web = APIRouter()
mini = APIRouter()
admin = APIRouter(dependencies=[Depends(require_admin)])


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rating: int = Field(ge=1, le=5)
    longevity: int | None = Field(None, ge=1, le=5)
    sillage: int | None = Field(None, ge=1, le=5)
    body: str = Field("", max_length=2000)

    @field_validator("body", mode="before")
    @classmethod
    def clean(cls, value):
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ValueError("Потрібен текст")
        if any(ord(char) < 32 and char not in "\n\t\r" for char in value):
            raise ValueError("Недопустимі керівні символи")
        return value.strip()


def own_out(review: m.ProductReview) -> dict:
    return {"id": review.id, "product_id": review.product_id, "rating": review.rating, "longevity": review.longevity,
            "sillage": review.sillage, "body": review.body, "status": review.status, "verified": review.verified,
            "reply": review.reply}


def _raise(exc: reviews.ReviewError):
    raise HTTPException(exc.status, str(exc), headers=exc.headers) from None


async def _write(repo, product_id, data, *, user_id, identity_ids, name):
    # Serialize the per-customer checks (one review per aroma, hourly limit).
    await repo.s.scalar(select(m.User.id).where(m.User.id == user_id).with_for_update())
    try:
        return own_out(await reviews.submit(repo, product_id, user_id=user_id, identity_ids=identity_ids, name=name,
                                            rating=data.rating, longevity=data.longevity, sillage=data.sillage,
                                            body=data.body))
    except reviews.ReviewError as exc:
        _raise(exc)


async def _mine(repo, product_id, identity_ids):
    try:
        _, variants = await reviews.aroma(repo, product_id)
    except reviews.ReviewError as exc:
        _raise(exc)
    review = await reviews.own(repo, identity_ids, variants)
    return {"review": own_out(review) if review else None,
            "verified": await reviews.bought(repo, identity_ids, variants)}


# ---------------------------------------------------------------- website

async def _member(request, repo):
    from api.routers.blog import member
    return await member(request, repo)


@web.get("/aromas/{product_id}/reviews/mine")
async def website_mine(product_id: int, request: Request, response: Response, repo: Repository = Depends(get_repo)):
    from api.routers.website_shop import _account
    from shop.services.website_identity import _owned_user_ids
    response.headers["Cache-Control"] = "no-store"
    account = await _account(request, repo)
    if account is None:
        return {"review": None, "verified": False, "signed_in": False}
    return {**await _mine(repo, product_id, await _owned_user_ids(repo, account)), "signed_in": True}


@web.post("/aromas/{product_id}/reviews", status_code=201)
async def website_review(product_id: int, data: ReviewIn, request: Request, repo: Repository = Depends(get_repo)):
    from api.routers.website_shop import _require_csrf
    from shop.services.website_identity import _owned_user_ids
    _require_csrf(request)
    account = await _member(request, repo)
    return await _write(repo, product_id, data, user_id=account.user_id,
                        identity_ids=await _owned_user_ids(repo, account), name=account.display_name or "Покупець")


# ---------------------------------------------------------------- Mini App

def _telegram_name(user) -> str:
    # First name only: a public review must not show a customer's full name.
    return " ".join((getattr(user, "first_name", None) or "").split())[:60] or "Покупець"


@mini.get("/products/{product_id}/reviews")
async def mini_reviews(product_id: int, offset: int = Query(0, ge=0, le=10000), limit: int = Query(5, ge=1, le=30),
                       user=Depends(require_webapp_user), repo: Repository = Depends(get_repo)):
    # The Mini App domain reaches only /api/shop: the same page as /api/public.
    try:
        return await reviews.public_page(repo, product_id, offset=offset, limit=limit)
    except reviews.ReviewError as exc:
        _raise(exc)


@mini.get("/products/{product_id}/reviews/mine")
async def mini_mine(product_id: int, user=Depends(require_webapp_user), repo: Repository = Depends(get_repo)):
    return await _mine(repo, product_id, [user.id])


@mini.post("/products/{product_id}/reviews", status_code=201)
async def mini_review(product_id: int, data: ReviewIn, user=Depends(require_webapp_user), repo: Repository = Depends(get_repo)):
    return await _write(repo, product_id, data, user_id=user.id, identity_ids=[user.id], name=_telegram_name(user))


# ---------------------------------------------------------------- dashboard

class Moderation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "reject", "delete", "reply"]
    note: str = Field("", max_length=300)
    reply: str | None = Field(None, max_length=1000)


class ReviewSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_mode: Literal["manual", "buyers"]


def _aware(value):
    return value.replace(tzinfo=timezone.utc) if isinstance(value, datetime) and value.tzinfo is None else value


@admin.get("")
async def queue(status: str = Query("pending", pattern="^(pending|approved|rejected)$"),
                offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100), repo: Repository = Depends(get_repo)):
    where = m.ProductReview.status == status
    total = await repo.s.scalar(select(func.count()).select_from(m.ProductReview).where(where))
    rows = (await repo.s.execute(select(m.ProductReview, m.Product.brand, m.Product.name)
                                 .join(m.Product, m.Product.id == m.ProductReview.product_id).where(where)
                                 .order_by(m.ProductReview.created_at.desc(), m.ProductReview.id.desc())
                                 .offset(offset).limit(limit))).all()
    counts = dict((await repo.s.execute(select(m.ProductReview.status, func.count())
                                        .group_by(m.ProductReview.status))).all())
    items = [{**own_out(r), "author_name": r.author_name, "flags": r.flags, "moderation_note": r.moderation_note,
              "moderated_by": r.moderated_by, "created_at": _aware(r.created_at), "product": " ".join(p for p in (brand, name) if p)}
             for r, brand, name in rows]
    return {"items": items, "total": total, "counts": {key: int(counts.get(key, 0)) for key in ("pending", "approved", "rejected")}}


@admin.post("/{review_id}/moderate")
async def moderate(review_id: int, data: Moderation, who: Principal = Depends(require_admin), repo: Repository = Depends(get_repo)):
    try:
        review = await reviews.moderate(repo, review_id, action=data.action, actor=who.login, note=data.note,
                                        reply=data.reply if data.action == "reply" or data.reply is not None else None)
    except reviews.ReviewError as exc:
        _raise(exc)
    return own_out(review)


@admin.get("/settings")
async def get_settings(repo: Repository = Depends(get_repo)):
    return {"review_mode": (await rules.load_settings(repo))["review_mode"]}


@admin.put("/settings")
async def put_settings(data: ReviewSettings, who: Principal = Depends(require_admin), repo: Repository = Depends(get_repo)):
    saved = await rules.save_settings(repo, {"review_mode": data.review_mode}, who.login)
    return {"review_mode": saved["review_mode"]}
