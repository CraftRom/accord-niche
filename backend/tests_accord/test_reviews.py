"""Aroma reviews: who may write, moderation, public page, rating in catalog and JSON-LD."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import re

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.auth import Principal, require_admin
from api.routers import public_catalog
from api.routers import reviews as router
from api.webapp_auth import require_webapp_user
from shop import models as m
from shop.repo.factory import get_repo
from shop.repo.sql import SqlRepository
from shop.services import comment_moderation, reviews, seo
from shop.services.storefront import _cache, _locks


@pytest_asyncio.fixture
async def env():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as connection:
        await connection.run_sync(m.Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        session.add_all([
            m.User(id=1, tg_id=111, first_name='Олена', referral_code='a'),
            m.User(id=2, tg_id=222, first_name='Ігор', referral_code='b'),
            m.Product(id=10, sku='AV-5', brand='Creed', name='Aventus 5 мл', volume_ml=5, price=Decimal('590'), stock=3,
                      is_active=True, name_lower=''),
            m.Product(id=11, sku='AV-10', brand='Creed', name='Aventus 10 мл', volume_ml=10, price=Decimal('1090'), stock=3,
                      is_active=True, name_lower=''),
            m.Product(id=20, sku='LY-5', brand='PdM', name='Layton 5 мл', volume_ml=5, price=Decimal('450'), stock=3,
                      is_active=True, name_lower=''),
        ])
        session.add(m.Order(id=1, user_id=1, status=m.OrderStatus.DONE, business_state='sale', total=Decimal('1090'),
                            subtotal=Decimal('1090'), created_at=datetime.now(timezone.utc) - timedelta(days=3)))
        session.add(m.OrderItem(order_id=1, product_id=11, qty=1, name='Aventus 10 мл', price=Decimal('1090')))
        await session.commit()
        repo = SqlRepository(session)
        app = FastAPI()
        app.include_router(router.mini, prefix='/api/shop')
        app.include_router(router.admin, prefix='/api/reviews')
        app.include_router(public_catalog.router, prefix='/api/public')
        app.dependency_overrides[get_repo] = lambda: repo
        who = {}
        app.dependency_overrides[require_webapp_user] = lambda: who['current']
        app.dependency_overrides[require_admin] = lambda: Principal(login='admin', name='Адмін', role='admin', operator_id=0)
        who['current'] = await session.get(m.User, 1)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='https://shop.accordniche.pp.ua') as http:
            yield http, repo, who, session
    _cache.pop(engine, None)
    _locks.pop(engine, None)
    await engine.dispose()


@pytest.mark.asyncio
async def test_buyer_review_is_verified_and_waits_for_moderation(env):
    http, repo, who, _ = env
    sent = await http.post('/api/shop/products/10/reviews', json={'rating': 5, 'longevity': 4, 'sillage': 3, 'body': 'Тримається весь день'})
    assert sent.status_code == 201
    review = sent.json()
    assert review['status'] == 'pending' and review['verified'] is True, 'bought the 10 ml: verified for the whole aroma'
    mine = (await http.get('/api/shop/products/11/reviews/mine')).json()
    assert mine['review']['id'] == review['id'] and mine['verified'] is True
    again = await http.post('/api/shop/products/11/reviews', json={'rating': 4})
    assert again.status_code == 409, 'one review per aroma, whatever the volume'
    public = (await http.get('/api/public/aromas/10/reviews')).json()
    assert public['total'] == 0, 'not public before moderation'


@pytest.mark.asyncio
async def test_moderation_publishes_with_reply_and_rating_reaches_catalog_and_jsonld(env):
    http, repo, who, _ = env
    first = (await http.post('/api/shop/products/10/reviews', json={'rating': 5, 'longevity': 5, 'body': 'Шикарний'})).json()
    who['current'] = await repo.s.get(m.User, 2)
    second = (await http.post('/api/shop/products/11/reviews', json={'rating': 4, 'sillage': 2})).json()
    assert second['verified'] is False
    queue = (await http.get('/api/reviews')).json()
    assert queue['counts']['pending'] == 2 and {item['product'] for item in queue['items']} == {'Creed Aventus 5 мл', 'Creed Aventus 10 мл'}
    await http.post(f'/api/reviews/{first["id"]}/moderate', json={'action': 'approve'})
    await http.post(f'/api/reviews/{first["id"]}/moderate', json={'action': 'reply', 'reply': 'Дякуємо!'})
    await http.post(f'/api/reviews/{second["id"]}/moderate', json={'action': 'approve'})
    _cache.clear()
    page = (await http.get('/api/public/aromas/11/reviews')).json()
    assert (await http.get('/api/shop/products/11/reviews', params={'limit': 30})).json() == page
    assert page['total'] == 2 and page['average'] == 4.5 and page['distribution'] == {'5': 1, '4': 1, '3': 0, '2': 0, '1': 0}
    assert page['longevity'] == 5.0 and page['sillage'] == 2.0
    olena = next(item for item in page['items'] if item['rating'] == 5)
    assert olena['author_name'] == 'Олена' and olena['reply'] == 'Дякуємо!' and olena['verified'] and olena['volume_ml'] == 5
    card = next(item for item in (await http.get('/api/public/aromas')).json()['items'] if item['name'] == 'Aventus')
    assert card['rating'] == 4.5 and card['rating_count'] == 2
    head = await seo.head_for(repo, '/aroma/10')
    data = [json.loads(raw) for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', head)][0]
    assert data['aggregateRating'] == {'@type': 'AggregateRating', 'ratingValue': '4.5', 'reviewCount': 2, 'bestRating': '5', 'worstRating': '1'}
    layton = await seo.head_for(repo, '/aroma/20')
    assert 'aggregateRating' not in layton, 'no rating without published reviews'


@pytest.mark.asyncio
async def test_buyers_mode_publishes_buyer_reviews_but_holds_links_and_strangers(env):
    http, repo, who, _ = env
    await comment_moderation.save_settings(repo, {'review_mode': 'buyers'}, 'admin')
    assert (await http.get('/api/reviews/settings')).json() == {'review_mode': 'buyers'}
    published = (await http.post('/api/shop/products/10/reviews', json={'rating': 5})).json()
    assert published['status'] == 'approved'
    who['current'] = await repo.s.get(m.User, 2)
    stranger = (await http.post('/api/shop/products/10/reviews', json={'rating': 1})).json()
    assert stranger['status'] == 'pending', 'not a buyer: checked by a manager'
    review = await reviews.submit(repo, 20, user_id=1, identity_ids=[1], name='Олена', rating=3, longevity=None,
                                  sillage=None, body='Дешевше на example.com')
    assert review.status == 'pending' and 'link' in review.flags


@pytest.mark.asyncio
async def test_ban_limit_and_validation(env):
    http, repo, who, session = env
    assert (await http.post('/api/shop/products/10/reviews', json={'rating': 6})).status_code == 422
    assert (await http.post('/api/shop/products/999/reviews', json={'rating': 5})).status_code == 404
    session.add(m.BlogCommentBan(user_id=2, banned_by='admin'))
    await session.commit()
    who['current'] = await repo.s.get(m.User, 2)
    banned = await http.post('/api/shop/products/10/reviews', json={'rating': 5})
    assert banned.status_code == 403 and 'залишати відгуки' in banned.json()['detail']


def test_public_name_hides_the_surname():
    assert reviews.public_name('Олена  Коваль') == 'Олена К.'
    assert reviews.public_name('') == 'Покупець'
    assert reviews.public_name('Ігор') == 'Ігор'


@pytest.mark.asyncio
async def test_website_review_needs_profile_and_csrf(env, monkeypatch):
    _, repo, _, _ = env
    from api.routers import blog, website_shop
    app = FastAPI()
    app.include_router(router.web, prefix='/api/web')
    app.dependency_overrides[get_repo] = lambda: repo
    account = m.WebsiteAccount(id=5, user_id=1, display_name='Олена Коваль')
    state = {'account': None}

    async def current(request, repo):
        return state['account']

    async def member(request, repo):
        if not state['account']:
            raise website_shop.HTTPException(401, 'Коментарі доступні після входу в особистий кабінет')
        return state['account']

    async def owned(repo, account):
        return [account.user_id]
    monkeypatch.setattr(website_shop, '_account', current)
    monkeypatch.setattr(blog, 'member', member)
    monkeypatch.setattr('shop.services.website_identity._owned_user_ids', owned)
    token = 'a' * 48
    headers = {'x-csrf-token': token, 'cookie': website_shop.CSRF_NAME + '=' + token, 'origin': 'http://accordniche.pp.ua'}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://accordniche.pp.ua') as http:
        assert (await http.get('/api/web/aromas/10/reviews/mine')).json() == {'review': None, 'verified': False, 'signed_in': False}
        assert (await http.post('/api/web/aromas/10/reviews', json={'rating': 5})).status_code == 403, 'CSRF'
        assert (await http.post('/api/web/aromas/10/reviews', json={'rating': 5}, headers=headers)).status_code == 401
        state['account'] = account
        sent = await http.post('/api/web/aromas/10/reviews', json={'rating': 5, 'body': 'Клас'}, headers=headers)
        assert sent.status_code == 201 and sent.json()['verified'] is True
        mine = (await http.get('/api/web/aromas/10/reviews/mine')).json()
        assert mine['signed_in'] and mine['review']['status'] == 'pending'
    review = await repo.s.get(m.ProductReview, sent.json()['id'])
    assert review.author_name == 'Олена К.', 'the profile surname is never public'
