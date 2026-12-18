"""Новорічне оформлення сайту й Mini App: період ДД.ММ через Новий рік,
часовий пояс магазину, вимикач у панелі, ті самі умови для сайту й Mini App."""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from api.schemas import ShopSettingsIn, ShopSettingsOut
from shop.access import ADMIN_FIELDS
from shop.services.shop_settings import ShopSettings, festive_day


def _shop(**values) -> ShopSettings:
    shop = ShopSettings.from_env()
    shop.timezone = 'Europe/Kyiv'
    for key, value in values.items():
        setattr(shop, key, value)
    return shop


def _at(month, day, hour=12, year=2026):
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


def test_default_period_runs_from_6_december_to_6_january_inclusive():
    shop = _shop()
    assert shop.site_festive_enabled and (shop.site_festive_from, shop.site_festive_to) == ('06.12', '06.01')
    assert [shop.festive_now(_at(*d)) for d in ((12, 5), (12, 6), (12, 31), (1, 1), (1, 6), (1, 7), (7, 1))] == \
        [False, True, True, True, True, False, False]


def test_shop_timezone_decides_the_day():
    shop = _shop()
    # 5 грудня 22:30 UTC — у Києві вже 6 грудня.
    assert shop.festive_now(datetime(2026, 12, 5, 22, 30, tzinfo=timezone.utc))
    # 6 січня 22:30 UTC — у Києві вже 7 січня.
    assert not shop.festive_now(datetime(2026, 1, 6, 22, 30, tzinfo=timezone.utc))


def test_switch_single_year_period_and_broken_values():
    assert not _shop(site_festive_enabled=False).festive_now(_at(12, 25))
    shop = _shop(site_festive_from='20.12', site_festive_to='31.12')
    assert shop.festive_now(_at(12, 20)) and shop.festive_now(_at(12, 31)) and not shop.festive_now(_at(1, 1))
    assert not _shop(site_festive_from='31.02').festive_now(_at(12, 25))
    assert festive_day('29.02') == (2, 29) and festive_day('6.1') == (1, 6) and festive_day('1206') is None


def test_panel_normalises_dates_and_admin_may_change_them():
    data = ShopSettingsIn(site_festive_from='6.12', site_festive_to='06.1', site_festive_enabled=False)
    assert (data.site_festive_from, data.site_festive_to, data.site_festive_enabled) == ('06.12', '06.01', False)
    for wrong in ('32.12', '12/06', 'грудень'):
        with pytest.raises(ValidationError):
            ShopSettingsIn(site_festive_from=wrong)
    assert {'site_festive_enabled', 'site_festive_from', 'site_festive_to'} <= ADMIN_FIELDS
    assert ShopSettingsOut.model_fields['site_festive_from'].default == '06.12'


def test_storage_round_trip_keeps_switch_and_dates():
    stored = _shop(site_festive_enabled=False, site_festive_from='15.12').to_storage()
    restored = ShopSettings.from_storage(stored)
    assert (restored.site_festive_enabled, restored.site_festive_from, restored.site_festive_to) == (False, '15.12', '06.01')


def test_mini_app_config_follows_the_same_switch_and_period(monkeypatch):
    from api.routers import shop as shop_router

    user = SimpleNamespace(age_confirmed=True)
    monkeypatch.setattr(shop_router, 'payments_config', lambda: {})
    monkeypatch.setattr(ShopSettings, 'festive_now', lambda self, moment=None: True)
    assert shop_router._config(_shop(), user).festive is True
    monkeypatch.setattr(ShopSettings, 'festive_now', lambda self, moment=None: False)
    assert shop_router._config(_shop(), user).festive is False
    assert shop_router.ShopConfigOut.model_fields['festive'].default is False
