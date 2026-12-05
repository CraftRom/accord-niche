"""422 пише в журнал шлях до поля й тип помилки, але не саме значення."""
import json
import logging

import pytest
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request

from api.main import validation_error


@pytest.mark.asyncio
async def test_validation_failure_is_logged_without_values(caplog):
    request = Request({'type': 'http', 'method': 'POST', 'path': '/api/web/checkout',
                       'headers': [], 'query_string': b''})
    exc = RequestValidationError([
        {'loc': ('body', 'phone'), 'msg': 'bad', 'type': 'string_pattern_mismatch',
         'input': '+380991112233'},
    ])
    with caplog.at_level(logging.WARNING, logger='api.request'):
        response = await validation_error(request, exc)
    assert response.status_code == 422
    assert json.loads(response.body)['detail'][0]['loc'] == ['body', 'phone']
    record = next(r for r in caplog.records if getattr(r, 'event', '') == 'http.validation_failed')
    assert record.path == '/api/web/checkout' and record.method == 'POST'
    assert record.fields == 'body.phone: string_pattern_mismatch'
    assert '380991112233' not in record.getMessage()
