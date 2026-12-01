"""Online card payments: LiqPay, WayForPay, plata by mono — signatures, callbacks, order status."""
import base64
import hashlib
import hmac
import json
from decimal import Decimal

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.routers import payments as router
from api.webapp_auth import require_webapp_user
from shop import models as m
from shop.entities import OrderStatus
from shop.repo.factory import get_repo
from shop.repo.sql import SqlRepository
from shop.services import payments


@pytest.fixture
def keys(monkeypatch):
    for name, value in {'LIQPAY_PUBLIC_KEY': 'sandbox_i1', 'LIQPAY_PRIVATE_KEY': 'sandbox_secret',
                        'WAYFORPAY_MERCHANT_ACCOUNT': 'accord_pp_ua', 'WAYFORPAY_SECRET_KEY': 'wfp-secret',
                        'MONOBANK_TOKEN': 'mono-token'}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv('PAYMENT_PROVIDER', 'liqpay')
    payments.Monobank._public_key = None
    payments.Monobank._key_at = float('-inf')


@pytest_asyncio.fixture
async def env(keys):
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as connection:
        await connection.run_sync(m.Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        session.add_all([m.User(id=1, tg_id=111, referral_code='a'), m.User(id=2, tg_id=222, referral_code='b')])
        for order_id, method, user in ((1, 'online', 1), (2, 'cod', 1), (3, 'online', 2)):
            session.add(m.Order(id=order_id, user_id=user, status=m.OrderStatus.NEW, payment_method=method,
                                total=Decimal('590.00'), subtotal=Decimal('590.00')))
        await session.commit()
        repo = SqlRepository(session)
        app = FastAPI()
        app.include_router(router.public, prefix='/api/public/payments')
        app.include_router(router.mini, prefix='/api/shop')
        app.dependency_overrides[get_repo] = lambda: repo
        app.dependency_overrides[require_webapp_user] = lambda: m.User(id=1, tg_id=111)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='https://accordniche.pp.ua') as http:
            yield http, repo, session
    await engine.dispose()


def liqpay_callback(order_id, payment_id, status='success', amount=590.0, key='sandbox_secret'):
    data = base64.b64encode(json.dumps({'order_id': f'accord-{order_id}-{payment_id}', 'status': status, 'amount': amount,
                                        'currency': 'UAH', 'payment_id': 777, 'sender_card_mask2': '4242****42'}).encode()).decode()
    signature = base64.b64encode(hashlib.sha1((key + data + key).encode()).digest()).decode()
    return {'data': data, 'signature': signature}


async def order_status(session, order_id):
    session.expire_all()
    return (await session.get(m.Order, order_id)).status


@pytest.mark.asyncio
async def test_liqpay_link_and_signed_callback_marks_the_order_paid(env, monkeypatch):
    http, repo, session = env
    started = (await http.post('/api/shop/orders/1/pay')).json()
    assert started['provider'] == 'liqpay' and started['url'].startswith('https://www.liqpay.ua/api/3/checkout?data=')
    from urllib.parse import parse_qs, urlsplit
    query = parse_qs(urlsplit(started['url']).query)
    params = json.loads(base64.b64decode(query['data'][0]))
    assert params['amount'] == 590.0 and params['currency'] == 'UAH' and params['order_id'] == 'accord-1-1'
    assert params['server_url'] == 'https://accordniche.pp.ua/api/public/payments/liqpay'
    assert params['result_url'] == 'https://accordniche.pp.ua/order/success?order=1&payment=1'
    assert query['signature'][0] == payments.LiqPay.sign(query['data'][0])
    again = (await http.post('/api/shop/orders/1/pay')).json()
    assert again['url'] == started['url'], 'an open payment is reused'
    changed = []
    from shop.services import shop_service
    real = shop_service.change_order_status

    async def spy(repo_, order, status, *, origin='shop'):
        changed.append((status, origin))
        return await real(repo_, order, status, origin=origin)
    monkeypatch.setattr(shop_service, 'change_order_status', spy)
    response = await http.post('/api/public/payments/liqpay', data=liqpay_callback(1, 1))
    assert response.status_code == 200
    assert changed == [(OrderStatus.ACCEPTED, 'payment'), (OrderStatus.PAID, 'payment')]
    assert await order_status(session, 1) == m.OrderStatus.PAID
    status = (await http.get('/api/shop/orders/1/payment')).json()
    assert status['status'] == 'success' and status['title'] == 'LiqPay' and status['amount'] == '590.00'
    assert (await http.post('/api/shop/orders/1/pay')).status_code == 409, 'already paid'
    # A repeated or late callback changes nothing.
    assert (await http.post('/api/public/payments/liqpay', data=liqpay_callback(1, 1, status='processing'))).status_code == 200
    assert (await http.get('/api/shop/orders/1/payment')).json()['status'] == 'success'


@pytest.mark.asyncio
async def test_forged_or_wrong_amount_callbacks_are_refused(env):
    http, repo, session = env
    await http.post('/api/shop/orders/1/pay')
    forged = await http.post('/api/public/payments/liqpay', data=liqpay_callback(1, 1, key='guess'))
    assert forged.status_code == 403
    cheaper = await http.post('/api/public/payments/liqpay', data=liqpay_callback(1, 1, amount=1.0))
    assert cheaper.status_code == 409
    assert await order_status(session, 1) == m.OrderStatus.NEW
    unknown = await http.post('/api/public/payments/liqpay', data=liqpay_callback(1, 99))
    assert unknown.status_code == 404


@pytest.mark.asyncio
async def test_only_own_online_orders_can_be_paid(env):
    http, repo, session = env
    assert (await http.post('/api/shop/orders/3/pay')).status_code == 404, 'another customer'
    assert (await http.post('/api/shop/orders/2/pay')).status_code == 409, 'cash on delivery'


@pytest.mark.asyncio
async def test_wayforpay_invoice_and_callback_with_signed_answer(env, monkeypatch):
    http, repo, session = env
    monkeypatch.setenv('PAYMENT_PROVIDER', 'wayforpay')
    sent = {}

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json=None, headers=None):
            sent.update(json)
            return httpx.Response(200, json={'reason': 'Ok', 'reasonCode': 1100, 'invoiceUrl': 'https://secure.wayforpay.com/invoice/abc'})
    monkeypatch.setattr(payments.httpx, 'AsyncClient', Client)
    started = (await http.post('/api/shop/orders/1/pay')).json()
    assert started['url'] == 'https://secure.wayforpay.com/invoice/abc'
    line = ';'.join(str(v) for v in ['accord_pp_ua', 'accordniche.pp.ua', 'accord-1-1', sent['orderDate'], '590.00', 'UAH',
                                     sent['productName'][0], 1, '590.00'])
    assert sent['merchantSignature'] == hmac.new(b'wfp-secret', line.encode(), hashlib.md5).hexdigest()
    assert sent['transactionType'] == 'CREATE_INVOICE' and sent['serviceUrl'].endswith('/api/public/payments/wayforpay')
    body = {'merchantAccount': 'accord_pp_ua', 'orderReference': 'accord-1-1', 'amount': '__AMOUNT__', 'currency': 'UAH',
            'authCode': '541963', 'cardPan': '41****8217', 'transactionStatus': 'Approved', 'reasonCode': 1100}
    signed = ';'.join(['accord_pp_ua', 'accord-1-1', '590.00', 'UAH', '541963', '41****8217', 'Approved', '1100'])
    body['merchantSignature'] = hmac.new(b'wfp-secret', signed.encode(), hashlib.md5).hexdigest()
    raw = json.dumps(body).replace('"__AMOUNT__"', '590.00')  # a JSON number, signed as sent
    answer = await http.post('/api/public/payments/wayforpay', content=raw, headers={'content-type': 'application/json'})
    assert answer.status_code == 200
    reply = answer.json()
    assert reply['status'] == 'accept' and reply['orderReference'] == 'accord-1-1'
    assert reply['signature'] == hmac.new(b'wfp-secret', f"accord-1-1;accept;{reply['time']}".encode(), hashlib.md5).hexdigest()
    assert await order_status(session, 1) == m.OrderStatus.PAID
    body['merchantSignature'] = '0' * 32
    assert (await http.post('/api/public/payments/wayforpay', content=json.dumps(body))).status_code == 403


@pytest.mark.asyncio
async def test_monobank_invoice_and_ecdsa_webhook(env, monkeypatch):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    http, repo, session = env
    monkeypatch.setenv('PAYMENT_PROVIDER', 'monobank')
    private = ec.generate_private_key(ec.SECP256K1())
    pem = private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    calls, keys_read = [], []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json=None, headers=None):
            calls.append((url, json, headers))
            return httpx.Response(200, json={'invoiceId': 'p2_9ZgpZVsl3', 'pageUrl': 'https://pay.mbnk.biz/p2_9ZgpZVsl3'})

        async def get(self, url, headers=None):
            keys_read.append(url)
            return httpx.Response(200, json={'key': base64.b64encode(pem).decode()})
    monkeypatch.setattr(payments.httpx, 'AsyncClient', Client)
    started = (await http.post('/api/shop/orders/1/pay')).json()
    url, body, headers = calls[0]
    assert started['url'] == 'https://pay.mbnk.biz/p2_9ZgpZVsl3' and url.endswith('/invoice/create')
    assert body['amount'] == 59000 and body['ccy'] == 980 and headers == {'X-Token': 'mono-token'}
    assert body['merchantPaymInfo']['reference'] == 'accord-1-1'
    raw = json.dumps({'invoiceId': 'p2_9ZgpZVsl3', 'status': 'success', 'amount': 59000, 'ccy': 980, 'reference': 'accord-1-1',
                      'paymentInfo': {'maskedPan': '444403******1902'}}).encode()
    sign = base64.b64encode(private.sign(raw, ec.ECDSA(hashes.SHA256()))).decode()
    assert (await http.post('/api/public/payments/monobank', content=raw, headers={'x-sign': sign})).status_code == 200
    assert await order_status(session, 1) == m.OrderStatus.PAID
    other = ec.generate_private_key(ec.SECP256K1())
    forged = base64.b64encode(other.sign(raw, ec.ECDSA(hashes.SHA256()))).decode()
    assert (await http.post('/api/public/payments/monobank', content=raw, headers={'x-sign': forged})).status_code == 403
    for _ in range(5):
        await http.post('/api/public/payments/monobank', content=raw, headers={'x-sign': forged})
    assert len(keys_read) == 1, 'forged webhooks do not make the shop call monobank each time'


@pytest.mark.asyncio
async def test_disabled_provider_and_checkout_validation(monkeypatch):
    monkeypatch.delenv('PAYMENT_PROVIDER', raising=False)
    assert payments.public_config() == {'enabled': False, 'provider': '', 'title': ''}
    from api.routers.shop import CheckoutIn
    with pytest.raises(Exception, match='Онлайн-оплата зараз недоступна'):
        CheckoutIn.model_validate({'contact_surname': 'К', 'contact_name': 'О', 'contact_phone': '+380671234567',
                                   'city': 'Київ', 'address': 'Відділення 1', 'payment_method': 'online'})
    monkeypatch.setenv('PAYMENT_PROVIDER', 'monobank')
    assert payments.public_config()['enabled'] is False, 'a provider without keys stays off'
    monkeypatch.setenv('MONOBANK_TOKEN', '"mono-token"')
    assert payments.public_config() == {'enabled': True, 'provider': 'monobank', 'title': 'plata by mono'}


def test_callbacks_never_reach_the_test_mode_sandbox():
    from api.test_mode_middleware import LIVE_ONLY
    assert {f'/api/public/payments/{name}' for name in payments.PROVIDERS} <= LIVE_ONLY


@pytest.mark.asyncio
async def test_a_second_paid_invoice_of_one_order_is_reported(env, caplog):
    http, repo, session = env
    await http.post('/api/shop/orders/1/pay')
    # An older invoice (e.g. from another provider before a switch) is still payable.
    session.add(m.Payment(id=2, order_id=1, provider='liqpay', reference='accord-1-2', amount=Decimal('590.00'),
                          status='created', details={}))
    await session.commit()
    assert (await http.post('/api/public/payments/liqpay', data=liqpay_callback(1, 1))).status_code == 200
    with caplog.at_level('ERROR', logger='payments'):
        assert (await http.post('/api/public/payments/liqpay', data=liqpay_callback(1, 2))).status_code == 200
    assert any(getattr(r, 'event', '') == 'payment.duplicate' for r in caplog.records)
    assert await order_status(session, 1) == m.OrderStatus.PAID


def test_online_orders_count_in_sales_stats_and_notifications():
    from types import SimpleNamespace

    from shop.repo.sql import _stats_payment_method, stats_finance_values
    from shop.services.notifications import PAYMENT_LABELS
    assert _stats_payment_method(SimpleNamespace(payment_method='online', crm_snapshot={})) == 'online'
    sale = stats_finance_values('sale', m.OrderStatus.PAID, 'online', Decimal('590'))
    assert sale['received'] == Decimal('590') and sale['expected'] == 0
    assert PAYMENT_LABELS['online'] == 'карткою онлайн'


@pytest.mark.asyncio
async def test_order_history_offers_paying_an_unpaid_online_order(env, monkeypatch):
    http, repo, session = env
    from api.routers.shop import _orders_payload
    can_pay = {o['id']: o['can_pay'] for o in await _orders_payload(repo, 1, limit=10, offset=0)}
    assert can_pay == {1: True, 2: False}, 'online yes, cash on delivery no'
    monkeypatch.setenv('PAYMENT_PROVIDER', '')
    assert not any(o['can_pay'] for o in await _orders_payload(repo, 1, limit=10, offset=0)), 'provider off'
