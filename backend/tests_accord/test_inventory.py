"""Millilitre inventory: one bottle serves every volume; costs and margin."""
from decimal import Decimal

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.auth import Principal, require_admin, require_staff
from api.routers import catalog, inventory as inventory_router, shop as mini
from api.webapp_auth import require_webapp_user
from shop import models as m
from shop.entities import Order, OrderLine, OperatorRole
from shop.repo.factory import get_repo
from shop.repo.sql import SqlRepository
from shop.services import inventory

ADMIN = Principal(login='owner', name='Owner', role=OperatorRole.SYSADMIN, operator_id=0)


@pytest_asyncio.fixture
async def env():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as connection:
        await connection.run_sync(m.Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        session.add_all([
            m.User(id=1, tg_id=111, referral_code='a'),
            *[m.Product(id=pid, sku=f'AV-{ml}', brand='Creed', name=f'Aventus {ml} мл', volume_ml=ml, price=Decimal(price),
                        stock=50, is_active=True, name_lower='', packaging_cost=Decimal('15'))
              for pid, ml, price in ((2, 2, '260'), (5, 5, '590'), (10, 10, '1090'))],
            m.Product(id=20, sku='LY-5', brand='PdM', name='Layton 5 мл', volume_ml=5, price=Decimal('450'), stock=4,
                      is_active=True, name_lower='', cost_price=Decimal('180')),
        ])
        await session.commit()
        repo = SqlRepository(session)
        app = FastAPI()
        app.include_router(inventory_router.router, prefix='/api/inventory')
        app.include_router(catalog.router, prefix='/api/catalog')
        app.include_router(mini.router, prefix='/api/shop')
        app.dependency_overrides[get_repo] = lambda: repo
        app.dependency_overrides[require_admin] = lambda: ADMIN
        app.dependency_overrides[require_staff] = lambda: ADMIN
        app.dependency_overrides[require_webapp_user] = lambda: m.User(id=1, tg_id=111)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='https://dashboard.accordniche.pp.ua') as http:
            yield http, repo, session
    await engine.dispose()


async def stocks(session):
    rows = (await session.execute(select(m.Product.id, m.Product.stock).order_by(m.Product.id))).all()
    session.expire_all()
    return dict(rows)


async def checkout(repo, session, lines):
    session.add_all([m.CartItem(user_id=1, product_id=pid, qty=qty) for pid, qty in lines])
    await session.commit()
    order_lines = [OrderLine(product_id=pid, name=f'#{pid}', qty=qty,
                             price=(await session.get(m.Product, pid)).price) for pid, qty in lines]
    subtotal = sum(line.price * line.qty for line in order_lines)
    return await repo.create_checkout_order_atomic(Order(id=0, user_id=1, total=subtotal, subtotal=subtotal), order_lines)


@pytest.mark.asyncio
async def test_bottle_sets_every_volume_and_averages_the_cost(env):
    http, repo, session = env
    data = (await http.post('/api/inventory/products/5/receipts', json={'ml': 100, 'cost': '9000', 'label': 'Флакон 100 мл, партія A1'})).json()
    assert data['enabled'] and data['ml'] == 100 and data['cost_per_ml'] == '90.0000'
    assert {s['volume_ml']: s['stock'] for s in data['skus']} == {2: 50, 5: 20, 10: 10}
    assert {s['volume_ml']: s['cost'] for s in data['skus']} == {2: '195.00', 5: '465.00', 10: '915.00'}, '90/ml × volume + 15 atomizer'
    data = (await http.post('/api/inventory/products/2/receipts', json={'ml': 50, 'cost': '3000'})).json()
    assert data['ml'] == 150 and data['cost_per_ml'] == '80.0000', 'weighted: (9000 + 3000) / 150'
    assert (await stocks(session))[20] == 4, 'another aroma is untouched'


@pytest.mark.asyncio
async def test_checkout_takes_millilitres_and_shrinks_other_volumes(env):
    http, repo, session = env
    await http.post('/api/inventory/products/5/receipts', json={'ml': 12, 'cost': '1200'})
    assert (await stocks(session))[2] == 6 and (await stocks(session))[10] == 1
    order, status = await checkout(repo, session, [(10, 1)])
    assert status == 'created'
    assert (await stocks(session)) | {} == {2: 1, 5: 0, 10: 0, 20: 4}, '12 − 10 = 2 ml left: one 2 ml'
    item = await session.scalar(select(m.OrderItem).where(m.OrderItem.order_id == order.id))
    assert item.unit_cost == Decimal('1015.00'), '10 × 100/ml + 15'


@pytest.mark.asyncio
async def test_two_volumes_cannot_sell_the_same_millilitres(env):
    http, repo, session = env
    await http.post('/api/inventory/products/5/receipts', json={'ml': 12})
    # 5 ml (stock 2) + 10 ml (stock 1) each fit alone, together they need 15 ml.
    order, status = await checkout(repo, session, [(5, 1), (10, 1)])
    assert order is None and status == 'stock'
    assert (await stocks(session))[5] == 2, 'rolled back'
    left = await session.scalar(select(m.AromaInventory.ml))
    assert left == 12


@pytest.mark.asyncio
async def test_cancellation_and_manual_changes_follow_the_bottle(env):
    http, repo, session = env
    await http.post('/api/inventory/products/5/receipts', json={'ml': 20})
    assert (await repo.adjust_stock(5, -2)) is not None
    assert await session.scalar(select(m.AromaInventory.ml)) == 10
    assert (await stocks(session))[10] == 1
    await repo.adjust_stock(5, 1)
    assert await session.scalar(select(m.AromaInventory.ml)) == 15
    await http.patch('/api/catalog/products/2/stock', json={'stock': 99})
    assert (await stocks(session))[2] == 7, 'a typed stock follows the bottle (15 // 2)'
    data = (await http.post('/api/inventory/products/5/write-offs', json={'ml': 5, 'label': 'Тестер'})).json()
    assert data['ml'] == 10 and data['moves'][0]['kind'] == 'writeoff' and data['moves'][0]['ml'] == -5
    assert (await http.post('/api/inventory/products/5/write-offs', json={'ml': 11})).status_code == 422
    new = (await http.post('/api/catalog/products', json={'name': 'Aventus 3 мл', 'brand': 'Creed', 'volume_ml': 3,
                                                          'price': '400', 'stock': 0})).json()
    assert new['stock'] == 3, 'a new volume of the aroma is counted from the bottle'
    await http.delete('/api/inventory/products/5')
    assert (await http.get('/api/inventory/products/5')).json()['enabled'] is False
    assert (await repo.adjust_stock(5, -1)) is not None, 'back to plain stock numbers'


@pytest.mark.asyncio
async def test_costs_never_reach_the_mini_app_and_old_put_keeps_them(env):
    http, repo, session = env
    admin = (await http.get('/api/catalog/products/20')).json()
    assert admin['cost_price'] == '180.00'
    shop = (await http.get('/api/shop/products/20')).json()
    assert 'cost_price' not in shop and 'packaging_cost' not in shop
    await http.put('/api/catalog/products/20', json={'name': 'Layton 5 мл', 'brand': 'PdM', 'volume_ml': 5, 'price': '450', 'stock': 4})
    assert (await http.get('/api/catalog/products/20')).json()['cost_price'] == '180.00'
    await http.patch('/api/catalog/products/20', json={'cost_price': None})
    assert (await http.get('/api/catalog/products/20')).json()['cost_price'] is None


@pytest.mark.asyncio
async def test_margin_report(env):
    http, repo, session = env
    await http.post('/api/inventory/products/5/receipts', json={'ml': 100, 'cost': '9000'})
    order, _ = await checkout(repo, session, [(5, 2), (20, 1)])
    plain, _ = await checkout(repo, session, [(2, 1)])
    for row_id in (order.id, plain.id):
        row = await session.get(m.Order, row_id)
        row.business_state = 'sale'
    item = await session.scalar(select(m.OrderItem).where(m.OrderItem.order_id == plain.id))
    item.unit_cost = None  # sold before costs were known
    await session.commit()
    report = (await http.get('/api/inventory/margin', params={'days': 30})).json()
    assert report['revenue'] == '1890.00' and report['covered_revenue'] == '1630.00'
    assert report['cost'] == '1110.00', '2 × (5 × 90 + 15) + 180'
    assert report['margin'] == '520.00' and report['margin_percent'] == 31.9
    assert report['unknown_cost_revenue'] == '260.00'
    assert [row['name'] for row in report['top']] == ['#20', '#5'], 'by margin: 270 then 250'


def test_unit_cost_rule():
    product = m.Product(volume_ml=5, packaging_cost=Decimal('12'), cost_price=Decimal('300'))
    assert inventory.unit_cost(product, None) == Decimal('300')
    assert inventory.unit_cost(product, m.AromaInventory(ml=10, cost_per_ml=Decimal('70'))) == Decimal('362.00')
    assert inventory.unit_cost(m.Product(volume_ml=5), None) is None
