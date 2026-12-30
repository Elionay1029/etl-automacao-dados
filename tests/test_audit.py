"""Audit mode shares production validation but never writes external state."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from etl_automacao.cli import main
from etl_automacao.pipeline import audit_batch, run_pipeline

def sale(identifier, quantity=2, price="12.50"):
    return {"id_venda": identifier, "data_venda": "2025-01-10",
            "cliente": "Ficticio", "produto": "Mouse",
            "quantidade": quantity, "preco_unitario": price}

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.input = self.root / "input"
        self.input.mkdir()

    def write(self, filename, rows):
        p = self.input / filename
        p.write_text(json.dumps(rows), encoding="utf-8")
        return p

    def test_audit_matches_normal_load_and_summarizes_each_source(self):
        self.write("a.json", [sale("A"), sale("B", 0)])
        self.write("b.json", [sale("A"), sale("C", 3)])
        with patch("etl_automacao.pipeline.load_records") as load:
            result = audit_batch(self.input)
            load.assert_not_called()
        self.assertEqual(result["fontes"], [
            {"arquivo": "a.json", "linhas_extraidas": 2, "linhas_validas": 1, "linhas_rejeitadas": 1},
            {"arquivo": "b.json", "linhas_extraidas": 2, "linhas_validas": 2, "linhas_rejeitadas": 0},
        ])
        self.assertEqual(result["vendas_unicas_no_lote"], 2)
        self.assertEqual(result["receita_lote_centavos"], 6250)
        self.assertEqual(result["quantidade_lote"], 5)
        summary = run_pipeline(self.input, self.root / "out", f"sqlite:///{self.root/'db.sqlite'}")
        for key in ["linhas_extraidas", "linhas_validas", "linhas_rejeitadas", "duplicatas_removidas"]:
            self.assertEqual(result[key], summary[key])
        self.assertEqual(result["receita_lote_centavos"], summary["receita_total_centavos"])

    def test_cli_does_not_configure_database_or_overwrite_reports(self):
        self.write("a.json", [sale("A"), sale("A")])
        out = self.root / "output"
        out.mkdir()
        existing = out / "resumo_execucao.json"
        existing.write_bytes(b"previous")
        stream = io.StringIO()
        with patch("etl_automacao.cli.database_configuration", side_effect=AssertionError("DB forbidden")), \
             patch("etl_automacao.pipeline.load_records", side_effect=AssertionError("DB forbidden")), \
             contextlib.redirect_stdout(stream):
            result = main(["--input", str(self.input), "--output", str(out), "--audit-only"])
        self.assertEqual(result, 0)
        self.assertEqual(existing.read_bytes(), b"previous")
        self.assertEqual(list(out.iterdir()), [existing])
        self.assertEqual(json.loads(stream.getvalue())["duplicatas_removidas"], 1)

    def test_all_invalid_audit_has_diagnostic_status(self):
        self.write("bad.json", [sale("A", 0)])
        with patch("etl_automacao.pipeline.load_records") as load:
            result = audit_batch(self.input)
            load.assert_not_called()
        self.assertEqual(result["status"], "auditoria_sem_registros_validos")
        self.assertEqual(result["linhas_rejeitadas"], 1)
        self.assertEqual(result["vendas_unicas_no_lote"], 0)
        self.assertEqual(result["receita_lote_centavos"], 0)

    def test_conflict_and_schema_fail_without_output_or_connection(self):
        p = self.write("conflict.json", [sale("A"), sale("A", 5)])
        out = self.root / "missing-output"
        for path in [p, self.write("schema.json", [{"id_venda": "A"}])]:
            with patch("etl_automacao.pipeline.load_records") as load, \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--input", str(path), "--output", str(out), "--audit-only"]), 2)
                load.assert_not_called()
            self.assertFalse(out.exists())

if __name__ == "__main__":
    unittest.main()
