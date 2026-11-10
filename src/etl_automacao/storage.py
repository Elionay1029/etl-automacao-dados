"""Carga transacional e idempotente em SQLite ou MySQL, sem valores float."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import (BigInteger, CheckConstraint, Column, Date, Integer, MetaData,
                        String, Table, create_engine, select)
from sqlalchemy.engine import URL, make_url
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

metadata = MetaData()
vendas = Table(
    'vendas', metadata,
    Column('id_venda', String(64), primary_key=True),
    Column('data_venda', Date, nullable=False),
    Column('cliente', String(120), nullable=False),
    Column('produto', String(120), nullable=False),
    Column('quantidade', Integer, nullable=False),
    Column('preco_unitario_centavos', BigInteger, nullable=False),
    Column('valor_total_centavos', BigInteger, nullable=False),
    Column('arquivo_origem', String(255), nullable=False),
    CheckConstraint('quantidade > 0', name='ck_vendas_quantidade'),
    CheckConstraint('preco_unitario_centavos > 0', name='ck_vendas_preco'),
    CheckConstraint('valor_total_centavos = quantidade * preco_unitario_centavos', name='ck_vendas_total'),
    mysql_charset='utf8mb4',
    mysql_collate='utf8mb4_bin',
)
BUSINESS_FIELDS = ('id_venda', 'data_venda', 'cliente', 'produto', 'quantidade',
                   'preco_unitario_centavos', 'valor_total_centavos')


def payload(record: dict) -> tuple:
    return tuple(record[name] for name in BUSINESS_FIELDS)


def load_records(records: list[dict], database_url: str | URL) -> tuple[list[dict], dict]:
    url = make_url(database_url)
    backend = url.get_backend_name()
    if backend not in {'sqlite', 'mysql'}:
        raise ValueError('Banco nao suportado. Use SQLite ou MySQL com PyMySQL.')
    if backend == 'mysql':
        url = url.set(drivername='mysql+pymysql')
    elif url.database and url.database != ':memory:':
        Path(url.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, pool_pre_ping=True)
    try:
        metadata.create_all(engine)
        counts = {'inseridos': 0, 'atualizados': 0, 'inalterados': 0}
        with engine.begin() as connection:
            previous = {row['id_venda']: dict(row) for row in connection.execute(select(vendas)).mappings()}
            changed = []
            for record in records:
                old = previous.get(record['id_venda'])
                if old is None:
                    counts['inseridos'] += 1
                    changed.append(record)
                elif payload(old) != payload(record):
                    counts['atualizados'] += 1
                    changed.append(record)
                else:
                    counts['inalterados'] += 1
            for offset in range(0, len(changed), 100):
                batch = changed[offset:offset + 100]
                if backend == 'sqlite':
                    statement = sqlite_insert(vendas).values(batch)
                    statement = statement.on_conflict_do_update(
                        index_elements=['id_venda'],
                        set_={c.name: statement.excluded[c.name] for c in vendas.c if c.name != 'id_venda'})
                else:
                    statement = mysql_insert(vendas).values(batch)
                    statement = statement.on_duplicate_key_update(
                        **{c.name: statement.inserted[c.name] for c in vendas.c if c.name != 'id_venda'})
                connection.execute(statement)
            warehouse = [dict(row) for row in connection.execute(select(vendas).order_by(vendas.c.id_venda)).mappings()]
        return warehouse, counts
    finally:
        engine.dispose()
