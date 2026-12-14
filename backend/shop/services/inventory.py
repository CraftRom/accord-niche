"""Millilitre inventory of an aroma («облік у мл») and unit costs.

A decant shop has one bottle per aroma and sells 2, 5 and 10 ml from it.
Separate stock numbers per volume drift apart: selling 10 ml must lower what
is left for 2 and 5 ml. When an aroma has an ``AromaInventory`` row, its
millilitres are the source and every volume's stock is ``ml // volume``.
All changes happen inside the caller's transaction (checkout, cancellation,
dashboard), on the same locked rows, so two orders cannot sell the same
millilitres.

Cost: for an aroma counted in millilitres the unit cost is
``volume × cost per ml`` (the weighted average of received bottles) plus
the SKU's packaging (atomizer); otherwise the hand-entered ``cost_price``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select

from shop import models as m


class InventoryError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def key_of(product) -> str:
    from shop.services.aroma_seo import group_key
    return group_key(product)


async def pool(session, product, *, lock: bool = False) -> m.AromaInventory | None:
    if product is None or not (product.name or "").strip():
        return None
    query = select(m.AromaInventory).where(m.AromaInventory.aroma_key == key_of(product))
    if lock:
        query = query.with_for_update()
    return await session.scalar(query)


async def volumes(session, key: str) -> list[m.Product]:
    """Every SKU of the aroma (the catalog is small; grouping uses the storefront rules)."""
    rows = (await session.scalars(select(m.Product))).all()
    return [p for p in rows if (p.name or "").strip() and key_of(p) == key]


async def sync(session, inventory: m.AromaInventory) -> list[int]:
    """Set each volume's stock from the millilitres. Returns the touched ids."""
    touched = []
    for product in await volumes(session, inventory.aroma_key):
        if product.volume_ml and product.volume_ml > 0:
            stock = max(0, inventory.ml) // product.volume_ml
            if product.stock != stock:
                product.stock = stock
                touched.append(product.id)
    inventory.updated_at = datetime.now(timezone.utc)
    return touched


async def after_stock_change(session, product, qty_delta: int) -> bool:
    """Move the aroma's millilitres with a SKU stock change (−reserve / +return).

    Returns False when the millilitres are not enough for a reserve; the
    caller rolls back. No-op (True) for an aroma not counted in millilitres.
    """
    inventory = await pool(session, product, lock=True)
    if inventory is None or not product.volume_ml:
        return True
    change = qty_delta * product.volume_ml
    if change < 0 and inventory.ml < -change:
        return False
    inventory.ml = max(0, inventory.ml + change)
    await sync(session, inventory)
    return True


def unit_cost(product, inventory: m.AromaInventory | None) -> Decimal | None:
    if inventory is not None and inventory.cost_per_ml is not None and product.volume_ml:
        cost = Decimal(product.volume_ml) * Decimal(inventory.cost_per_ml) + Decimal(product.packaging_cost or 0)
        return cost.quantize(Decimal("0.01"), ROUND_HALF_UP)
    return Decimal(product.cost_price) if product.cost_price is not None else None


async def cost_for(session, product) -> Decimal | None:
    return unit_cost(product, await pool(session, product))


async def receive(session, product_id: int, *, ml: int, cost: Decimal | None, label: str, actor: str) -> m.AromaInventory:
    """A bottle arrived (or the first count): add millilitres, average the cost per ml."""
    product = await session.get(m.Product, product_id)
    if product is None or not product.volume_ml:
        raise InventoryError(404, "Товар з об’ємом не знайдено")
    if ml <= 0:
        raise InventoryError(422, "Кількість мілілітрів має бути більшою за нуль")
    inventory = await pool(session, product, lock=True)
    if inventory is None:
        inventory = m.AromaInventory(aroma_key=key_of(product), ml=0)
        session.add(inventory)
    if cost is not None:
        known_ml = inventory.ml if inventory.cost_per_ml is not None else 0
        known_cost = Decimal(inventory.cost_per_ml or 0) * known_ml
        inventory.cost_per_ml = ((known_cost + Decimal(cost)) / (known_ml + ml)).quantize(Decimal("0.0001"), ROUND_HALF_UP)
    inventory.ml += ml
    session.add(m.InventoryMove(aroma_key=inventory.aroma_key, kind="receipt", ml=ml, cost=cost, label=label[:200], actor=actor))
    await sync(session, inventory)
    await session.commit()
    return inventory


async def write_off(session, product_id: int, *, ml: int, label: str, actor: str, kind: str = "writeoff") -> m.AromaInventory:
    """Spilled, tester, evaporation or a recount: remove millilitres."""
    product = await session.get(m.Product, product_id)
    inventory = await pool(session, product, lock=True)
    if inventory is None:
        raise InventoryError(404, "Для цього аромату облік у мл не ввімкнено")
    if ml <= 0 or ml > inventory.ml:
        raise InventoryError(422, f"Списати можна від 1 до {inventory.ml} мл")
    inventory.ml -= ml
    session.add(m.InventoryMove(aroma_key=inventory.aroma_key, kind=kind, ml=-ml, label=label[:200], actor=actor))
    await sync(session, inventory)
    await session.commit()
    return inventory


async def disable(session, product_id: int, actor: str) -> None:
    """Stop counting in millilitres; the volumes keep their last stock."""
    product = await session.get(m.Product, product_id)
    if product is None:
        raise InventoryError(404, "Товар не знайдено")
    inventory = await pool(session, product, lock=True)
    if inventory is None:
        return
    session.add(m.InventoryMove(aroma_key=inventory.aroma_key, kind="disabled", ml=0, label="Облік у мл вимкнено", actor=actor))
    await session.delete(inventory)
    await session.commit()


async def summary(session, product_id: int) -> dict:
    product = await session.get(m.Product, product_id)
    if product is None:
        raise InventoryError(404, "Товар не знайдено")
    inventory = await pool(session, product)
    key = key_of(product)
    moves = (await session.scalars(select(m.InventoryMove).where(m.InventoryMove.aroma_key == key)
                                   .order_by(m.InventoryMove.id.desc()).limit(20))).all()
    skus = sorted(await volumes(session, key), key=lambda p: (p.volume_ml or 0, p.id))
    return {
        "enabled": inventory is not None,
        "ml": inventory.ml if inventory else None,
        "cost_per_ml": str(inventory.cost_per_ml) if inventory and inventory.cost_per_ml is not None else None,
        "skus": [{"id": p.id, "name": p.name, "volume_ml": p.volume_ml, "stock": p.stock, "price": str(p.price),
                  "cost": (str(c) if (c := unit_cost(p, inventory)) is not None else None),
                  "packaging_cost": str(p.packaging_cost) if p.packaging_cost is not None else None} for p in skus],
        "moves": [{"id": mv.id, "kind": mv.kind, "ml": mv.ml, "cost": str(mv.cost) if mv.cost is not None else None,
                   "label": mv.label, "actor": mv.actor, "created_at": mv.created_at} for mv in moves],
    }
