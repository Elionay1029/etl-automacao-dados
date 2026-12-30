"""Integration checks using only temporary, synthetic sales data."""

from __future__ import annotations

import csv
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from openpyxl import Workbook

from etl_automacao.pipeline import run_pipeline


FIELDS = (
    "id_venda",
    "data_venda",
    "cliente",
    "produto",
    "quantidade",
    "preco_unitario",
)
COUNTERS = (
    "arquivos_processados",
    "linhas_extraidas",
    "linhas_validas",
    "linhas_rejeitadas",
    "duplicatas_removidas",
    "inseridos",
    "atualizados",
    "inalterados",
    "total_no_banco",
    "receita_total_centavos",
)


def sale(identifier: str | int | None = "V001", **changes: object) -> dict[str, object]:
    record: dict[str, object] = {
        "id_venda": identifier,
        "data_venda": "2025-01-10",
        "cliente": "Cliente de teste",
        "produto": "Teclado",
        "quantidade": 2,
        "preco_unitario": "12.50",
    }
    record.update(changes)
    return record


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="etl-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.input_dir = self.root / "entrada"
        self.input_dir.mkdir()
        self.output_dir = self.root / "saida"
        self.database = self.root / "warehouse.db"
        self.database_url = f"sqlite:///{self.database.as_posix()}"

    def write_csv(
        self,
        name: str,
        records: list[dict[str, object]],
        fields: tuple[str, ...] = FIELDS,
    ) -> Path:
        path = self.input_dir / name
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(records)
        return path

    def write_json(self, name: str, records: object) -> Path:
        path = self.input_dir / name
        path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        return path

    def write_xlsx(self, name: str, records: list[dict[str, object]]) -> Path:
        path = self.input_dir / name
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Vendas"
        sheet.append(list(FIELDS))
        for record in records:
            sheet.append([record[field] for field in FIELDS])
        workbook.create_sheet("Outra aba").append(["Conteudo fora da tabela de vendas"])
        workbook.save(path)
        workbook.close()
        return path

    def run_etl(self, path: Path | None = None) -> dict[str, object]:
        result = run_pipeline(path or self.input_dir, self.output_dir, self.database_url)
        for key in COUNTERS:
            self.assertIn(key, result)
            self.assertIs(type(result[key]), int, key)
        return result

    def database_rows(self) -> list[dict[str, object]]:
        if not self.database.exists():
            return []
        with closing(sqlite3.connect(self.database)) as connection:
            connection.row_factory = sqlite3.Row
            table = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'vendas'"
            ).fetchone()
            if table is None:
                return []
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT id_venda, data_venda, cliente, produto, quantidade, "
                    "preco_unitario_centavos, valor_total_centavos, arquivo_origem "
                    "FROM vendas ORDER BY id_venda"
                )
            ]

    def read_output_csv(self, filename: str) -> list[dict[str, str]]:
        with (self.output_dir / filename).open(
            "r", encoding="utf-8-sig", newline=""
        ) as stream:
            sample = stream.read(4096)
            stream.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;")
            except csv.Error:
                dialect = csv.excel
            return list(csv.DictReader(stream, dialect=dialect))

    def test_csv_json_xlsx_deduplicate_and_export_exact_money(self) -> None:
        first = sale()
        self.write_csv("01-vendas.csv", [first])
        self.write_json(
            "02-vendas.json",
            [sale("V002", produto="Mouse", quantidade=1, preco_unitario="7.90")],
        )
        self.write_xlsx(
            "03-vendas.xlsx",
            [first, sale("V003", produto="Cabo", quantidade=3, preco_unitario="2.00")],
        )

        result = self.run_etl()

        self.assertEqual(result["arquivos_processados"], 3)
        self.assertEqual(result["linhas_extraidas"], 4)
        self.assertEqual(result["linhas_rejeitadas"], 0)
        self.assertEqual(result["duplicatas_removidas"], 1)
        self.assertEqual(result["inseridos"], 3)
        self.assertEqual(result["atualizados"], 0)
        self.assertEqual(result["inalterados"], 0)
        self.assertEqual(result["total_no_banco"], 3)
        self.assertEqual(result["receita_total_centavos"], 3890)

        rows = self.database_rows()
        self.assertEqual([row["id_venda"] for row in rows], ["V001", "V002", "V003"])
        self.assertEqual([row["valor_total_centavos"] for row in rows], [2500, 790, 600])
        self.assertEqual(rows[0]["data_venda"], "2025-01-10")

        for filename in (
            "vendas_tratadas.csv",
            "relatorio_por_produto.csv",
            "rejeitados.csv",
            "resumo_execucao.json",
        ):
            self.assertTrue((self.output_dir / filename).is_file(), filename)
        exported = {row["id_venda"]: row for row in self.read_output_csv("vendas_tratadas.csv")}
        self.assertEqual(len(exported), 3)
        self.assertEqual(exported["V001"]["preco_unitario"], "12.50")
        self.assertEqual(exported["V001"]["valor_total"], "25.00")
        self.assertEqual(exported["V002"]["valor_total"], "7.90")
        self.assertEqual(self.read_output_csv("rejeitados.csv"), [])
        summary = json.loads((self.output_dir / "resumo_execucao.json").read_text(encoding="utf-8"))
        for key in COUNTERS:
            self.assertEqual(summary[key], result[key], key)

    def test_json_integer_ids_keep_exact_precision_with_missing_id(self) -> None:
        first = 9007199254740992
        second = first + 1
        missing = sale()
        missing.pop("id_venda")
        path = self.write_json("ids.json", [
            sale(first, preco_unitario=0.1), sale(second), missing, sale(None),
        ])

        result = self.run_etl(path)
        self.assertEqual(result["linhas_validas"], 2)
        self.assertEqual(result["linhas_rejeitadas"], 2)
        self.assertEqual(result["duplicatas_removidas"], 0)
        self.assertEqual(result["inseridos"], 2)
        self.assertEqual(result["receita_total_centavos"], 2520)
        self.assertEqual([row["id_venda"] for row in self.database_rows()],
                         [str(first), str(second)])
        self.assertEqual([row["linha"] for row in self.read_output_csv("rejeitados.csv")], ["4", "5"])
        rerun = self.run_etl(path)
        self.assertEqual(rerun["inseridos"], 0)
        self.assertEqual(rerun["inalterados"], 2)

    def test_rerun_is_idempotent(self) -> None:
        path = self.write_csv("vendas.csv", [sale(), sale("V002")])
        first_result = self.run_etl(path)
        snapshot = self.database_rows()

        second_result = self.run_etl(path)

        self.assertEqual(first_result["inseridos"], 2)
        self.assertEqual(second_result["inseridos"], 0)
        self.assertEqual(second_result["atualizados"], 0)
        self.assertEqual(second_result["inalterados"], 2)
        self.assertEqual(second_result["total_no_banco"], 2)
        self.assertEqual(second_result["receita_total_centavos"], 5000)
        self.assertEqual(self.database_rows(), snapshot)

    def test_changed_sale_updates_existing_identifier(self) -> None:
        path = self.write_csv("vendas.csv", [sale()])
        self.run_etl(path)
        self.write_csv("vendas.csv", [sale(quantidade=3, preco_unitario="8.90")])

        result = self.run_etl(path)

        self.assertEqual(result["inseridos"], 0)
        self.assertEqual(result["atualizados"], 1)
        self.assertEqual(result["inalterados"], 0)
        self.assertEqual(result["total_no_banco"], 1)
        self.assertEqual(result["receita_total_centavos"], 2670)
        row = self.database_rows()[0]
        self.assertEqual(row["quantidade"], 3)
        self.assertEqual(row["preco_unitario_centavos"], 890)
        self.assertEqual(row["valor_total_centavos"], 2670)

    def test_origin_alone_does_not_count_as_update(self) -> None:
        first_path = self.write_csv("origem-a.csv", [sale()])
        self.run_etl(first_path)
        second_path = self.write_json("origem-b.json", [sale()])

        result = self.run_etl(second_path)

        self.assertEqual(result["inseridos"], 0)
        self.assertEqual(result["atualizados"], 0)
        self.assertEqual(result["inalterados"], 1)
        self.assertEqual(result["total_no_banco"], 1)
        self.assertEqual(result["receita_total_centavos"], 2500)

    def test_invalid_row_is_quarantined_without_overwriting_existing_sale(self) -> None:
        path = self.write_csv("vendas.csv", [sale()])
        self.run_etl(path)
        previous = self.database_rows()[0]
        self.write_csv("vendas.csv", [sale(quantidade=0), sale("V002")])

        result = self.run_etl(path)

        self.assertEqual(result["linhas_extraidas"], 2)
        self.assertEqual(result["linhas_validas"], 1)
        self.assertEqual(result["linhas_rejeitadas"], 1)
        self.assertEqual(result["inseridos"], 1)
        self.assertEqual(result["atualizados"], 0)
        self.assertEqual(result["total_no_banco"], 2)
        self.assertEqual(result["receita_total_centavos"], 5000)
        self.assertEqual(self.database_rows()[0], previous)
        self.assertEqual(len(self.read_output_csv("rejeitados.csv")), 1)

    def test_all_invalid_rows_write_rejections_and_leave_database_unchanged(self) -> None:
        path = self.write_csv("vendas.csv", [sale()])
        self.run_etl(path)
        snapshot = self.database_rows()
        self.write_csv(
            "vendas.csv",
            [
                sale(quantidade=0),
                sale("V002", data_venda="2025-02-30"),
                sale("", preco_unitario="invalido"),
            ],
        )

        with self.assertRaises(ValueError):
            self.run_etl(path)

        self.assertEqual(self.database_rows(), snapshot)
        self.assertEqual(len(self.read_output_csv("rejeitados.csv")), 3)

    def test_conflicting_duplicates_abort_whole_batch_before_database_changes(self) -> None:
        original_path = self.write_csv("existente.csv", [sale()])
        self.run_etl(original_path)
        snapshot = self.database_rows()
        conflicting = self.write_json(
            "conflito.json",
            [
                sale("V002"),
                sale("V003"),
                sale("V002", preco_unitario="99.00"),
                sale(preco_unitario="88.00"),
            ],
        )

        with self.assertRaises(ValueError):
            self.run_etl(conflicting)

        self.assertEqual(self.database_rows(), snapshot)

    def test_json_requires_an_array_of_records(self) -> None:
        for index, payload in enumerate((sale(), {"records": [sale()]}, ["not a record"])):
            with self.subTest(payload=payload):
                path = self.write_json(f"invalid-{index}.json", payload)
                with self.assertRaises(ValueError):
                    self.run_etl(path)
                self.assertEqual(self.database_rows(), [])

    def test_malformed_json_fails_without_inserting_records(self) -> None:
        path = self.input_dir / "incompleto.json"
        path.write_text('[{"id_venda": "V001"}', encoding="utf-8")

        with self.assertRaises(ValueError):
            self.run_etl(path)

        self.assertEqual(self.database_rows(), [])

    def test_missing_required_column_fails_without_inserting_records(self) -> None:
        record = sale()
        del record["preco_unitario"]
        path = self.write_csv("sem-preco.csv", [record], FIELDS[:-1])

        with self.assertRaises(ValueError):
            self.run_etl(path)

        self.assertEqual(self.database_rows(), [])

    def test_duplicate_csv_headers_are_rejected_before_loading(self) -> None:
        path = self.input_dir / "cabecalho-duplicado.csv"
        path.write_text(
            "id_venda,id_venda,data_venda,cliente,produto,quantidade,preco_unitario\n"
            "V001,V002,2025-01-10,Cliente de teste,Teclado,2,12.50\n",
            encoding="utf-8",
        )

        with self.assertRaises(ValueError):
            self.run_etl(path)

        self.assertEqual(self.database_rows(), [])

    def test_duplicate_xlsx_headers_are_rejected_before_loading(self) -> None:
        path = self.input_dir / "cabecalho-duplicado.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["id_venda", *FIELDS])
        sheet.append(["V001", "V002", "2025-01-10", "Cliente de teste", "Teclado", 2, "12.50"])
        workbook.save(path)
        workbook.close()

        with self.assertRaises(ValueError):
            self.run_etl(path)

        self.assertEqual(self.database_rows(), [])

    def test_duplicate_json_keys_are_rejected_before_loading(self) -> None:
        path = self.input_dir / "chave-duplicada.json"
        path.write_text(
            '[{"id_venda":"V001","id_venda":"V002","data_venda":"2025-01-10",'
            '"cliente":"Cliente de teste","produto":"Teclado",'
            '"quantidade":2,"preco_unitario":"12.50"}]',
            encoding="utf-8",
        )

        with self.assertRaises(ValueError):
            self.run_etl(path)

        self.assertEqual(self.database_rows(), [])

    def test_missing_input_is_reported(self) -> None:
        with self.assertRaises((FileNotFoundError, ValueError)):
            self.run_etl(self.input_dir / "nao-existe.csv")
        self.assertEqual(self.database_rows(), [])


if __name__ == "__main__":
    unittest.main()
