"""Generate the fixed, fully fictional ETL demonstration inputs.

Run from the repository root with:
    python scripts/generate_sample_data.py

Only the three named example files are replaced. No other input is removed.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from openpyxl import Workbook


FIELDS = (
    "id_venda",
    "data_venda",
    "cliente",
    "produto",
    "quantidade",
    "preco_unitario",
)
SEED = 2026
FIXED_DATE = datetime(2026, 1, 1)


def build_examples() -> dict[str, list[dict[str, object]]]:
    """Return 12 unique valid sales, 3 duplicate copies and 3 invalid sales."""
    rng = random.Random(SEED)
    clients = ["Cliente Aurora", "Cliente Horizonte", "Cliente Sol", "Cliente Verde"]
    quantities = [2, 10, 1, 2, 3, 5, 2, 1, 1, 20, 1, 3]
    products = [
        ("Caderno", "18,90"),
        ("Caneta", "2.50"),
        ("Mochila", "149,90"),
        ("Garrafa", "39.90"),
    ]
    valid = []
    for index, quantity in enumerate(quantities):
        product, price = products[index % len(products)]
        sale_date = datetime(2026, 1, 5) + timedelta(days=index)
        valid.append(
            {
                "id_venda": f"V{index + 1:03d}",
                "data_venda": sale_date.strftime("%Y-%m-%d" if index % 2 == 0 else "%d/%m/%Y"),
                "cliente": rng.choice(clients),
                "produto": product,
                "quantidade": quantity,
                "preco_unitario": price,
            }
        )

    invalid_date = dict(valid[0], id_venda="V013", data_venda="31/02/2026")
    invalid_quantity = dict(valid[1], id_venda="V014", quantidade=0)
    invalid_price = dict(valid[2], id_venda="V015", preco_unitario="-5,00")

    return {
        "vendas_01.csv": [*valid[0:4], dict(valid[4]), invalid_date],
        "vendas_02.json": [*valid[4:8], dict(valid[8]), invalid_quantity],
        "vendas_03.xlsx": [*valid[8:12], dict(valid[0]), invalid_price],
    }


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, delimiter=";", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_xlsx(path: Path, rows: list[dict[str, object]]) -> None:
    """Write data plus stable workbook metadata and ZIP timestamps."""
    workbook = Workbook()
    workbook.properties.creator = "ETL - dados fictícios"
    workbook.properties.lastModifiedBy = "ETL - dados fictícios"
    workbook.properties.created = FIXED_DATE
    workbook.properties.modified = FIXED_DATE
    sheet = workbook.active
    sheet.title = "Vendas"
    sheet.append(FIELDS)
    for row in rows:
        sheet.append([row[field] for field in FIELDS])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column, width in {"A": 15, "B": 18, "C": 24, "D": 18, "E": 16, "F": 20}.items():
        sheet.column_dimensions[column].width = width

    content = io.BytesIO()
    workbook.save(content)
    workbook.close()
    content.seek(0)
    with ZipFile(content, "r") as source, ZipFile(path, "w", compression=ZIP_DEFLATED) as target:
        for name in sorted(source.namelist()):
            member = source.read(name)
            if name == "docProps/core.xml":
                # Some openpyxl versions update the modified timestamp on save.
                text = member.decode("utf-8")
                text = re.sub(
                    r"(<dcterms:(?:created|modified)\b[^>]*>)[^<]+",
                    r"\g<1>2026-01-01T00:00:00Z",
                    text,
                )
                member = text.encode("utf-8")
            metadata = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            metadata.compress_type = ZIP_DEFLATED
            metadata.create_system = 0
            metadata.external_attr = 0o600 << 16
            target.writestr(metadata, member)


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera CSV, JSON e Excel com vendas 100% fictícias.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "raw",
        help="Pasta dos três arquivos de exemplo (padrão: data/raw do projeto).",
    )
    destination = parser.parse_args().output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    examples = build_examples()
    write_csv(destination / "vendas_01.csv", examples["vendas_01.csv"])
    write_json(destination / "vendas_02.json", examples["vendas_02.json"])
    write_xlsx(destination / "vendas_03.xlsx", examples["vendas_03.xlsx"])
    print(f"Exemplos fictícios gerados em: {destination}")
    print("18 linhas: 12 vendas únicas válidas, 3 duplicatas e 3 registros inválidos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
