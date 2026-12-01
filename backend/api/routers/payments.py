"""Online payment: provider callbacks, the customer's «pay» button, payment status."""
from __future__ import annotations

import json
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select

from api.auth import require_staff
from api.webapp_auth import require_webapp_user
from shop import models as m
from shop.repo.base import Repository
from shop.repo.factory import get_repo
from shop.services import payments

public = APIRouter()
web = APIRouter()
mini = APIRouter()
admin = APIRouter(dependencies=[Depends(require_staff)])


def _raise(exc: payments.PaymentError):
    raise HTTPException(exc.status, str(exc)) from None


async def _payments(repo, order_id: int):
    return (await repo.s.scalars(select(m.Payment).where(m.Payment.order_id == order_id))).all()


async def _status(repo, order) -> dict:
    return {"order_id": order.id, "order_status": order.status.value, "total": str(order.total),
            **payments.summary(await _payments(repo, order.id))}


# ---------------------------------------------------------------- callbacks
@public.post("/{provider}", include_in_schema=False)
async def callback(provider: str, request: Request, repo: Repository = Depends(get_repo)):
    """Server-to-server notification from LiqPay / WayForPay / plata by mono."""
    raw = await request.body()
    form = {}
    if request.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
        form = {key: values[0] for key, values in parse_qs(raw.decode("utf-8", "replace")).items()}
    try:
        verified = await payments.verify(provider, form, {k.lower(): v for k, v in request.headers.items()}, raw)
        await payments.apply(repo, verified, provider)
    except payments.PaymentError as exc:
        from shop import security_log
        if exc.status == 403:
            security_log.record("payment.signature.rejected", reason=provider)
        _raise(exc)
    except (ValueError, KeyError, json.JSONDecodeError):
        raise HTTPException(400, "Некоректне повідомлення платіжної системи") from None
    if verified.reply is not None:
        return JSONResponse(verified.reply)
    return Response(status_code=200)


# ---------------------------------------------------------------- website
async def _website_order(request, repo, order_id):
    from api.routers.website_shop import _required_account
    from shop.services.website_identity import _owned_user_ids
    account = await _required_account(request, repo)
    order = await repo.get_order(order_id)
    if order is None or order.user_id not in await _owned_user_ids(repo, account):
        raise HTTPException(404, "Замовлення не знайдено")
    return order


@web.post("/orders/{order_id}/pay")
async def website_pay(order_id: int, request: Request, repo: Repository = Depends(get_repo)):
    from api.routers.website_shop import _require_csrf
    _require_csrf(request)
    order = await _website_order(request, repo, order_id)
    try:
        payment = await payments.start(repo, order)
    except payments.PaymentError as exc:
        _raise(exc)
    return {"url": payment.page_url, "provider": payment.provider}


@web.get("/orders/{order_id}/payment")
async def website_payment(order_id: int, request: Request, response: Response, repo: Repository = Depends(get_repo)):
    response.headers["Cache-Control"] = "no-store"
    return await _status(repo, await _website_order(request, repo, order_id))


# ---------------------------------------------------------------- Mini App
async def _mini_order(repo, user, order_id):
    order = await repo.get_order(order_id)
    if order is None or order.user_id != user.id:
        raise HTTPException(404, "Замовлення не знайдено")
    return order


@mini.post("/orders/{order_id}/pay")
async def mini_pay(order_id: int, user=Depends(require_webapp_user), repo: Repository = Depends(get_repo)):
    order = await _mini_order(repo, user, order_id)
    try:
        payment = await payments.start(repo, order)
    except payments.PaymentError as exc:
        _raise(exc)
    return {"url": payment.page_url, "provider": payment.provider}


@mini.get("/orders/{order_id}/payment")
async def mini_payment(order_id: int, user=Depends(require_webapp_user), repo: Repository = Depends(get_repo)):
    return await _status(repo, await _mini_order(repo, user, order_id))


# ---------------------------------------------------------------- dashboard
@admin.get("/config")
async def config():
    """Which provider is on (no keys): for the settings page and the order card."""
    return payments.public_config()


@admin.get("/orders/{order_id}")
async def order_payments(order_id: int, repo: Repository = Depends(get_repo)):
    rows = sorted(await _payments(repo, order_id), key=lambda p: p.id, reverse=True)
    return {"summary": payments.summary(rows), "items": [
        {"id": p.id, "provider": p.provider, "title": payments.TITLES.get(p.provider, p.provider), "reference": p.reference,
         "invoice_id": p.invoice_id, "amount": str(p.amount), "status": p.status, "created_at": p.created_at,
         "paid_at": p.paid_at, "card": (p.details or {}).get("sender_card_mask2") or (p.details or {}).get("cardPan")
         or (p.details or {}).get("maskedPan")} for p in rows]}
