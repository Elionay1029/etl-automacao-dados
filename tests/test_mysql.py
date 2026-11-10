"""Teste opt-in em schema MySQL dedicado; CI fornece servidor descartavel."""
from __future__ import annotations

import csv
import os
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from etl_automacao.pipeline import run_pipeline
from etl_automacao.storage import metadata


@unittest.skipUnless(os.getenv('TEST_MYSQL_URL'), 'Defina TEST_MYSQL_URL para um schema etl_test_ dedicado.')
class MySQLIntegrationTest(unittest.TestCase):
    def test_mysql_upsert_exact_money_and_case_sensitive_identifiers(self):
        url = os.environ['TEST_MYSQL_URL']
        database = make_url(url).database or ''
        if not database.startswith('etl_test_'):
            self.fail('TEST_MYSQL_URL deve apontar para schema de teste com prefixo etl_test_.')
        engine = create_engine(url)
        try:
            metadata.drop_all(engine)
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / 'raw'
                source.mkdir()
                records = [dict(id_venda=identifier, data_venda='2026-11-01', cliente='Cliente ficticio',
                                produto='Caderno', quantidade=3, preco_unitario='12.50')
                           for identifier in ['V001', 'v001']]
                def write():
                    with (source / 'vendas.csv').open('w', encoding='utf-8', newline='') as stream:
                        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
                        writer.writeheader()
                        writer.writerows(records)
                write()
                first = run_pipeline(source, root / 'out', url)
                second = run_pipeline(source, root / 'out', url)
                self.assertEqual(first['inseridos'], 2)
                self.assertEqual(second['inalterados'], 2)
                self.assertEqual(second['receita_total_centavos'], 7500)
                records[0]['quantidade'] = 4
                write()
                third = run_pipeline(source, root / 'out', url)
                self.assertEqual(third['atualizados'], 1)
                self.assertEqual(third['total_no_banco'], 2)
                self.assertEqual(third['receita_total_centavos'], 8750)
        finally:
            metadata.drop_all(engine)
            engine.dispose()
