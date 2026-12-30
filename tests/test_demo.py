"""A demonstração visual publicada deve refletir a execução real do ETL."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
NS = {"svg": "http://www.w3.org/2000/svg"}


class DemoCardTests(unittest.TestCase):
    def test_demo_generates_current_accessible_svg(self) -> None:
        with tempfile.TemporaryDirectory(prefix="etl-test-card-") as directory:
            svg_path = Path(directory) / "cartao.svg"
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/run_demo.py"), "--svg", str(svg_path)],
                cwd=directory, env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8", timeout=60,
                check=True,
            )
            self.assertIn("Primeira carga: 12 vendas inseridas", result.stdout)
            self.assertIn("Segunda carga: 0 inseridas | 12 inalteradas", result.stdout)
            self.assertEqual(svg_path.read_bytes(), (ROOT / "docs/resultado-demo.svg").read_bytes())
            svg = ElementTree.parse(svg_path).getroot()
            self.assertEqual(svg.attrib["aria-labelledby"], "title desc")
            self.assertIn("dados fictícios", svg.find("svg:title", NS).text)
            self.assertIn("12 inalteradas", svg.find("svg:desc", NS).text)
            expected = {
                "linhas": "18 linhas",
                "rejeicoes": "3 rejeições",
                "duplicatas": "3 duplicatas",
                "inseridos-primeira": "12 inseridas",
                "inseridos-segunda": "0 inseridas",
                "receita": "Receita fictícia: R$ 1.039,90",
                "inalterados": "12 inalteradas · 12 vendas no banco",
            }
            actual = {node.attrib.get("id"): node.text for node in svg.findall(".//svg:text", NS)}
            for field, value in expected.items():
                self.assertEqual(actual[field], value)
            self.assertEqual(list(Path(directory).iterdir()), [svg_path])


if __name__ == "__main__":
    unittest.main()
