"""Interface de linha de comando para execucao manual ou agendada."""
from __future__ import annotations

import argparse
import json
import os
import sys

from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from .pipeline import audit_batch, run_pipeline


def database_configuration(argument: str | None) -> str | URL:
    if argument:
        return argument
    if os.getenv('DATABASE_URL'):
        return os.environ['DATABASE_URL']
    if os.getenv('DB_BACKEND', '').lower() == 'mysql':
        required = ['MYSQL_DATABASE', 'MYSQL_USER', 'MYSQL_PASSWORD']
        if any(not os.getenv(key) for key in required):
            raise ValueError('Preencha MYSQL_DATABASE, MYSQL_USER e MYSQL_PASSWORD no ambiente.')
        return URL.create('mysql+pymysql', username=os.environ['MYSQL_USER'],
                          password=os.environ['MYSQL_PASSWORD'], host=os.getenv('MYSQL_HOST', '127.0.0.1'),
                          port=int(os.getenv('MYSQL_PORT', '3306')), database=os.environ['MYSQL_DATABASE'],
                          query={'charset': 'utf8mb4'})
    return 'sqlite:///data/warehouse.db'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='ETL de vendas: CSV, JSON e Excel para SQLite ou MySQL.')
    parser.add_argument('--input', default='data/raw', help='Pasta ou arquivo de entrada (padrao: data/raw).')
    parser.add_argument('--output', default='data/processed', help='Pasta dos relatorios (padrao: data/processed).')
    parser.add_argument('--database-url', help='URL SQLAlchemy; alternativa: variavel DATABASE_URL.')
    parser.add_argument("--audit-only", action="store_true", help="Audita o lote em JSON no terminal, sem banco ou arquivos de saida.")
    arguments = parser.parse_args(argv)
    try:
        if arguments.audit_only:
            summary = audit_batch(arguments.input)
        else:
            summary = run_pipeline(arguments.input, arguments.output, database_configuration(arguments.database_url))
    except SQLAlchemyError:
        print('Erro no banco de dados. Confira conexao, credenciais e disponibilidade do servico; carga nao concluida.', file=sys.stderr)
        return 2
    except (ValueError, OSError, ImportError) as error:
        print(f'Erro: {error}', file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0
