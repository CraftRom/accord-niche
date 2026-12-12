"""АУДИТ ДОСТУПІВ 1.65.0: ролі панелі, клієнтські сесії сайту, ручні зміни клієнта.

  • безповоротне видалення (товар, промокод) — лише адміністратор і з записом
    у журналі безпеки;
  • ручна зміна бонусів обмежена, не робить баланс відʼємним і пишеться в журнал;
  • блокування Telegram-профілю діє і в привʼязаному кабінеті сайту.
"""
import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from qa_common import Report, boot

directory = TemporaryDirectory(prefix="access-audit-")
app, Session, _bot = boot(str(Path(directory.name) / "access.db"))
c = TestClient(app)
r = Report("АУДИТ ДОСТУПІВ")

from shop import models as m  # noqa: E402


def login(name, password):
    response = c.post("/api/auth/login", json={"login": name, "password": password})
    return {"Authorization": "Bearer " + response.json()["access_token"]}


ADMIN = login("admin", "secret")
manager_password = "Qa-" + secrets.token_urlsafe(18)
created = c.post("/api/operators", headers=ADMIN,
                 json={"login": "qa-manager", "name": "QA", "password": manager_password, "role": "operator"})
r.check(created.status_code == 201, "адміністратор створює менеджера", created.text[:200])
MANAGER = login("qa-manager", manager_password)

# ------------------------------------------------------ безповоротні дії
product = c.post("/api/catalog/products", headers=ADMIN,
                 json={"name": "QA аромат", "brand": "QA Brand", "price": "100", "stock": 1})
r.check(product.status_code in (200, 201), "товар створено", product.text[:200])
product_id = product.json()["id"]
promo = c.post("/api/promos", headers=ADMIN, json={"code": "QAACCESS", "type": "percent", "value": "5"})
r.check(promo.status_code in (200, 201), "промокод створено", promo.text[:200])
promo_id = promo.json()["id"]

for path, label in [(f"/api/catalog/products/{product_id}/purge", "товар"),
                    (f"/api/promos/{promo_id}/purge", "промокод")]:
    r.check(c.delete(path, headers=MANAGER).status_code == 403, f"менеджер не може стерти {label} назавжди")

records = []


class Capture(logging.Handler):
    def emit(self, record):
        records.append(record)


logging.getLogger().addHandler(Capture())
logging.getLogger().setLevel(logging.INFO)

r.check(c.delete(f"/api/catalog/products/{product_id}/purge", headers=ADMIN).status_code == 204,
        "адміністратор стирає товар назавжди")
r.check(c.delete(f"/api/promos/{promo_id}/purge", headers=ADMIN).status_code == 204,
        "адміністратор стирає промокод назавжди")
purge_events = [x for x in records if getattr(x, "event", "") == "security.data.purged"]
r.check(len(purge_events) == 2 and all(getattr(x, "actor", "") == "admin" for x in purge_events),
        "кожне безповоротне видалення записане в журнал безпеки з автором", str(len(purge_events)))


# ------------------------------------------------------ ручні зміни клієнта
async def make_users():
    async with Session() as s:
        customer = m.User(tg_id=55501, first_name="QA", referral_code="QAREF1", bonus_balance=Decimal(10))
        blocked_tg = m.User(tg_id=55502, first_name="Blocked", referral_code="QAREF2", is_blocked=True)
        web_user = m.User(tg_id=-55503, first_name="Web", referral_code="QAREF3", bot_reachable=False)
        s.add_all([customer, blocked_tg, web_user])
        await s.commit()
        return customer.id, blocked_tg.id, web_user.id


customer_id, blocked_tg_id, web_user_id = asyncio.run(make_users())

too_long = c.patch(f"/api/customers/{customer_id}", headers=MANAGER,
                   json={"bonus_delta": "5", "bonus_reason": "x" * 65})
r.check(too_long.status_code == 422, "задовга причина бонусу — 422, а не 500 з бази", str(too_long.status_code))
huge = c.patch(f"/api/customers/{customer_id}", headers=MANAGER, json={"bonus_delta": "100000000000"})
r.check(huge.status_code == 422, "надвелика сума бонусу — 422, а не переповнення колонки", str(huge.status_code))
negative = c.patch(f"/api/customers/{customer_id}", headers=MANAGER, json={"bonus_delta": "-11"})
r.check(negative.status_code == 409, "списання понад баланс відхилено", negative.text[:200])
records.clear()
ok = c.patch(f"/api/customers/{customer_id}", headers=MANAGER, json={"bonus_delta": "-10", "is_blocked": True})
r.check(ok.status_code == 200 and Decimal(str(ok.json()["bonus_balance"])) == 0 and ok.json()["is_blocked"],
        "списання всього балансу й блокування проходять", ok.text[:200])
changed = [x for x in records if getattr(x, "event", "") == "security.customer.changed"]
r.check(len(changed) == 1 and getattr(changed[0], "actor", "") == "qa-manager"
        and "заблоковано" in getattr(changed[0], "reason", ""),
        "ручна зміна клієнта записана з автором і суттю змін")
records.clear()
c.patch(f"/api/customers/{customer_id}", headers=MANAGER, json={"is_blocked": True})
r.check(not [x for x in records if getattr(x, "event", "") == "security.customer.changed"],
        "повторне блокування вже заблокованого не засмічує журнал")


# ------------------------------------------------------ сайт: блокування
async def make_session():
    from api.routers.website_shop import _hash
    raw = secrets.token_urlsafe(48)
    async with Session() as s:
        account = m.WebsiteAccount(user_id=web_user_id, google_sub="qa-google", email="qa@example.com",
                                   linked_telegram_user_id=blocked_tg_id)
        s.add(account)
        await s.flush()
        s.add(m.WebsiteSession(account_id=account.id, token_hash=_hash(raw),
                               expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        await s.commit()
    return raw


from api.routers.website_shop import SESSION_NAME  # noqa: E402

raw = asyncio.run(make_session())
web = TestClient(app)
web.cookies.set(SESSION_NAME, raw)
profile = web.get("/api/web/profile")
r.check(profile.status_code == 403, "кабінет із привʼязаним заблокованим Telegram — 403", str(profile.status_code))

# ------------------------------------------------------ сайт: сторінка замовлення
from shop.entities import OrderStatus  # noqa: E402


async def make_orders():
    from api.routers.website_shop import _hash
    raw = secrets.token_urlsafe(48)
    async with Session() as s:
        owner = m.User(tg_id=-55601, first_name="Owner", referral_code="QAREF4", bot_reachable=False)
        stranger = m.User(tg_id=55602, first_name="Stranger", referral_code="QAREF5")
        s.add_all([owner, stranger])
        await s.flush()
        account = m.WebsiteAccount(user_id=owner.id, google_sub="qa-owner", email="owner@example.com")
        s.add(account)
        await s.flush()
        s.add(m.WebsiteSession(account_id=account.id, token_hash=_hash(raw),
                               expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
        old = m.Order(user_id=owner.id, status=OrderStatus.NEW, subtotal=Decimal("300"), discount=Decimal("30"),
                      total=Decimal("270"), payment_method="cod", contact_name="Шевченко Тарас",
                      contact_phone="+380501112233", delivery_city="Київ", delivery_address="Відділення №1",
                      delivery_method="warehouse", created_at=datetime.now(timezone.utc) - timedelta(days=400))
        s.add(old)
        await s.flush()
        s.add(m.OrderItem(order_id=old.id, name="Creed Aventus 5 мл", price=Decimal("150"), qty=2))
        # 70 новіших замовлень: давнє не потрапляє в першу сторінку історії.
        s.add_all([m.Order(user_id=owner.id, status=OrderStatus.DONE, subtotal=Decimal(1), total=Decimal(1),
                           created_at=datetime.now(timezone.utc) - timedelta(days=i)) for i in range(70)])
        foreign = m.Order(user_id=stranger.id, status=OrderStatus.NEW, subtotal=Decimal(5), total=Decimal(5))
        s.add(foreign)
        await s.commit()
        return raw, old.id, foreign.id


raw_owner, old_id, foreign_id = asyncio.run(make_orders())
owner_web = TestClient(app)
owner_web.cookies.set(SESSION_NAME, raw_owner)
page = owner_web.get(f"/api/web/orders/{old_id}")
body = page.json() if page.status_code == 200 else {}
r.check(page.status_code == 200 and body.get("can_cancel") is True and body.get("status") == "new"
        and body.get("items", [{}])[0].get("qty") == 2 and body.get("contact_name") == "Шевченко Тарас",
        "давнє замовлення (поза 60 останніми) має статус, склад і кнопку скасування", page.text[:300])
r.check(owner_web.get(f"/api/web/orders/{foreign_id}").status_code == 404, "чуже замовлення — 404, без подробиць")
r.check(TestClient(app).get(f"/api/web/orders/{old_id}").status_code in (401, 403), "без сесії сайту сторінка замовлення закрита")

# ------------------------------------------------------ накладна: дата магазину
from shop.services import waybill  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402


class _Shop:
    tz = ZoneInfo("Europe/Kyiv")


r.check(waybill._shop_today(_Shop()).utcoffset() == datetime.now(ZoneInfo("Europe/Kyiv")).utcoffset(),
        "дата накладної — за часом магазину, а не UTC контейнера")

raise SystemExit(1 if r.done() else 0)
