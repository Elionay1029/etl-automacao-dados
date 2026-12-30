"""Run the synthetic showcase twice without touching an existing database."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def format_reais(cents: int) -> str:
    reais = f"{cents // 100:,}".replace(",", ".")
    return f"R$ {reais},{cents % 100:02d}"


def render_demo_svg(first: dict[str, int], second: dict[str, int]) -> str:
    """Render a self-contained card from the two actual demo summaries."""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="840" height="348" viewBox="0 0 840 348" role="img" aria-labelledby="title desc">
  <title id="title">ETL de vendas — demonstração com dados fictícios</title>
  <desc id="desc">{first['arquivos_processados']} arquivos, {first['linhas_extraidas']} linhas, {first['linhas_rejeitadas']} rejeições e {first['duplicatas_removidas']} duplicatas. Primeira carga: {first['inseridos']} inseridas. Segunda carga: {second['inseridos']} inseridas, {second['inalterados']} inalteradas. Receita fictícia {format_reais(second['receita_total_centavos'])}.</desc>
  <rect width="840" height="348" rx="24" fill="#0b1626"/>
  <g font-family="system-ui, sans-serif">
    <text x="36" y="38" fill="#9be9d8" font-size="14" font-weight="700" letter-spacing="1.2">DEMONSTRAÇÃO / DADOS FICTÍCIOS</text>
    <text x="36" y="76" fill="#f1f5f9" font-size="29" font-weight="750">Da entrada ao banco SQL</text>
    <text x="36" y="104" fill="#b9c8d8" font-size="15">Resultados de duas execuções reais do pipeline sobre a massa de exemplo.</text>
    <g fill="#14263c" stroke="#2b4965">
      <rect x="36" y="126" width="246" height="81" rx="12"/>
      <rect x="297" y="126" width="246" height="81" rx="12"/>
      <rect x="558" y="126" width="246" height="81" rx="12"/>
      <rect x="36" y="222" width="374" height="90" rx="12"/>
      <rect x="425" y="222" width="379" height="90" rx="12"/>
    </g>
    <g fill="#b9c8d8" font-size="14">
      <text x="54" y="150">Entrada · {first['arquivos_processados']} arquivos</text>
      <text x="315" y="150">Registros rejeitados</text>
      <text x="576" y="150">Duplicatas descartadas</text>
      <text x="54" y="246">Primeira carga</text>
      <text x="443" y="246">Segunda carga</text>
    </g>
    <g font-size="26" font-weight="700">
      <text id="linhas" x="54" y="184" fill="#f1f5f9">{first['linhas_extraidas']} linhas</text>
      <text id="rejeicoes" x="315" y="184" fill="#fdbf80">{first['linhas_rejeitadas']} rejeições</text>
      <text id="duplicatas" x="576" y="184" fill="#c4b5fd">{first['duplicatas_removidas']} duplicatas</text>
      <text id="inseridos-primeira" x="54" y="280" fill="#9be9d8">{first['inseridos']} inseridas</text>
      <text id="inseridos-segunda" x="443" y="280" fill="#9be9d8">{second['inseridos']} inseridas</text>
    </g>
    <text id="receita" x="54" y="298" fill="#b9c8d8" font-size="14">Receita fictícia: {format_reais(first['receita_total_centavos'])}</text>
    <text id="inalterados" x="443" y="298" fill="#b9c8d8" font-size="14">{second['inalterados']} inalteradas · {second['total_no_banco']} vendas no banco</text>
    <text x="36" y="333" fill="#9be9d8" font-size="13">Demonstração local / SQLite · sem dados de clientes reais</text>
  </g>
</svg>
'''


def demo(workdir: Path) -> tuple[dict[str, int], dict[str, int]]:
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
    if (
        first["inseridos"] != 12 or first["total_no_banco"] != 12
        or second["inseridos"] != 0 or second["atualizados"] != 0
        or second["inalterados"] != 12 or second["total_no_banco"] != 12
    ):
        raise RuntimeError("A carga de demonstração não preservou as 12 vendas sem duplicar.")
    if first["receita_total_centavos"] != 103990 or second["receita_total_centavos"] != 103990:
        raise RuntimeError("A receita calculada não corresponde aos dados fictícios de demonstração.")
    print("DEMONSTRAÇÃO ETL · DADOS FICTÍCIOS")
    print(f"Entradas: {first['arquivos_processados']} arquivos | {first['linhas_extraidas']} linhas")
    print(f"Qualidade: {first['linhas_rejeitadas']} rejeições | {first['duplicatas_removidas']} duplicatas descartadas")
    print(f"Primeira carga: {first['inseridos']} vendas inseridas")
    print(f"Segunda carga: {second['inseridos']} inseridas | {second['inalterados']} inalteradas")
    print(f"Receita fictícia: {format_reais(second['receita_total_centavos'])}")
    return first, second


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Executar demonstração ETL de dados fictícios.")
    parser.add_argument("--svg", type=Path, help="Gerar cartão SVG neste caminho (opcional).")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="etl-vendas-demo-") as directory:
        first, second = demo(Path(directory))
    if args.svg is not None:
        args.svg.write_text(render_demo_svg(first, second), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
