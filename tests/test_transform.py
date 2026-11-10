"""Testes unitários das regras de normalização e qualidade das vendas."""

from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

import pandas as pd

from etl_automacao.transform import transform_frame


def sale(**changes):
    result = {
        "id_venda": "V001", "data_venda": "2026-11-10", "cliente": "  Ana   Silva ",
        "produto": " Teclado ", "quantidade": "2", "preco_unitario": "R$ 1.234,56",
    }
    result.update(changes)
    return result


class TransformFrameTests(unittest.TestCase):
    def transform(self, **changes):
        return transform_frame(pd.DataFrame([sale(**changes)]), "vendas.csv")

    def test_normalizes_headers_text_and_exact_cents(self):
        frame = pd.DataFrame([sale()]).rename(columns={
            "id_venda": " ID VENDA ", "data_venda": "Data Venda",
            "preco_unitario": "Preço Unitário",
        })
        before = frame.copy(deep=True)
        accepted, rejected = transform_frame(frame, "vendas.csv")
        self.assertEqual(rejected, [])
        self.assertEqual(accepted[0], {
            "id_venda": "V001", "data_venda": date(2026, 11, 10), "cliente": "Ana Silva",
            "produto": "Teclado", "quantidade": 2, "preco_unitario_centavos": 123456,
            "valor_total_centavos": 246912, "arquivo_origem": "vendas.csv",
        })
        pd.testing.assert_frame_equal(frame, before)

    def test_missing_required_columns_abort_schema(self):
        with self.assertRaisesRegex(ValueError, "Colunas obrigatórias ausentes:.*produto"):
            transform_frame(pd.DataFrame([sale()]).drop(columns="produto"), "in.csv")

    def test_normalized_column_collision_aborts_schema(self):
        frame = pd.DataFrame([sale()])
        frame["Preço Unitário"] = "1.00"
        with self.assertRaisesRegex(ValueError, "conflitantes"):
            transform_frame(frame, "in.csv")

    def test_duplicate_exact_headers_are_rejected(self):
        frame = pd.DataFrame([[1, 2]], columns=["id_venda", "id_venda"])
        with self.assertRaisesRegex(ValueError, "duplicados"):
            transform_frame(frame, "in.csv")

    def test_empty_frame_with_schema_is_valid(self):
        accepted, rejected = transform_frame(pd.DataFrame(columns=list(sale())), "in.csv")
        self.assertEqual((accepted, rejected), ([], []))

    def test_extra_columns_are_ignored(self):
        accepted, rejected = self.transform(coluna_extra="ignorada")
        self.assertFalse(rejected)
        self.assertNotIn("coluna_extra", accepted[0])

    def test_supported_prices(self):
        examples = [
            ("12.30", 1230), ("12,30", 1230), ("1.234,56", 123456),
            (" R$ 1.234,56 ", 123456), (Decimal("0.01"), 1),
            (0.1, 10), (12, 1200), ("0002.50", 250), ("1234", 123400),
        ]
        for value, expected in examples:
            with self.subTest(value=value):
                accepted, rejected = self.transform(preco_unitario=value)
                self.assertFalse(rejected)
                self.assertEqual(accepted[0]["preco_unitario_centavos"], expected)

    def test_invalid_prices_are_quarantined_without_rounding(self):
        examples = [None, pd.NA, "", " ", True, False, 0, -1, "-1.00", float("nan"),
                    float("inf"), Decimal("NaN"), Decimal("Infinity"), "1.234", "1,234",
                    "12.345,6,7", "1,234.56", "12.345", "12.300", Decimal("1.001"),
                    "1000000000.00", [], {"valor": 1}]
        for value in examples:
            with self.subTest(value=repr(value)):
                accepted, rejected = self.transform(preco_unitario=value)
                self.assertFalse(accepted)
                self.assertIn("preco_unitario:", rejected[0]["motivo"])

    def test_maximum_price_and_quantity_are_exact(self):
        accepted, rejected = self.transform(preco_unitario="999999999.99", quantidade=10000)
        self.assertFalse(rejected)
        self.assertEqual(accepted[0]["valor_total_centavos"], 999999999990000)

    def test_valid_quantities(self):
        for value in [1, "2", 2.0, Decimal("3.0"), 10000]:
            with self.subTest(value=value):
                accepted, rejected = self.transform(quantidade=value)
                self.assertFalse(rejected)
                self.assertIsInstance(accepted[0]["quantidade"], int)

    def test_fractional_and_invalid_quantities_are_not_truncated(self):
        for value in [0, -1, 10001, 1.5, Decimal("1.5"), Decimal("1E+1000000"), "1.5", "1,5", True,
                      float("nan"), float("inf"), None, "", [1]]:
            with self.subTest(value=repr(value)):
                accepted, rejected = self.transform(quantidade=value)
                self.assertFalse(accepted)
                self.assertIn("quantidade:", rejected[0]["motivo"])

    def test_date_formats_and_excel_midnight(self):
        for value in ["2026-11-10", "10/11/2026", date(2026, 11, 10),
                      datetime(2026, 11, 10), pd.Timestamp("2026-11-10")]:
            with self.subTest(value=value):
                accepted, rejected = self.transform(data_venda=value)
                self.assertFalse(rejected)
                self.assertEqual(accepted[0]["data_venda"], date(2026, 11, 10))

    def test_invalid_and_ambiguous_dates_are_rejected(self):
        for value in ["11/10/26", "2026-1-10", "2026-02-30", "31/04/2026", "10-11-2026",
                      "2026-11-10T00:00:00", 45200, None, pd.NaT,
                      datetime(2026, 11, 10, 12), datetime(2026, 11, 10, tzinfo=timezone.utc),
                      pd.Timestamp("2026-11-10 00:00:00.000000001")]:
            with self.subTest(value=repr(value)):
                accepted, rejected = self.transform(data_venda=value)
                self.assertFalse(accepted)
                self.assertIn("data_venda:", rejected[0]["motivo"])

    def test_dates_respect_mysql_lower_year_boundary(self):
        for value in ["0001-01-01", "0999-12-31", "01/01/0001", "31/12/0999",
                      date(1, 1, 1), date(999, 12, 31), datetime(1, 1, 1),
                      datetime(999, 12, 31)]:
            with self.subTest(value=repr(value)):
                accepted, rejected = self.transform(data_venda=value)
                self.assertFalse(accepted)
                self.assertIn("entre 1000 e 9999", rejected[0]["motivo"])
        for value in ["1000-01-01", "01/01/1000", date(1000, 1, 1), datetime(1000, 1, 1)]:
            with self.subTest(value=repr(value)):
                accepted, rejected = self.transform(data_venda=value)
                self.assertFalse(rejected)
                self.assertEqual(accepted[0]["data_venda"], date(1000, 1, 1))

    def test_numeric_excel_identifier_has_no_decimal_suffix(self):
        for value, expected in [(10, "10"), (10.0, "10"), (Decimal("10.0"), "10"),
                                ("0010", "0010")]:
            with self.subTest(value=value):
                accepted, rejected = self.transform(id_venda=value)
                self.assertFalse(rejected)
                self.assertEqual(accepted[0]["id_venda"], expected)

    def test_invalid_identifiers(self):
        for value in [True, False, None, float("inf"), 1.5, Decimal("1.5"),
                      "", "x" * 65, float(2**54), Decimal("1E+1000000"), [1]]:
            with self.subTest(value=repr(value)):
                accepted, rejected = self.transform(id_venda=value)
                self.assertFalse(accepted)
                self.assertIn("id_venda:", rejected[0]["motivo"])

    def test_text_validation_and_case_preservation(self):
        accepted, rejected = self.transform(cliente=" ACME  Brasil ", produto=" iPhone Pro ")
        self.assertFalse(rejected)
        self.assertEqual(accepted[0]["cliente"], "ACME Brasil")
        self.assertEqual(accepted[0]["produto"], "iPhone Pro")
        for field, value in [("cliente", ""), ("cliente", 123), ("cliente", "a" * 121),
                             ("produto", "abc\x00def"), ("produto", None)]:
            with self.subTest(field=field, value=value):
                accepted, rejected = self.transform(**{field: value})
                self.assertFalse(accepted)
                self.assertIn(field + ":", rejected[0]["motivo"])

    def test_rejects_rows_independently_and_uses_logical_row_numbers(self):
        frame = pd.DataFrame([sale(), sale(id_venda="V002", quantidade=0), sale(id_venda="V003")],
                             index=[20, 50, 80])
        accepted, rejected = transform_frame(frame, "vendas.xlsx")
        self.assertEqual([row["id_venda"] for row in accepted], ["V001", "V003"])
        self.assertEqual(rejected[0]["linha"], 3)
        self.assertEqual(rejected[0]["arquivo"], "vendas.xlsx")
        self.assertEqual(rejected[0]["id_venda"], "V002")

    def test_all_invalid_fields_are_reported_together(self):
        accepted, rejected = self.transform(cliente="", quantidade=0, preco_unitario="bad")
        self.assertFalse(accepted)
        for field in ["cliente", "quantidade", "preco_unitario"]:
            self.assertIn(field + ":", rejected[0]["motivo"])


if __name__ == "__main__":
    unittest.main()
