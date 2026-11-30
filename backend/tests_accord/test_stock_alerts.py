"""«Повідомити про наявність» and the admin stock report."""
from dataclasses import dataclass
from decimal import Decimal

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.routers import shop as mini
from api.routers import website_shop as web
from api.webapp_auth import require_webapp_user
from shop import models as m
from shop.repo.factory import get_repo
from shop.repo.sql import SqlRepository
from shop.services import stock_alerts as alerts


@dataclass
class Outcome:
    delivered: bool
    permanent: bool = False


@pytest_asyncio.fixture
async def repo():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as connection:
        await connection.run_sync(m.Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        session.add_all([m.User(id=1, tg_id=111, referral_code='a'), m.User(id=2, tg_id=222, referral_code='b'),
                         m.User(id=3, tg_id=-3, referral_code='c'),
                         m.Product(id=10, sku='AV-5', brand='Creed', name='Aventus 5 мл', volume_ml=5, price=Decimal('590'),
                                   stock=0, is_active=True, name_lower=''),
                         m.Product(id=11, sku='AV-10', brand='Creed', name='Aventus 10 мл', volume_ml=10, price=Decimal('1090'),
                                   stock=4, is_active=True, name_lower=''),
                         m.Product(id=12, sku='HID', brand='X', name='Hidden', price=Decimal('10'), stock=0,
                                   is_active=False, name_lower='')])
        await session.commit()
        yield SqlRepository(session)
    await engine.dispose()


@pytest.mark.asyncio
async def test_subscribe_only_to_published_sold_out_sku(repo):
    await alerts.subscribe(repo, 1, 10)
    await alerts.subscribe(repo, 1, 10)  # idempotent
    assert await alerts.waiting_ids(repo, [1]) == [10]
    with pytest.raises(alerts.StockAlertError) as in_stock:
        await alerts.subscribe(repo, 1, 11)
    assert in_stock.value.status == 409
    with pytest.raises(alerts.StockAlertError) as hidden:
        await alerts.subscribe(repo, 1, 12)
    assert hidden.value.status == 404
    await alerts.unsubscribe(repo, 1, 10)
    assert await alerts.waiting_ids(repo, [1]) == []


@pytest.mark.asyncio
async def test_back_in_stock_is_sent_once_and_temporary_failures_retry(repo):
    for user in (1, 2, 3):
        await alerts.subscribe(repo, user, 10)
    sent = []

    async def send(tg_id, text):
        sent.append((tg_id, text))
        return Outcome(delivered=tg_id == 111)
    assert (await alerts.deliver(repo, send))['sent'] == 0, 'nothing is back yet'
    product = await repo.s.get(m.Product, 10)
    product.stock = 3
    await repo.s.commit()
    result = await alerts.deliver(repo, send)
    assert result == {'sent': 1, 'failed': 1, 'dropped': 1}, 'website-only user has no Telegram'
    assert sent[0][0] == 111 and 'Creed Aventus 5 мл</b> знову в наявності — 590 грн' in sent[0][1]
    assert 'https://accordniche.pp.ua/aroma/10-creed-aventus' in sent[0][1]
    sent.clear()
    await alerts.deliver(repo, send)
    assert [tg for tg, _ in sent] == [222], 'only the temporary failure is retried'

    async def blocked(tg_id, text):
        return Outcome(delivered=False, permanent=True)
    await alerts.deliver(repo, blocked)
    left = (await repo.s.scalars(select(m.StockAlert).where(m.StockAlert.notified_at.is_(None)))).all()
    assert left == [], 'a blocked bot is not retried forever'


@pytest.mark.asyncio
async def test_resubscribe_after_notification_waits_again(repo):
    await alerts.subscribe(repo, 1, 10)
    alert = await repo.s.scalar(select(m.StockAlert))
    from datetime import datetime, timezone
    alert.notified_at = datetime.now(timezone.utc)
    await repo.s.commit()
    assert await alerts.waiting_ids(repo, [1]) == []
    await alerts.subscribe(repo, 1, 10)
    assert await alerts.waiting_ids(repo, [1]) == [10]


@pytest.mark.asyncio
async def test_limit_of_waiting_subscriptions(repo, monkeypatch):
    monkeypatch.setattr(alerts, 'MAX_ACTIVE', 1)
    await alerts.subscribe(repo, 1, 10)
    repo.s.add(m.Product(id=13, sku='X-1', brand='Y', name='Other', price=Decimal('5'), stock=0, is_active=True, name_lower=''))
    await repo.s.commit()
    with pytest.raises(alerts.StockAlertError, match='не більше 1'):
        await alerts.subscribe(repo, 1, 13)


@pytest.mark.asyncio
async def test_stock_report_tells_new_shortages_once(repo):
    seen = {}
    assert await alerts.stock_report(repo, seen) is None, 'first pass only remembers the state'
    await alerts.subscribe(repo, 1, 10)
    product = await repo.s.get(m.Product, 11)
    product.stock = 2
    await repo.s.commit()
    text = await alerts.stock_report(repo, seen)
    assert text.startswith('Склад: 1 поз.') and 'Creed Aventus 10 мл — залишилось 2 шт.' in text
    assert await alerts.stock_report(repo, seen) is None, 'not repeated'
    product.stock = 0
    await repo.s.commit()
    assert 'Creed Aventus 10 мл — закінчився' in await alerts.stock_report(repo, seen)
    product.stock = 10
    await repo.s.commit()
    assert await alerts.stock_report(repo, seen) is None
    sold = await repo.s.get(m.Product, 10)
    sold.stock = 5
    await repo.s.commit()
    await alerts.stock_report(repo, seen)
    sold.stock = 0
    await repo.s.commit()
    assert 'Creed Aventus 5 мл — закінчився · чекають 1' in await alerts.stock_report(repo, seen)


@pytest.mark.asyncio
async def test_mini_app_api(repo):
    app = FastAPI()
    app.include_router(mini.router, prefix='/api/shop')
    app.dependency_overrides[get_repo] = lambda: repo
    app.dependency_overrides[require_webapp_user] = lambda: m.User(id=2, tg_id=222)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='https://shop.accordniche.pp.ua') as http:
        assert (await http.post('/api/shop/stock-alerts', json={'product_id': 10})).status_code == 201
        assert (await http.get('/api/shop/stock-alerts')).json() == {'product_ids': [10]}
        refused = await http.post('/api/shop/stock-alerts', json={'product_id': 11})
        assert refused.status_code == 409 and 'в наявності' in refused.json()['detail']
        assert (await http.delete('/api/shop/stock-alerts/10')).status_code == 204
        assert (await http.get('/api/shop/stock-alerts')).json() == {'product_ids': []}


@pytest.mark.asyncio
async def test_website_needs_sign_in_csrf_and_telegram(repo, monkeypatch):
    app = FastAPI()
    app.include_router(web.router, prefix='/api/web')
    app.dependency_overrides[get_repo] = lambda: repo
    account = m.WebsiteAccount(id=5, user_id=3, linked_telegram_user_id=None)
    state = {'account': None}

    async def current(request, repo):
        return state['account']

    async def required(request, repo):
        if not state['account']:
            raise web.HTTPException(401, 'Спочатку увійдіть')
        return state['account']
    monkeypatch.setattr(web, '_account', current)
    monkeypatch.setattr(web, '_required_account', required)

    async def owned(repo, account):
        return [account.user_id] + ([account.linked_telegram_user_id] if account.linked_telegram_user_id else [])
    monkeypatch.setattr(web, '_owned_user_ids', owned)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://accordniche.pp.ua') as http:
        assert (await http.get('/api/web/stock-alerts')).json() == {'product_ids': [], 'signed_in': False, 'telegram': False}
        token = 'a' * 48
        headers = {'x-csrf-token': token, 'cookie': web.CSRF_NAME + '=' + token, 'origin': 'http://accordniche.pp.ua'}
        assert (await http.post('/api/web/stock-alerts', json={'product_id': 10})).status_code == 403, 'CSRF'
        assert (await http.post('/api/web/stock-alerts', json={'product_id': 10}, headers=headers)).status_code == 401
        state['account'] = account
        need = await http.post('/api/web/stock-alerts', json={'product_id': 10}, headers=headers)
        assert need.status_code == 409 and 'Telegram' in need.json()['detail']
        account.linked_telegram_user_id = 1
        assert (await http.post('/api/web/stock-alerts', json={'product_id': 10}, headers=headers)).status_code == 201
        assert (await http.get('/api/web/stock-alerts')).json() == {'product_ids': [10], 'signed_in': True, 'telegram': True}
        assert (await http.delete('/api/web/stock-alerts/10', headers=headers)).status_code == 204
        assert await alerts.waiting_ids(repo, [1]) == []


@pytest.mark.asyncio
async def test_overview_lists_what_customers_wait_for(repo):
    from shop.services.commerce_workspace import workspace
    await alerts.subscribe(repo, 1, 10)
    await alerts.subscribe(repo, 2, 10)
    data = await workspace(repo)
    assert data['awaited'] == [{'id': 10, 'name': 'Aventus 5 мл', 'brand': 'Creed', 'stock': 0, 'waiting': 2}]
