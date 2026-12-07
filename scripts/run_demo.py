"""Run the synthetic showcase twice without touching an existing database."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def demo(workdir: Path) -> None:
    database = workdir / "demo.db"
    output = workdir / "processed"
    command = [
        sys.executable, "-m", "etl_automacao", "--input", str(ROOT / "data" / "raw"),
        "--output", str(output), "--database-url", f"sqlite:///{database.as_posix()}",
    ]
    results = [
        json.loads(subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8").stdout)
        for _ in range(2)
    ]
    first, second = results
    if first["inseridos"] != 12 or second["inseridos"] != 0 or second["inalterados"] != 12:
        raise RuntimeError("A carga de demonstração não preservou as 12 vendas sem duplicar.")
    if first["receita_total_centavos"] != 103990 or second["receita_total_centavos"] != 103990:
        raise RuntimeError("A receita calculada não corresponde aos dados fictícios de demonstração.")
    print("DEMONSTRAÇÃO ETL · DADOS FICTÍCIOS")
    print(f"Entradas: {first['arquivos_processados']} arquivos | {first['linhas_extraidas']} linhas")
    print(f"Qualidade: {first['linhas_rejeitadas']} rejeições | {first['duplicatas_removidas']} duplicatas descartadas")
    print(f"Primeira carga: {first['inseridos']} vendas inseridas")
    print(f"Segunda carga: {second['inseridos']} inseridas | {second['inalterados']} inalteradas")
    cents = second["receita_total_centavos"]
    reais = f"{cents // 100:,}".replace(",", ".")
    print(f"Receita fictícia: R$ {reais},{cents % 100:02d}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="etl-vendas-demo-") as directory:
        demo(Path(directory))
