"""Leitura dos formatos de entrada preservando identificadores e decimais."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pandas as pd

SUPPORTED = {'.csv', '.json', '.xlsx'}


def discover_files(input_path: str | Path) -> list[Path]:
    path = Path(input_path)
    if not path.exists():
        raise FileNotFoundError(f'Entrada nao encontrada: {path}')
    files = [path] if path.is_file() else [p for p in path.iterdir() if p.is_file()]
    files = sorted((p for p in files if p.suffix.lower() in SUPPORTED), key=lambda p: p.name.casefold())
    if not files:
        raise ValueError('Nenhum arquivo CSV, JSON ou XLSX encontrado na entrada.')
    return files


def _invalid_json_number(value: str) -> None:
    raise ValueError(f'Numero JSON nao finito: {value}')


def _json_object(pairs: list[tuple]) -> dict:
    record = {}
    for key, value in pairs:
        if key in record:
            raise ValueError(f'Chave JSON duplicada: {key}')
        record[key] = value
    return record


def _restore_header(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        raise ValueError('Arquivo vazio ou sem cabecalho.')
    headers = frame.iloc[0].tolist()
    result = frame.iloc[1:].reset_index(drop=True).copy()
    result.columns = headers
    return result


def read_frame(path: Path) -> pd.DataFrame:
    try:
        if path.suffix.lower() == '.csv':
            return _restore_header(pd.read_csv(path, sep=None, engine='python', dtype=str,
                               header=None, keep_default_na=False, encoding='utf-8-sig'))
        if path.suffix.lower() == '.xlsx':
            return _restore_header(pd.read_excel(path, sheet_name=0, engine='openpyxl',
                                                  header=None, dtype=object))
        with path.open(encoding='utf-8-sig') as stream:
            records = json.load(stream, parse_float=Decimal, parse_constant=_invalid_json_number,
                                object_pairs_hook=_json_object)
        if not isinstance(records, list) or not records or not all(isinstance(row, dict) for row in records):
            raise ValueError('JSON deve conter um array nao vazio de objetos de venda.')
        # Missing IDs can otherwise make pandas cast an integer column to float,
        # rounding large identifiers before validation. Retain JSON scalar types.
        return pd.DataFrame(records, dtype=object)
    except (ValueError, OSError, ImportError) as error:
        raise ValueError(f'Falha ao ler {path.name}: {error}') from error
