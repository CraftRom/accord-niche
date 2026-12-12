"""АРТИКУЛИ 1.66.0: стандарт A-ГГГГ-НННННН-К, пошук відхилень і виправлення.

  • формат, контрольна цифра GS1 mod-10, номер = ID товару, група = ID бренду;
  • новий товар одразу отримує артикул стандарту;
  • міграція виправляє будь-які старі й «биті» артикули, старі стають псевдонімами;
  • пошук панелі, імпорт і пошук за артикулом знаходять товар і за старим;
  • фід Google Merchant лишає старий артикул як g:id;
  • перегляд звіту — менеджер, виправлення — лише адміністратор.
"""
import asyncio
import importlib.util
import secrets
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from qa_common import Report, boot

directory = TemporaryDirectory(prefix="sku-standard-")
app, Session, _bot = boot(str(Path(directory.name) / "sku.db"))
c = TestClient(app)
r = Report("АРТИКУЛИ")

from shop import models as m  # noqa: E402
from shop.repo.sql import SqlRepository  # noqa: E402
from shop.services import sku  # noqa: E402

# ------------------------------------------------------------- сам стандарт
built = sku.build(12, 4571)
r.check(built == "A-0012-004571-4" == sku.EXAMPLE, "формат A-ГГГГ-НННННН-К", built)
r.check(sku.problem(built, 4571) is None, "власний артикул проходить перевірку")
for i in range(len(built)):
    if built[i].isdigit():
        typo = built[:i] + str((int(built[i]) + 1) % 10) + built[i + 1:]
        if sku.problem(typo, 4571) is None:
            r.check(False, "контрольна цифра ловить помилку в будь-якій одній цифрі", typo)
            break
else:
    r.check(True, "контрольна цифра ловить помилку в будь-якій одній цифрі")
r.check(sku.problem("A-0012-004571-4", 4572) == "номер не збігається з товаром", "чужий номер — відхилення")
r.check(sku.problem("ELF-CREE-G452A25H", 1) == "формат", "старий формат ELF-CREE-… — відхилення")
r.check(sku.problem("", 1) == "порожній", "порожній артикул — відхилення")
r.check(sku.canonical(" a 0012 004571 4 ") == "A-0012-004571-4", "введення з пробілами й малими літерами нормалізується")
r.check(sku.build(None, 7) == "A-0000-000007-" + str(sku.check_digit("0000000007")), "товар без бренду — код 0000")
r.check(sku.problem(sku.build(5, 1234567), 1234567) is None, "ID понад 6 цифр не ламає формат")

# ------------------------------------------------------------- HTTP: нові товари
A = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"login": "admin", "password": "secret"}).json()["access_token"]}
pw = "Qa-" + secrets.token_urlsafe(18)
c.post("/api/operators", headers=A, json={"login": "qa-sku", "name": "QA", "password": pw, "role": "operator"})
M = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"login": "qa-sku", "password": pw}).json()["access_token"]}

brand = c.post("/api/catalog/brands", headers=A, json={"name": "Creed"}).json()
p_brand = c.post("/api/catalog/products", headers=A, json={"name": "Aventus 2 мл", "price": "10", "brand_id": brand["id"]}).json()
p_none = c.post("/api/catalog/products", headers=A, json={"name": "Без бренду", "price": "10", "sku": "MY-OWN", "external_sku": "SUPPLIER-77"}).json()
r.check(p_brand["sku"] == sku.build(brand["id"], p_brand["id"]), "код групи = ID бренду", p_brand["sku"])
r.check(p_none["sku"] == sku.build(None, p_none["id"]) and p_none.get("external_sku") == "SUPPLIER-77",
        "артикул постачальника лишається зовнішнім, системний — за стандартом", str(p_none)[:300])
audit = c.get("/api/catalog/sku-audit", headers=M).json()
r.check(audit["count"] == 0, "нові товари не потрапляють у звіт відхилень", str(audit)[:200])


# ------------------------------------------------------------- биті артикули
async def seed_broken():
    async with Session() as s:
        rows = [
            m.Product(name="Старий формат", name_lower="старий формат", sku="ELF-CREE-G452A25H", price=Decimal(1), brand_id=brand["id"], brand="Creed"),
            m.Product(name="Легасі", name_lower="легасі", sku="ELF-LEG-00000042", price=Decimal(1)),
            m.Product(name="Хибна цифра", name_lower="хибна цифра", sku="A-0000-000099-0", price=Decimal(1)),
        ]
        s.add_all(rows)
        await s.commit()
        rows[2].sku = "A-0000-999999-" + str(sku.check_digit("0000999999"))
        await s.commit()
        return [x.id for x in rows]


broken_ids = asyncio.run(seed_broken())
audit = c.get("/api/catalog/sku-audit", headers=M).json()
r.check(audit["count"] == 3 and {x["id"] for x in audit["items"]} == set(broken_ids),
        "звіт знаходить старий формат, легасі й чужий номер", str(audit)[:300])
r.check(c.post("/api/catalog/sku-audit/fix", headers=M).status_code == 403, "менеджер не може масово змінити артикули")
fixed = c.post("/api/catalog/sku-audit/fix", headers=A)
r.check(fixed.status_code == 200 and fixed.json()["fixed"] == 3, "адміністратор виправляє всі відхилення", fixed.text[:200])
r.check(c.get("/api/catalog/sku-audit", headers=M).json()["count"] == 0, "після виправлення відхилень немає")
r.check(c.post("/api/catalog/sku-audit/fix", headers=A).json()["fixed"] == 0, "повторне виправлення нічого не змінює")


async def lookups():
    async with Session() as s:
        repo = SqlRepository(s)
        old = await repo.get_product_by_sku("ELF-CREE-G452A25H")
        r.check(old is not None and old.id == broken_ids[0] and sku.problem(old.sku, old.id) is None,
                "за старим артикулом знаходиться товар із новим")
        r.check(old.sku.startswith(f"A-{brand['id']:04d}-"), "старий товар отримав код свого бренду", old.sku)
        lower = await repo.get_product_by_sku("elf-cree-g452a25h")
        r.check(lower is not None and lower.id == broken_ids[0], "старий артикул шукається без урахування регістру")
        typed = await repo.get_product_by_sku(old.sku.replace("-", " ").lower())
        r.check(typed is not None and typed.id == old.id, "новий артикул знаходиться навіть набраний з пробілами")
        found = await repo.list_products(search="G452A25H")
        r.check([p.id for p in found] == [broken_ids[0]], "пошук панелі знаходить товар за частиною старого артикула")
        merchant = await sku.first_aliases(s, [broken_ids[0], p_brand["id"]])
        r.check(merchant == {broken_ids[0]: "ELF-CREE-G452A25H"},
                "Merchant: виправлений товар лишається під старим g:id, новий — під своїм", str(merchant))
        await repo.purge_product(broken_ids[0])
        r.check(await repo.get_product_by_sku("ELF-CREE-G452A25H") is None, "стертий товар не знаходиться за старим артикулом")


asyncio.run(lookups())

# ------------------------------------------------------------- міграція
spec = importlib.util.spec_from_file_location("sku_migration", "alembic/versions/c3a7e9d1b5f2_sku_standard.py")
mig = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mig)
with create_engine("sqlite:///:memory:").begin() as conn:
    conn.execute(text("CREATE TABLE products (id INTEGER PRIMARY KEY, brand_id INTEGER, sku VARCHAR(32) NOT NULL UNIQUE)"))
    good = sku.build(3, 4)
    clash = sku.build(None, 2)  # стандартний артикул товару 2 «вкрадений» товаром 1
    for pid, brand_id, value in [(1, None, clash), (2, 3, "ELF-CREE-G452A25H"), (3, None, "ELF-LEG-00000003"), (4, 3, good)]:
        conn.execute(text("INSERT INTO products VALUES (:i, :b, :v)"), {"i": pid, "b": brand_id, "v": value})
    with Operations.context(MigrationContext.configure(conn)):
        mig.upgrade()
    rows = {x.id: x.sku for x in conn.execute(text("SELECT id, sku FROM products"))}
    aliases = {x.sku: x.product_id for x in conn.execute(text("SELECT sku, product_id FROM product_sku_aliases"))}
    r.check(all(sku.problem(v, k) is None for k, v in rows.items()), "міграція приводить усі артикули до стандарту", str(rows))
    r.check(rows[4] == good, "правильний артикул міграція не чіпає")
    r.check(rows[2] == sku.build(3, 2) and rows[3] == sku.build(None, 3), "код групи береться з бренду", str(rows))
    r.check(aliases.get("ELF-CREE-G452A25H") == 2 and aliases.get("ELF-LEG-00000003") == 3 and aliases.get(clash) == 1,
            "усі старі артикули збережені псевдонімами", str(aliases))
    with Operations.context(MigrationContext.configure(conn)):
        mig.downgrade()
    back = {x.id: x.sku for x in conn.execute(text("SELECT id, sku FROM products"))}
    r.check(back[2] == "ELF-CREE-G452A25H" and back[4] == good, "відкат повертає попередні артикули", str(back))

raise SystemExit(1 if r.done() else 0)
