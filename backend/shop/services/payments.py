"""Online card payments: LiqPay, WayForPay and plata by mono (Monobank acquiring).

The customer pays on the provider's page (card, Apple Pay, Google Pay); the
shop never sees card data. Each provider gives a payment page URL, which the
website opens and the Mini App opens with ``openLink``. The payment is
confirmed ONLY by the provider's signed server-to-server callback: the
customer's return to the site proves nothing. A confirmed payment moves the
order to «Оплачене» through the usual status change (customer message, CRM).

Configuration is in the environment (``.env.domains``), like other keys:

    PAYMENT_PROVIDER=liqpay | wayforpay | monobank   (empty — online payment off)
    LIQPAY_PUBLIC_KEY, LIQPAY_PRIVATE_KEY, LIQPAY_SANDBOX=0|1
    WAYFORPAY_MERCHANT_ACCOUNT, WAYFORPAY_SECRET_KEY, WAYFORPAY_MERCHANT_DOMAIN
    MONOBANK_TOKEN

See docs/PAYMENTS_UA.md for the step-by-step integration guide.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

import httpx

log = logging.getLogger("payments")

SITE = "https://accordniche.pp.ua"
CALLBACK = SITE + "/api/public/payments/{provider}"
RETURN = SITE + "/order/success?order={order_id}&payment=1"
TITLES = {"liqpay": "LiqPay", "wayforpay": "WayForPay", "monobank": "plata by mono"}
TIMEOUT = httpx.Timeout(15.0, connect=5.0)
PAID, FAILED, EXPIRED, REVERSED, PROCESSING, CREATED = "success", "failure", "expired", "reversed", "processing", "created"
FINAL = {PAID, FAILED, EXPIRED, REVERSED}


class PaymentError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass
class Callback:
    """A verified provider notification."""
    reference: str
    status: str
    amount: Decimal
    currency: str
    invoice_id: str = ""
    details: dict | None = None
    reply: dict | None = None      # WayForPay expects a signed JSON answer


def _env(name: str) -> str:
    return " ".join((os.getenv(name) or "").split()).strip("\"'")


def provider_name() -> str:
    name = _env("PAYMENT_PROVIDER").lower()
    return name if name in TITLES and _provider(name).configured() else ""


def public_config() -> dict:
    """What the storefront may know: whether online payment is on and by whom."""
    name = provider_name()
    return {"enabled": bool(name), "provider": name, "title": TITLES.get(name, "")}


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def reference_for(order_id: int, payment_id: int) -> str:
    return f"accord-{order_id}-{payment_id}"


def _description(order) -> str:
    return f"Оплата замовлення №{order.id} в ACCORD NICHE"


# ------------------------------------------------------------------ LiqPay
class LiqPay:
    """https://www.liqpay.ua/doc/api/internet_acquiring/checkout — data + signature."""
    name = "liqpay"
    checkout = "https://www.liqpay.ua/api/3/checkout"

    def configured(self) -> bool:
        return bool(_env("LIQPAY_PUBLIC_KEY") and _env("LIQPAY_PRIVATE_KEY"))

    @staticmethod
    def sign(data: str) -> str:
        key = _env("LIQPAY_PRIVATE_KEY")
        return base64.b64encode(hashlib.sha1((key + data + key).encode()).digest()).decode()

    async def create(self, order, payment) -> tuple[str, str]:
        params = {"version": 3, "public_key": _env("LIQPAY_PUBLIC_KEY"), "action": "pay",
                  "amount": float(payment.amount), "currency": "UAH", "description": _description(order),
                  "order_id": payment.reference, "language": "uk",
                  "result_url": RETURN.format(order_id=order.id), "server_url": CALLBACK.format(provider=self.name)}
        if _env("LIQPAY_SANDBOX") == "1":
            params["sandbox"] = 1
        data = base64.b64encode(json.dumps(params, ensure_ascii=False).encode()).decode()
        from urllib.parse import urlencode
        return self.checkout + "?" + urlencode({"data": data, "signature": self.sign(data)}), ""

    def verify(self, form: dict, headers: dict, raw: bytes) -> Callback:
        data, signature = form.get("data", ""), form.get("signature", "")
        if not data or not hmac.compare_digest(self.sign(data), signature):
            raise PaymentError(403, "Підпис LiqPay не збігається")
        body = json.loads(base64.b64decode(data))
        status = body.get("status", "")
        sandbox = status == "sandbox" and _env("LIQPAY_SANDBOX") == "1"
        mapped = (PAID if status in ("success", "wait_accept") or sandbox else
                  REVERSED if status in ("reversed", "refund") else
                  FAILED if status in ("failure", "error") else PROCESSING)
        return Callback(reference=body.get("order_id", ""), status=mapped, amount=money(body.get("amount", 0)),
                        currency=body.get("currency", ""), invoice_id=str(body.get("payment_id", "")),
                        details={"status": status, "paytype": body.get("paytype"), "sender_card_mask2": body.get("sender_card_mask2")})


# ------------------------------------------------------------------ WayForPay
class WayForPay:
    """https://wiki.wayforpay.com — CREATE_INVOICE and serviceUrl callbacks (HMAC-MD5)."""
    name = "wayforpay"
    api = "https://api.wayforpay.com/api"

    def configured(self) -> bool:
        return bool(_env("WAYFORPAY_MERCHANT_ACCOUNT") and _env("WAYFORPAY_SECRET_KEY"))

    @staticmethod
    def sign(*parts) -> str:
        line = ";".join(str(part) for part in parts)
        return hmac.new(_env("WAYFORPAY_SECRET_KEY").encode(), line.encode(), hashlib.md5).hexdigest()

    async def create(self, order, payment) -> tuple[str, str]:
        account = _env("WAYFORPAY_MERCHANT_ACCOUNT")
        domain = _env("WAYFORPAY_MERCHANT_DOMAIN") or "accordniche.pp.ua"
        amount = f"{payment.amount:.2f}"
        stamp = int(time.time())
        product = _description(order)
        body = {"transactionType": "CREATE_INVOICE", "merchantAccount": account, "merchantAuthType": "SimpleSignature",
                "merchantDomainName": domain, "apiVersion": 1, "language": "UA", "orderReference": payment.reference,
                "orderDate": stamp, "amount": amount, "currency": "UAH", "productName": [product],
                "productPrice": [amount], "productCount": [1], "serviceUrl": CALLBACK.format(provider=self.name),
                "returnUrl": RETURN.format(order_id=order.id),
                "merchantSignature": self.sign(account, domain, payment.reference, stamp, amount, "UAH", product, 1, amount)}
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.post(self.api, json=body)
        data = response.json() if response.content else {}
        if response.status_code != 200 or not data.get("invoiceUrl"):
            log.warning("WayForPay CREATE_INVOICE: %s %s", response.status_code, data.get("reason"),
                        extra={"event": "payment.create.failed", "provider": self.name})
            raise PaymentError(502, "Платіжна система не створила рахунок. Спробуйте ще раз або оберіть інший спосіб оплати")
        return data["invoiceUrl"], ""

    def verify(self, form: dict, headers: dict, raw: bytes) -> Callback:
        # Numbers as they were sent: the signature covers «590.00», not 590.0.
        body = json.loads(raw or b"{}", parse_float=str, parse_int=str)
        expected = self.sign(body.get("merchantAccount", ""), body.get("orderReference", ""), body.get("amount", ""),
                             body.get("currency", ""), body.get("authCode", ""), body.get("cardPan", ""),
                             body.get("transactionStatus", ""), body.get("reasonCode", ""))
        if body.get("merchantAccount") != _env("WAYFORPAY_MERCHANT_ACCOUNT") or \
                not hmac.compare_digest(expected, str(body.get("merchantSignature", ""))):
            raise PaymentError(403, "Підпис WayForPay не збігається")
        status = body.get("transactionStatus", "")
        mapped = (PAID if status == "Approved" else
                  REVERSED if status in ("Refunded", "Voided") else
                  FAILED if status in ("Declined",) else EXPIRED if status == "Expired" else PROCESSING)
        stamp = int(time.time())
        reply = {"orderReference": body.get("orderReference", ""), "status": "accept", "time": stamp,
                 "signature": self.sign(body.get("orderReference", ""), "accept", stamp)}
        return Callback(reference=body.get("orderReference", ""), status=mapped, amount=money(body.get("amount", 0)),
                        currency=body.get("currency", ""), details={"status": status, "cardPan": body.get("cardPan"),
                                                                    "paymentSystem": body.get("paymentSystem")},
                        reply=reply)


# ------------------------------------------------------------------ plata by mono
class Monobank:
    """https://api.monobank.ua/docs/acquiring.html — invoice/create, webhook with X-Sign (ECDSA)."""
    name = "monobank"
    api = "https://api.monobank.ua/api/merchant"
    _public_key: bytes | None = None
    _key_at: float = float("-inf")

    def configured(self) -> bool:
        return bool(_env("MONOBANK_TOKEN"))

    async def create(self, order, payment) -> tuple[str, str]:
        body = {"amount": int(payment.amount * 100), "ccy": 980,
                "merchantPaymInfo": {"reference": payment.reference, "destination": _description(order)},
                "redirectUrl": RETURN.format(order_id=order.id), "webHookUrl": CALLBACK.format(provider=self.name),
                "validity": 24 * 3600}
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.post(self.api + "/invoice/create", json=body, headers={"X-Token": _env("MONOBANK_TOKEN")})
        data = response.json() if response.content else {}
        if response.status_code != 200 or not data.get("pageUrl"):
            log.warning("Monobank invoice/create: %s %s", response.status_code, data.get("errCode"),
                        extra={"event": "payment.create.failed", "provider": self.name})
            raise PaymentError(502, "Платіжна система не створила рахунок. Спробуйте ще раз або оберіть інший спосіб оплати")
        return data["pageUrl"], data.get("invoiceId", "")

    async def public_key(self, refresh: bool = False) -> bytes | None:
        """The bank's key, cached. A refresh happens at most every 10 minutes: otherwise every
        forged webhook would make the shop call monobank (an amplifier for anyone who posts junk)."""
        stale = refresh and time.monotonic() - Monobank._key_at > 600
        if Monobank._public_key is None or stale:
            Monobank._key_at = time.monotonic()
            try:
                async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                    response = await client.get(self.api + "/pubkey", headers={"X-Token": _env("MONOBANK_TOKEN")})
                if response.status_code != 200:
                    raise ValueError(f"HTTP {response.status_code}")
                Monobank._public_key = base64.b64decode(response.json()["key"])
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                log.warning("Monobank: не вдалося отримати публічний ключ", exc_info=True,
                            extra={"event": "payment.pubkey.failed", "provider": self.name})
                if Monobank._public_key is None:
                    # monobank retries undelivered webhooks; 503 lets it try again later.
                    raise PaymentError(503, "Не вдалося перевірити підпис monobank. Спробуйте пізніше") from None
        return Monobank._public_key

    @staticmethod
    def _valid(pem: bytes, raw: bytes, signature: str) -> bool:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        try:
            key = serialization.load_pem_public_key(pem)
            key.verify(base64.b64decode(signature), raw, ec.ECDSA(hashes.SHA256()))
            return True
        except (InvalidSignature, ValueError, TypeError):
            return False

    async def verify_async(self, raw: bytes, signature: str) -> Callback:
        # The key rotates rarely; on a mismatch read it again once.
        if not signature or not (self._valid(await self.public_key(), raw, signature)
                                 or self._valid(await self.public_key(refresh=True) or b"", raw, signature)):
            raise PaymentError(403, "Підпис Monobank не збігається")
        body = json.loads(raw)
        status = body.get("status", "")
        mapped = (PAID if status == "success" else REVERSED if status == "reversed" else
                  FAILED if status == "failure" else EXPIRED if status == "expired" else PROCESSING)
        return Callback(reference=body.get("reference", ""), status=mapped, amount=money(Decimal(body.get("amount", 0)) / 100),
                        currency="UAH" if body.get("ccy") == 980 else str(body.get("ccy", "")),
                        invoice_id=body.get("invoiceId", ""),
                        details={"status": status, "maskedPan": (body.get("paymentInfo") or {}).get("maskedPan"),
                                 "modifiedDate": body.get("modifiedDate")})


PROVIDERS = {"liqpay": LiqPay(), "wayforpay": WayForPay(), "monobank": Monobank()}


def _provider(name: str):
    return PROVIDERS[name]


# ------------------------------------------------------------------ flow
async def start(repo, order) -> "object":
    """A payment page for this order (reuses an open one of the same amount)."""
    from sqlalchemy import select
    from shop import models as m
    from shop.entities import OrderStatus
    name = provider_name()
    if not name:
        raise PaymentError(409, "Онлайн-оплата зараз недоступна")
    if order.payment_method != "online":
        raise PaymentError(409, "Це замовлення оплачується іншим способом")
    if order.status not in (OrderStatus.NEW, OrderStatus.ACCEPTED):
        raise PaymentError(409, "Замовлення вже оплачене або закрите")
    amount = money(order.total)
    if amount <= 0:
        raise PaymentError(409, "Оплата не потрібна: сума замовлення 0 грн")
    # Two quick taps on «Оплатити» must not open two invoices: the customer could pay both.
    await repo.s.execute(select(m.Order.id).where(m.Order.id == order.id).with_for_update())
    rows = (await repo.s.scalars(select(m.Payment).where(m.Payment.order_id == order.id)
                                 .order_by(m.Payment.id.desc()))).all()
    if any(row.status == PAID for row in rows):
        raise PaymentError(409, "Замовлення вже оплачене")
    for row in rows:
        if row.status in (CREATED, PROCESSING) and row.provider == name and row.amount == amount and row.page_url:
            age = datetime.now(timezone.utc) - (row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=timezone.utc))
            if age.total_seconds() < 12 * 3600:
                return row
    payment = m.Payment(order_id=order.id, provider=name, reference="pending", amount=amount, details={})
    repo.s.add(payment)
    await repo.s.flush()
    payment.reference = reference_for(order.id, payment.id)
    payment.page_url, payment.invoice_id = await _provider(name).create(order, payment)
    await repo.s.commit()
    log.info("Створено онлайн-оплату замовлення №%s", order.id,
             extra={"event": "payment.created", "orderId": order.id, "provider": name})
    return payment


async def verify(name: str, form: dict, headers: dict, raw: bytes) -> Callback:
    if name not in PROVIDERS or not _provider(name).configured():
        raise PaymentError(404, "Невідома платіжна система")
    if name == "monobank":
        return await _provider(name).verify_async(raw, headers.get("x-sign", ""))
    return _provider(name).verify(form, headers, raw)


async def apply(repo, callback: Callback, provider: str) -> str:
    """Record a verified callback; a confirmed payment moves the order to «Оплачене»."""
    from sqlalchemy import select
    from shop import models as m
    from shop.entities import OrderStatus
    payment = await repo.s.scalar(select(m.Payment).where(m.Payment.reference == callback.reference,
                                                          m.Payment.provider == provider).with_for_update())
    if payment is None:
        raise PaymentError(404, "Платіж не знайдено")
    if callback.status == PAID and (callback.amount != payment.amount or callback.currency not in ("UAH", "980")):
        log.error("Сума оплати не збігається: замовлення №%s, очікували %s, отримали %s %s", payment.order_id,
                  payment.amount, callback.amount, callback.currency,
                  extra={"event": "payment.amount_mismatch", "orderId": payment.order_id, "provider": provider})
        raise PaymentError(409, "Сума оплати не збігається із замовленням")
    previous = payment.status
    if previous == PAID and callback.status != REVERSED:
        return previous  # a late «processing» never undoes a confirmed payment
    payment.status = callback.status
    payment.invoice_id = callback.invoice_id or payment.invoice_id
    payment.details = {**(payment.details or {}), **{k: v for k, v in (callback.details or {}).items() if v is not None}}
    payment.updated_at = datetime.now(timezone.utc)
    if callback.status == PAID and previous != PAID:
        payment.paid_at = payment.updated_at
        other = await repo.s.scalar(select(m.Payment.reference).where(
            m.Payment.order_id == payment.order_id, m.Payment.id != payment.id, m.Payment.status == PAID).limit(1))
        if other:
            # The customer paid two invoices of the same order: the second payment must be refunded.
            log.error("Замовлення №%s оплачено двічі (%s і %s) — поверніть один платіж у кабінеті %s",
                      payment.order_id, other, payment.reference, TITLES[provider],
                      extra={"event": "payment.duplicate", "orderId": payment.order_id})
    await repo.s.commit()
    if callback.status == PAID and previous != PAID:
        from shop.services import shop_service
        order = await repo.get_order(payment.order_id)
        if order is not None and order.status in (OrderStatus.NEW, OrderStatus.ACCEPTED):
            if order.status == OrderStatus.NEW:
                await shop_service.change_order_status(repo, order, OrderStatus.ACCEPTED, origin="payment")
                order = await repo.get_order(payment.order_id)
            await shop_service.change_order_status(repo, order, OrderStatus.PAID, origin="payment")
        elif order is not None and order.status != OrderStatus.PAID:
            # E.g. the customer paid an order the manager had already cancelled: money came, nobody expects it.
            log.error("Замовлення №%s оплачено онлайн, але воно в статусі «%s» — поверніть кошти або відновіть замовлення",
                      payment.order_id, order.status.value, extra={"event": "payment.unexpected", "orderId": payment.order_id})
        log.info("Замовлення №%s оплачено онлайн (%s)", payment.order_id, TITLES[provider],
                 extra={"event": "payment.paid", "orderId": payment.order_id, "provider": provider})
    elif callback.status == REVERSED and previous == PAID:
        log.error("Оплату замовлення №%s повернуто через %s — перевірте замовлення", payment.order_id,
                  TITLES[provider], extra={"event": "payment.reversed", "orderId": payment.order_id})
    return payment.status


def summary(payments) -> dict:
    """The latest payment of an order for the customer and the dashboard."""
    rows = sorted(payments, key=lambda p: p.id, reverse=True)
    paid = next((p for p in rows if p.status == PAID), None)
    latest = paid or (rows[0] if rows else None)
    if latest is None:
        return {"status": "none"}
    return {"status": latest.status, "provider": latest.provider, "title": TITLES.get(latest.provider, latest.provider),
            "amount": str(latest.amount), "paid_at": latest.paid_at, "reference": latest.reference}
