"""Значення поза діапазоном бази — 404/422, а не 500 (api/db_input_errors.py)."""
import asyncio

import asyncpg.exceptions as pg
from asyncpg.exceptions import _base
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from api.db_input_errors import database_input_error, is_input_error


def _wrapped(cause: BaseException) -> DBAPIError:
    """Як SQLAlchemy загортає помилку asyncpg: DBAPIError → orig → __cause__."""
    adapted = Exception("adapted asyncpg error")
    adapted.__cause__ = cause
    return DBAPIError("SELECT 1", {}, adapted)


def _app(error: BaseException) -> TestClient:
    app = FastAPI()
    app.add_exception_handler(DBAPIError, database_input_error)

    @app.api_route("/items/{item_id}", methods=["GET", "POST"])
    async def item(item_id: int):
        raise error

    return TestClient(app, raise_server_exceptions=False)


def test_out_of_range_id_is_recognised():
    error = _wrapped(_base.DataError("invalid input for query argument $1: 2147483648 (value out of int32 range)"))
    assert is_input_error(error)
    assert is_input_error(_wrapped(pg.NumericValueOutOfRangeError("numeric field overflow")))


def test_code_errors_are_not_masked():
    assert not is_input_error(_wrapped(pg.ForeignKeyViolationError("violates foreign key")))
    assert not is_input_error(_wrapped(pg.DivisionByZeroError("division by zero")))
    assert not is_input_error(None)


def test_read_of_impossible_id_is_404_and_write_is_422():
    client = _app(_wrapped(_base.DataError("value out of int32 range")))
    assert client.get("/items/2147483648").status_code == 404
    response = client.post("/items/2147483648")
    assert response.status_code == 422
    assert response.headers["cache-control"] == "no-store"


def test_other_database_errors_stay_500():
    client = _app(_wrapped(pg.ForeignKeyViolationError("violates foreign key")))
    assert client.get("/items/1").status_code == 500


def test_main_app_registers_handler():
    from api.main import app
    assert app.exception_handlers.get(DBAPIError) is database_input_error


class _Repo:
    def __init__(self, user):
        self.user, self.created = user, []

    async def get_user(self, user_id):
        return self.user

    async def list_wishlists(self, user_id):
        return []

    async def create_wishlist(self, user_id, name):  # must never be called by a read
        self.created.append(name)


def test_customer_wishlists_read_does_not_create_rows():
    from api.routers.customers import customer_wishlists
    repo = _Repo(user=object())
    assert asyncio.run(customer_wishlists(5, repo=repo, who=None)) == []
    assert repo.created == []


def test_customer_wishlists_unknown_customer_is_404():
    from api.routers.customers import customer_wishlists
    try:
        asyncio.run(customer_wishlists(5, repo=_Repo(user=None), who=None))
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("expected 404")


class _Session:
    async def get(self, model, key):
        return None


def test_inventory_disable_unknown_product_is_404():
    from shop.services import inventory
    try:
        asyncio.run(inventory.disable(_Session(), 999, "qa"))
    except inventory.InventoryError as exc:
        assert exc.status == 404
    else:
        raise AssertionError("expected InventoryError 404")


def test_inventory_routes_wrap_summary():
    import inspect
    from api.routers import inventory as router
    source = inspect.getsource(router)
    assert "return await inventory.summary(" not in source
