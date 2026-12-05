"""Побудова публічних посилань на бота та магазин.

Основний вхід у Mini App — Named Mini App Telegram. Це важливо не лише для
зручності: Telegram сам створює коректний WebApp-контекст і передає initData.
Прямі URL виду ``https://site/app/`` лишаються внутрішньою адресою вебзастосунку
для MenuButtonWebApp, але не використовуються у звичайних inline-кнопках.
"""
from __future__ import annotations

from urllib.parse import quote, urlsplit, urlunsplit
import os
import re

from shop.services.shop_settings import current


# Запасне посилання на Named Mini App, якщо його задали в оточенні. Раніше тут
# стояло значення за замовчуванням із Mini App ELFAR, і бот ACCORD без
# NAMED_MINIAPP_URL відкривав кнопкою «Відкрити магазин» чужий магазин.
# Тепер посилання збирається з налаштувань магазину (див. miniapp_url()).
NAMED_MINIAPP_URL = os.getenv("NAMED_MINIAPP_URL", "")
_TME_APP = re.compile(r"^https://t\.me/[A-Za-z0-9_]{3,64}/[A-Za-z0-9_]{1,64}$")
_NAME = re.compile(r"^[A-Za-z0-9_]{1,64}$")


def miniapp_url() -> str:
    """Канонічне посилання на Mini App цього магазину.

    1. «Посилання на Mini App» з панелі (або ACCORD_MINIAPP_URL);
    2. NAMED_MINIAPP_URL з оточення;
    3. https://t.me/<бот>/<коротка назва Mini App> з налаштувань бота;
    4. https://t.me/<бот> — бот відкриє магазин кнопкою меню;
    5. адреса вітрини, якщо бота ще не підключено.
    """
    shop = current()
    for candidate in (shop.site("miniapp_url"), os.getenv("NAMED_MINIAPP_URL", "")):
        candidate = (candidate or "").strip().rstrip("/")
        if _TME_APP.match(candidate):
            return candidate
    bot = bot_name()
    short = (getattr(shop, "miniapp_short_name", "") or "").strip().strip("/")
    if bot and _NAME.match(bot):
        if short and _NAME.match(short):
            return f"https://t.me/{bot}/{short}"
        return f"https://t.me/{bot}"
    from shop.telegram_menu import storefront_url
    return storefront_url(shop.public_url or "")


def canonical_button_url(url: str) -> str:
    """Rewrite historic shop links only, preserving deep-link query and fragment."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if parts.scheme in ('http', 'https') and (parts.hostname or '').lower() == 'www.elfar.pp.ua':
        return urlunsplit(('https', 'elfar.pp.ua', parts.path, parts.query, parts.fragment))
    return url


def bot_name() -> str:
    """Юзернейм бота без «собаки». Порожній рядок, якщо не заданий."""
    return (current().bot_username or "").lstrip("@").strip("/")


def app_link(start_param: str | None = None) -> str:
    """Канонічне посилання на Named Mini App.

    ``startapp`` передається Telegram усередині підписаного launch context і
    доступний як ``initDataUnsafe.start_param``. Так реферальні посилання та
    кнопки чату відкривають саме Mini App, не втрачаючи авторизацію Telegram.
    """
    base = miniapp_url()
    if not start_param:
        return base
    payload = quote(str(start_param).strip(), safe="-_")
    if not payload:
        return base
    # Без короткої назви Mini App параметр передається як /start-параметр бота
    key = "startapp" if _TME_APP.match(base) else "start"
    if not base.startswith("https://t.me/"):
        return base
    return f"{base}?{key}={payload}"


def chat_link(start_param: str | None = None) -> str:
    """Посилання саме в особистий чат із ботом, повз вітрину.

    Цей шлях потрібен, коли користувач ще не починав чат або заблокував бота:
    відкриття Mini App саме по собі не дає боту права ініціювати діалог.
    """
    name = bot_name()
    if not name:
        return ""
    if start_param:
        payload = quote(str(start_param).strip(), safe="-_")
        return f"https://t.me/{name}?start={payload}" if payload else f"https://t.me/{name}"
    return f"https://t.me/{name}"


def share_link(url: str, text: str = "Раджу цей магазин") -> str:
    """Нативний діалог «поділитися» Telegram."""
    return f"https://t.me/share/url?url={quote(canonical_button_url(url), safe='')}&text={quote(text)}"
