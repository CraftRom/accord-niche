"""ENV з панелі: діє для всього коду, маскується в журналі, бот підключається легко."""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path

import httpx
import pytest

from shop import env_catalog, env_store

ROOT = Path(__file__).resolve().parents[1]
# Лише сервер: шляхи, режим запуску, аварійний вихід, тестове оточення.
SERVER_ONLY = {"ELFAR_DATA_ROOT", "ELFAR_ENV_DIR", "ELFAR_SUPERVISED", "ENV_OVERRIDES_DISABLED",
               "STORE_AUDIT_ENV", "QA_DATA_DIR", "ADMIN_CHAT_ID", "DATABASE_URL", "PGPASSWORD"}
TOKEN = "123456789:" + "A" * 35


@pytest.fixture
def env_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("ELFAR_ENV_DIR", str(tmp_path))
    monkeypatch.delenv("ENV_OVERRIDES_DISABLED", raising=False)
    monkeypatch.setattr(env_store, "_baseline", {})
    monkeypatch.setattr(env_store, "_exported", set())
    monkeypatch.setattr(env_store, "_loaded", None)
    yield tmp_path


def _write(directory: Path, values: dict) -> None:
    (directory / "overrides.json").write_text(json.dumps({"version": 1, "values": values}))


def test_every_environment_read_is_manageable_or_server_only():
    """Нова змінна, яку код читає з оточення, не загубиться повз панель."""
    pattern = re.compile(r"""os\.(?:environ\.get|getenv|environ\[)\(?["']([A-Z0-9_]+)["']""")
    payments = re.compile(r"""_env\(["']([A-Z0-9_]+)["']\)""")
    found = set()
    for folder in ("shop", "api", "bot", "scheduler", "maintenance"):
        for path in (ROOT / folder).rglob("*.py"):
            text = path.read_text()
            found |= set(pattern.findall(text)) | set(payments.findall(text))
    unknown = sorted(k for k in found if k not in SERVER_ONLY and not env_catalog.known(k.lower()))
    assert not unknown, f"додайте в env_catalog.EXTRA або SERVER_ONLY: {unknown}"


def test_panel_values_reach_os_environ_only_for_known_keys(env_dir, monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    monkeypatch.delenv("LIQPAY_PUBLIC_KEY", raising=False)
    path_before = os.environ.get("PATH")
    _write(env_dir, {"log_level": "DEBUG", "liqpay_public_key": "pub", "path": "/evil",
                     "ld_preload": "/evil.so"})
    try:
        env_store.apply_to_environ()
        assert os.environ["LOG_LEVEL"] == "DEBUG", "панель перекриває .env навіть для коду, що читає оточення"
        assert os.environ["LIQPAY_PUBLIC_KEY"] == "pub"
        assert os.environ.get("PATH") == path_before and "LD_PRELOAD" not in os.environ
        assert env_store.baseline("log_level") == "INFO"
        assert env_store.baseline("liqpay_public_key") is None
    finally:
        os.environ.pop("LIQPAY_PUBLIC_KEY", None)


def test_disabled_layer_changes_nothing(env_dir, monkeypatch):
    monkeypatch.setenv("ENV_OVERRIDES_DISABLED", "1")
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    _write(env_dir, {"log_level": "DEBUG"})
    env_store.apply_to_environ()
    assert os.environ["LOG_LEVEL"] == "INFO"


def test_bot_token_from_panel_is_masked_in_logs(env_dir, monkeypatch):
    from shop.logging_setup import redact as redact_text
    monkeypatch.delenv("BOT_TOKEN", raising=False)
    monkeypatch.delenv("LIQPAY_PRIVATE_KEY", raising=False)
    _write(env_dir, {"liqpay_private_key": "very-private-liqpay-key"})
    try:
        env_store.apply_to_environ()
        assert "very-private-liqpay-key" not in redact_text("signature key very-private-liqpay-key")
    finally:
        os.environ.pop("LIQPAY_PRIVATE_KEY", None)


def test_extra_values_are_validated():
    assert env_catalog.normalize("liqpay_sandbox", True) == "1"
    assert env_catalog.normalize("alerts", "false") == "0"
    assert env_catalog.normalize("login_max_attempts", "5") == "5"
    for name, bad in [("login_max_attempts", "1"), ("payment_provider", "paypal"),
                      ("accord_miniapp_url", "https://evil.test/app"),
                      ("accord_android_cert_sha256", "nope"), ("wayforpay_merchant_domain", "https://x.ua"),
                      ("accord_indexnow_key", "a b"), ("named_miniapp_url", "t.me/x/y")]:
        with pytest.raises(env_catalog.EnvValueError):
            env_catalog.normalize(name, bad)
    assert env_catalog.normalize("accord_miniapp_url", "https://t.me/accord_bot/shop") == "https://t.me/accord_bot/shop"


def test_payment_provider_needs_its_keys(env_dir, monkeypatch):
    from shop.config import Settings
    for key in ("LIQPAY_PUBLIC_KEY", "LIQPAY_PRIVATE_KEY"):
        monkeypatch.delenv(key, raising=False)
    base = {"jwt_secret": "x" * 40, "dashboard_password": "Strong-pass-2026", "public_url": "https://a.example"}
    with pytest.raises(env_catalog.EnvValueError, match="LIQPAY_PRIVATE_KEY"):
        env_catalog.check_whole(Settings, {**base, "payment_provider": "liqpay", "liqpay_public_key": "p"})


def test_reset_is_checked_against_env_not_old_panel_value(env_dir, monkeypatch):
    """Прибрана з панелі змінна перевіряється зі значенням із .env."""
    from shop.config import Settings
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    _write(env_dir, {"log_level": "DEBUG"})
    env_store.apply_to_environ()
    seen = {}
    real = Settings.__init__

    def spy(self, **kwargs):
        real(self, **kwargs)
        seen["level"] = self.log_level
    monkeypatch.setattr(Settings, "__init__", spy)
    try:
        env_catalog.check_whole(Settings, {"jwt_secret": "x" * 40, "dashboard_password": "Strong-pass-2026",
                                           "public_url": "https://a.example"})
    except env_catalog.EnvValueError:
        pass
    assert seen["level"] == "INFO"


def _transport(status: int, body: dict | None = None, error: Exception | None = None):
    def handler(request: httpx.Request):
        assert request.url.host == "api.telegram.org" and request.url.path.endswith("/getMe")
        if error:
            raise error
        return httpx.Response(status, json=body or {})
    return httpx.MockTransport(handler)


def test_bot_check_reports_name_and_errors():
    from shop.services import bot_check
    ok = asyncio.run(bot_check.check(TOKEN, transport=_transport(200, {"ok": True, "result": {
        "id": 1, "is_bot": True, "first_name": "Accord", "username": "accord_shop_bot"}})))
    assert ok["username"] == "accord_shop_bot" and ok["link"] == "https://t.me/accord_shop_bot"
    for token, transport, text in [
        ("", None, "не задано"),
        ("bad/../token", None, "формат"),
        (TOKEN, _transport(401, {"ok": False}), "не прийняв"),
        (TOKEN, _transport(0, error=httpx.ConnectError("down")), "не відповідає"),
    ]:
        with pytest.raises(bot_check.BotCheckError, match=text):
            asyncio.run(bot_check.check(token, transport=transport))


def test_bot_check_is_rate_limited(monkeypatch):
    from shop.services import bot_check
    monkeypatch.setattr(bot_check, "_calls", {})
    assert all(bot_check.allowed("root") for _ in range(bot_check.LIMIT))
    assert not bot_check.allowed("root") and bot_check.allowed("other")


def test_miniapp_link_never_points_to_another_store(monkeypatch):
    from shop import links
    from shop.services import shop_settings
    monkeypatch.delenv("NAMED_MINIAPP_URL", raising=False)
    monkeypatch.delenv("ACCORD_MINIAPP_URL", raising=False)
    shop = shop_settings.current()

    def use(**values):
        for key, value in values.items():
            monkeypatch.setattr(shop, key, value, raising=False)
    monkeypatch.setattr(shop_settings, "current", lambda: shop)
    monkeypatch.setattr(links, "current", lambda: shop)
    use(miniapp_url="", bot_username="accord_shop_bot", miniapp_short_name="shop")
    assert links.app_link() == "https://t.me/accord_shop_bot/shop"
    assert links.app_link("chat_42") == "https://t.me/accord_shop_bot/shop?startapp=chat_42"
    use(miniapp_short_name="")
    assert links.app_link("ref_1") == "https://t.me/accord_shop_bot?start=ref_1"
    use(miniapp_url="https://t.me/accord_shop_bot/app")
    assert links.app_link() == "https://t.me/accord_shop_bot/app"


def test_bot_waits_for_token_instead_of_crash_loop(monkeypatch):
    import bot.__main__ as bot_main
    assert [bot_main.retry_delay(i) for i in range(6)] == [15, 30, 60, 120, 240, 300]

    from aiogram.exceptions import TelegramUnauthorizedError
    from aiogram.methods import GetMe

    class Revoked:
        async def get_me(self):
            raise TelegramUnauthorizedError(method=GetMe(), message="Unauthorized")
    assert asyncio.run(bot_main.connect(Revoked())) is None

    waited = []

    async def fake_wait(reason):
        waited.append(reason)
    monkeypatch.setattr(bot_main, "wait_for_token", fake_wait)
    monkeypatch.setattr(bot_main.settings, "bot_token", "")
    asyncio.run(bot_main.main())
    assert waited == ["BOT_TOKEN не задано"]


def test_waiting_bot_restarts_when_token_saved(env_dir, monkeypatch):
    """Збережений у панелі токен підхоплюється без окремого «Застосувати»."""
    import signal
    import bot.__main__ as bot_main
    killed = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: killed.append(sig))
    monkeypatch.setenv("ELFAR_SUPERVISED", "1")
    assert bot_main.token_saved("") is False, "файлу ще немає"
    _write(env_dir, {"bot_token": TOKEN})
    assert bot_main.token_saved(TOKEN) is False, "той самий токен, що вже не підійшов"
    assert killed == []
    assert bot_main.token_saved("") is True
    assert killed == [signal.SIGTERM]
    monkeypatch.setenv("ELFAR_SUPERVISED", "0")
    assert bot_main.token_saved("") is False, "без Docker процес ніхто б не підняв"


def test_miniapp_without_bot_token_is_setup_error_not_attack(monkeypatch, caplog):
    from fastapi import HTTPException
    from api import webapp_auth
    from shop import security_log
    recorded = []
    monkeypatch.setattr(security_log, "record", lambda code, **kw: recorded.append(code))
    monkeypatch.setattr(webapp_auth.settings, "bot_token", "")
    with pytest.raises(HTTPException) as err:
        asyncio.run(webapp_auth.require_webapp_user("query_id=1&hash=" + "a" * 64, repo=None))
    assert err.value.status_code == 503
    assert err.value.headers["Retry-After"] == "60"
    assert recorded == [], "без токена це не підробка підпису"
    assert any(getattr(r, "event", "") == "miniapp.bot_token_missing" for r in caplog.records)


def test_test_mode_events_are_described():
    from shop import security_log
    for code in ("security.test_mode.enabled", "security.test_mode.disabled"):
        assert code in security_log.CATALOG


@pytest.mark.parametrize("raw, stored", [
    ("t.me/accord_shop_bot/app", "https://t.me/accord_shop_bot/app"),
    ("@accord_shop_bot", "https://t.me/accord_shop_bot"),
    ("http://t.me/accord_shop_bot", "https://t.me/accord_shop_bot"),
    (" https://t.me/accord_shop_bot/app ", "https://t.me/accord_shop_bot/app"),
])
def test_miniapp_link_pasted_from_botfather_is_normalised(raw, stored):
    from api.schemas import ShopSettingsIn as SettingsUpdate
    assert SettingsUpdate(miniapp_url=raw).miniapp_url == stored


def test_miniapp_link_to_storefront_page_explains_what_is_needed():
    from pydantic import ValidationError
    from api.schemas import ShopSettingsIn as SettingsUpdate
    with pytest.raises(ValidationError, match="Потрібне посилання Telegram на Mini App"):
        SettingsUpdate(miniapp_url="https://shop.accordniche.pp.ua")
