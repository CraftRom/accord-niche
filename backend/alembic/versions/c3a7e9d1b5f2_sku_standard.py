"""Стандарт артикула A-ГГГГ-НННННН-К: псевдоніми старих артикулів і виправлення.

Кожен товар, чий артикул не відповідає стандарту (інший формат, хибна
контрольна цифра, номер не збігається з ID), отримує новий: ГГГГ — ID
бренду, НННННН — ID товару, К — контрольна цифра GS1. Старий зберігається
в product_sku_aliases: пошук, імпорт, старі таблиці знаходять товар і за
ним, а фід Google Merchant лишає старий g:id, щоб історія товарів не
обнулилась. SalesDrive артикула не використовує (товари йдуть за ID).

Логіку артикула навмисно продубльовано тут, а не імпортовано з
застосунку: міграція має працювати однаково й через рік.
"""
import re

import sqlalchemy as sa
from alembic import op

revision = 'c3a7e9d1b5f2'
down_revision = 'f2c9a4d7b531'
branch_labels = None
depends_on = None

STANDARD_RE = re.compile(r"^A-(\d{4})-(\d{6,9})-(\d)$")


def _check_digit(digits):
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits)))
    return (10 - total % 10) % 10


def _valid(sku, pid):
    match = STANDARD_RE.fullmatch(sku or "")
    if not match:
        return False
    group, number, digit = match.groups()
    return _check_digit(group + number) == int(digit) and int(number) == pid


def _build(group_id, pid):
    group = f"{group_id if group_id and 0 < group_id < 10000 else 0:04d}"
    number = f"{pid:06d}"
    return f"A-{group}-{number}-{_check_digit(group + number)}"


def upgrade():
    op.create_table(
        'product_sku_aliases',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id', ondelete='CASCADE'), nullable=False),
        sa.Column('sku', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('sku', name='uq_product_sku_aliases_sku'),
    )
    op.create_index('ix_product_sku_aliases_product_id', 'product_sku_aliases', ['product_id'])

    bind = op.get_bind()
    rows = bind.execute(sa.text('SELECT id, sku, brand_id FROM products ORDER BY id')).all()
    broken = [row for row in rows if not _valid(row.sku, row.id)]
    # Дві фази: спершу тимчасові значення, щоб новий артикул одного товару
    # не зіткнувся з ще не виправленим старим артикулом іншого.
    for row in broken:
        bind.execute(sa.text('UPDATE products SET sku = :tmp WHERE id = :id'),
                     {'tmp': f'TMP-SKU-{row.id}', 'id': row.id})
    for row in broken:
        bind.execute(sa.text('UPDATE products SET sku = :sku WHERE id = :id'),
                     {'sku': _build(row.brand_id, row.id), 'id': row.id})
        old = (row.sku or '').strip()
        if old:
            bind.execute(sa.text('INSERT INTO product_sku_aliases (product_id, sku) VALUES (:id, :sku)'),
                         {'id': row.id, 'sku': old[:255]})


def downgrade():
    bind = op.get_bind()
    # Повертаємо найперший псевдонім — артикул, який був до виправлення.
    rows = bind.execute(sa.text(
        'SELECT product_id, sku FROM product_sku_aliases a WHERE a.id = '
        '(SELECT MIN(b.id) FROM product_sku_aliases b WHERE b.product_id = a.product_id)')).all()
    for row in rows:
        if len(row.sku) <= 32:
            bind.execute(sa.text('UPDATE products SET sku = :sku WHERE id = :id'),
                         {'sku': row.sku, 'id': row.product_id})
    op.drop_index('ix_product_sku_aliases_product_id', table_name='product_sku_aliases')
    op.drop_table('product_sku_aliases')
