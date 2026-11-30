"""Aroma character (seasons, time of day, longevity, sillage) and the photo gallery."""
import json
import re

import pytest

from shop.services import aroma_character, seo
from tests_accord.test_aroma_seo import http, product  # noqa: F401  (fixture)


@pytest.mark.asyncio
async def test_character_and_gallery_are_validated_shared_and_public(http):  # noqa: F811
    first = (await http.post('/api/catalog/products', json=product(
        seasons='winter, autumn', day_time='evening', longevity=4, sillage=3,
        gallery='/media/box.webp\nhttps://cdn.example.com/atomizer.jpg\n/media/box.webp'))).json()
    assert first['seasons'] == 'autumn,winter', 'canonical order'
    assert first['gallery'] == '/media/box.webp\nhttps://cdn.example.com/atomizer.jpg', 'duplicates dropped'
    second = (await http.post('/api/catalog/products', json=product(name='Aventus 10 мл', volume_ml=10, price='800'))).json()
    assert second['seasons'] == 'autumn,winter' and second['longevity'] == 4, 'a new volume inherits the character'
    await http.patch(f"/api/catalog/products/{second['id']}", json={'sillage': 5, 'day_time': 'day,evening'})
    again = (await http.get(f"/api/catalog/products/{first['id']}")).json()
    assert again['sillage'] == 5 and again['day_time'] == 'day,evening', 'shared by every volume'
    await http.patch(f"/api/catalog/products/{first['id']}", json={'longevity': None})
    assert (await http.get(f"/api/catalog/products/{second['id']}")).json()['longevity'] is None, 'explicit null clears'
    aroma = (await http.get(f"/api/public/aromas/{first['id']}")).json()['item']
    assert aroma['gallery'] == ['/media/box.webp', 'https://cdn.example.com/atomizer.jpg']
    assert aroma['seasons'] == 'autumn,winter' and aroma['sillage'] == 5


@pytest.mark.asyncio
async def test_invalid_character_is_refused(http):  # noqa: F811
    for bad in ({'seasons': 'monsoon'}, {'day_time': 'night'}, {'longevity': 6}, {'sillage': 0},
                {'gallery': 'http://insecure.example.com/a.jpg'}, {'gallery': 'javascript:alert(1)'},
                {'gallery': '\n'.join(f'/media/p{i}.jpg' for i in range(9))}):
        response = await http.post('/api/catalog/products', json=product(**bad))
        assert response.status_code == 422, (bad, response.text)


@pytest.mark.asyncio
async def test_season_and_day_filters(http):  # noqa: F811
    await http.post('/api/catalog/products', json=product(seasons='summer', day_time='day'))
    await http.post('/api/catalog/products', json=product(name='Oud Wood 5 мл', seasons='autumn,winter', day_time='evening'))
    names = lambda r: [item['name'] for item in r.json()['items']]
    assert names(await http.get('/api/public/aromas', params={'season': 'winter'})) == ['Oud Wood']
    assert names(await http.get('/api/public/aromas', params={'day_time': 'day'})) == ['Aventus']
    assert (await http.get('/api/public/aromas', params={'season': 'monsoon'})).status_code == 422


def test_character_words_are_shared_with_reviews():
    group = {'seasons': 'autumn,winter', 'day_time': 'evening', 'longevity': 5, 'sillage': 3}
    assert aroma_character.describe(group) == [('Сезон', 'осінь, зима'), ('Час доби', 'вечір'),
                                               ('Стійкість', 'понад 8 год'), ('Шлейф', 'помірний')]
    assert aroma_character.describe({}) == []


def test_jsonld_properties_and_images_from_group():
    group = {'brand': 'Creed', 'name': 'Aventus', 'variants': [], 'gender': 'male', 'seasons': 'winter', 'longevity': 5,
             'gallery': '/media/box.webp\nhttps://cdn.example.com/a.jpg', 'rating_count': 0}
    from types import SimpleNamespace
    variant = SimpleNamespace(id=1, price=450, stock=2, volume_ml=5, photo_url=None, photo_endpoint=None)
    group['variants'] = [variant]
    [data] = seo._aroma_ld(group, 'https://accordniche.pp.ua/aroma/1-creed-aventus', 'https://accordniche.pp.ua/media/main.webp', 'опис', {})
    assert data['image'] == ['https://accordniche.pp.ua/media/main.webp', 'https://accordniche.pp.ua/media/box.webp',
                             'https://cdn.example.com/a.jpg']
    props = {p['name']: p['value'] for p in data['additionalProperty']}
    assert props['Сезон'] == 'зима' and props['Стійкість'] == 'понад 8 год'
    assert json.dumps(data, ensure_ascii=False) and not re.search('</script', json.dumps(data))
