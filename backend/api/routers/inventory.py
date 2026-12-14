"""Millilitre inventory of aromas, bottle receipts, write-offs and the margin report."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from api.auth import Principal, require_admin
from shop import models as m
from shop.repo.base import Repository
from shop.repo.factory import get_repo
from shop.services import inventory

router = APIRouter(dependencies=[Depends(require_admin)])


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ml: int = Field(gt=0, le=100000)
    cost: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)
    label: str = Field("", max_length=200)


class WriteOff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ml: int = Field(gt=0, le=100000)
    label: str = Field("", max_length=200)


def _changed():
    from shop.services import storefront
    storefront._cache.clear()


async def _run(coro):
    try:
        result = await coro
    except inventory.InventoryError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    _changed()
    return result


@router.get("/products/{product_id}")
async def summary(product_id: int, repo: Repository = Depends(get_repo)):
    return await _run(inventory.summary(repo.s, product_id))


@router.post("/products/{product_id}/receipts", status_code=201)
async def receive(product_id: int, data: Receipt, who: Principal = Depends(require_admin), repo: Repository = Depends(get_repo)):
    await _run(inventory.receive(repo.s, product_id, ml=data.ml, cost=data.cost, label=data.label.strip(), actor=who.login))
    return await _run(inventory.summary(repo.s, product_id))


@router.post("/products/{product_id}/write-offs", status_code=201)
async def write_off(product_id: int, data: WriteOff, who: Principal = Depends(require_admin), repo: Repository = Depends(get_repo)):
    await _run(inventory.write_off(repo.s, product_id, ml=data.ml, label=data.label.strip(), actor=who.login))
    return await _run(inventory.summary(repo.s, product_id))


@router.delete("/products/{product_id}")
async def disable(product_id: int, who: Principal = Depends(require_admin), repo: Repository = Depends(get_repo)):
    await _run(inventory.disable(repo.s, product_id, who.login))
    return await _run(inventory.summary(repo.s, product_id))


@router.get("/margin")
async def margin(days: int = Query(30, ge=1, le=366), repo: Repository = Depends(get_repo)):
    """Revenue, cost and margin of completed sales; items without a known cost are counted apart."""
    from shop.services.order_business import BUSINESS_SALE
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (await repo.s.execute(
        select(m.OrderItem.name, m.OrderItem.qty, m.OrderItem.price, m.OrderItem.unit_cost)
        .join(m.Order, m.Order.id == m.OrderItem.order_id)
        .where(m.Order.business_state == BUSINESS_SALE,
               func.coalesce(m.Order.business_state_at, m.Order.created_at) >= since))).all()
    revenue = cost = covered = Decimal(0)
    by_name: dict[str, dict] = {}
    for name, qty, price, unit_cost in rows:
        line = Decimal(price) * qty
        revenue += line
        item = by_name.setdefault(name, {"name": name, "qty": 0, "revenue": Decimal(0), "cost": Decimal(0), "known": True})
        item["qty"] += qty
        item["revenue"] += line
        if unit_cost is None:
            item["known"] = False
            continue
        covered += line
        cost += Decimal(unit_cost) * qty
        item["cost"] += Decimal(unit_cost) * qty
    top = sorted((i for i in by_name.values() if i["known"]), key=lambda i: i["revenue"] - i["cost"], reverse=True)[:10]
    money = lambda value: str(value.quantize(Decimal("0.01")))
    return {
        "days": days, "revenue": money(revenue), "covered_revenue": money(covered), "cost": money(cost),
        "margin": money(covered - cost),
        "margin_percent": float(round((covered - cost) / covered * 100, 1)) if covered else None,
        "unknown_cost_revenue": money(revenue - covered),
        "top": [{"name": i["name"], "qty": i["qty"], "revenue": money(i["revenue"]), "cost": money(i["cost"]),
                 "margin": money(i["revenue"] - i["cost"])} for i in top],
    }
