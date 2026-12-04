"""Choosing a perfume by notes and family; similar aromas by how they smell."""
import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.routers import public_catalog as api
from shop import models as m
from shop.repo.factory import get_repo
from shop.repo.sql import SqlRepository
from shop.services import aroma_match
from shop.services.storefront import _cache, _locks


def aroma(id, brand, name, family='', top='', heart='', base='', gender='unisex', stock=3):
    return m.Product(id=id, sku=f'N-{id}', brand=brand, name=f'{name} 5 мл', volume_ml=5, price=500, stock=stock,
                     gender=gender, fragrance_family=family, top_notes=top, heart_notes=heart, base_notes=base,
                     is_active=True, name_lower='')


@pytest_asyncio.fixture
async def client():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as connection:
        await connection.run_sync(m.Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        session.add_all([
            aroma(1, 'Creed', 'Aventus', 'Шипрові фруктові', 'Ананас, бергамот, чорна смородина', 'Береза; пачулі', 'Мускус, дубовий мох', 'male'),
            aroma(2, 'Parfums de Marly', 'Layton', 'Деревні пряні', 'Яблуко, бергамот', 'Лаванда', 'Ваніль', 'male'),
            aroma(3, 'Xerjoff', 'Naxos', 'Шипрові фруктові', 'Лаванда, бергамот', 'Мед', 'Тютюн, ваніль'),
            aroma(4, 'Montale', 'Black Aoud', 'Деревні', 'Троянда', 'Уд', 'Пачулі, мускус'),
            aroma(5, 'Creed', 'Silver Mountain Water', 'Свіжі', 'Мандарин', 'Зелений чай', 'Мускус'),
            aroma(6, 'Kilian', 'Out of stock', 'Шипрові фруктові', 'Ананас', '', '', stock=0),
        ])
        await session.commit()
        app = FastAPI()
        app.include_router(api.router, prefix='/api/public')
        app.dependency_overrides[get_repo] = lambda: SqlRepository(session)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='https://accordniche.pp.ua') as http:
            yield http
    _cache.pop(engine, None)
    _locks.pop(engine, None)
    await engine.dispose()


def names(response):
    return [item['name'] for item in response.json()['items']]


def test_notes_are_split_and_normalised():
    group = {'top_notes': 'Ананас, Бергамот ', 'heart_notes': 'Береза; пачулі', 'base_notes': 'Мускус/Дубовий  мох.'}
    assert aroma_match.notes(group) == {'ананас', 'бергамот', 'береза', 'пачулі', 'мускус', 'дубовий мох'}


@pytest.mark.asyncio
async def test_search_finds_notes_and_families(client):
    assert names(await client.get('/api/public/aromas', params={'q': 'ананас'})) == ['Aventus', 'Out of stock']
    assert set(names(await client.get('/api/public/aromas', params={'q': 'уд'}))) == {'Black Aoud'}
    assert set(names(await client.get('/api/public/aromas', params={'q': 'шипрові'}))) == {'Aventus', 'Naxos', 'Out of stock'}


@pytest.mark.asyncio
async def test_family_and_note_filters_and_facets(client):
    response = await client.get('/api/public/aromas', params={'family': 'шипрові фруктові', 'available': 'true'})
    assert set(names(response)) == {'Aventus', 'Naxos'}
    assert set(names(await client.get('/api/public/aromas', params={'note': 'бергамот'}))) == {'Aventus', 'Layton', 'Naxos'}
    assert names(await client.get('/api/public/aromas', params={'note': 'ваніль', 'family': 'Деревні пряні'})) == ['Layton']
    data = response.json()
    assert data['families'] == ['Деревні', 'Деревні пряні', 'Свіжі', 'Шипрові фруктові']
    assert {'бергамот', 'мускус', 'ваніль', 'ананас'} <= set(data['notes'])


@pytest.mark.asyncio
async def test_similar_aromas_share_notes_and_family_not_just_brand(client):
    related = [item['name'] for item in (await client.get('/api/public/aromas/1')).json()['related']]
    # Naxos: same family + bergamot; Layton: bergamot; Black Aoud: patchouli + musk.
    # Silver Mountain Water shares only musk (and the brand); the out-of-stock one is never offered.
    assert related[0] == 'Naxos'
    assert set(related[:3]) == {'Naxos', 'Layton', 'Black Aoud'}
    assert 'Out of stock' not in related and len(related) == 4


@pytest.mark.asyncio
async def test_without_notes_similar_falls_back_to_brand_or_gender(client):
    groups = [{'key': 'a', 'brand': 'X', 'gender': 'male', 'stock': 1},
              {'key': 'b', 'brand': 'X', 'gender': 'female', 'stock': 1},
              {'key': 'c', 'brand': 'Y', 'gender': 'female', 'stock': 1}]
    assert [g['key'] for g in aroma_match.similar(groups[0], groups)] == ['b']


# v1.62.1: shoppers type brands as they hear them, in Cyrillic.
def test_search_finds_latin_names_typed_in_cyrillic():
    from shop.services.aroma_match import search_matches, sound_key
    catalog = [{'brand': 'Creed', 'name': 'Aventus'}, {'brand': 'Tom Ford', 'name': 'Tobacco Vanille'},
        {'brand': 'Maison Francis Kurkdjian', 'name': 'Baccarat Rouge 540'}, {'brand': 'Parfums de Marly', 'name': 'Layton'},
        {'brand': 'Byredo', 'name': 'Gypsy Water'}, {'brand': 'Kilian Paris', 'name': "Angels' Share"}]
    found = lambda q: [g['name'] for g in catalog if search_matches(g, q.casefold())]
    assert sound_key('Крід Авентус') == sound_key('Creed Aventus') == 'krid aventus'
    assert found('крід') == ['Aventus']
    assert found('том форд') == ['Tobacco Vanille']
    assert found('баккара') == ['Baccarat Rouge 540']
    assert found('лейтон') == ['Layton']
    assert found('джипсі вотер') == ['Gypsy Water']
    assert found('ангелс шер') == ["Angels' Share"]
    assert found('santal') == [] and found('zzz') == []
    # Two letters are never matched by sound or consonants: no random hits.
    assert found('ро') == [] and found('мл') == []


def test_character_facets_list_only_present_values_in_filter_order():
    from shop.services.aroma_match import characters
    groups = [{'seasons': 'winter,autumn', 'day_time': 'evening'}, {'seasons': '', 'day_time': ''}, {}]
    assert characters(groups) == (['autumn', 'winter'], ['evening'])
    assert characters([]) == ([], [])
