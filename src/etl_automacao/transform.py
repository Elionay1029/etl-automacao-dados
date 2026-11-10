"""Normalização e validação das linhas de vendas, sem efeitos externos.

Valores financeiros são calculados com ``Decimal`` e retornados em centavos
inteiros, evitando diferenças de ponto flutuante entre SQLite e MySQL.
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
import math
from numbers import Integral, Real
import re
import unicodedata
from typing import Any

import pandas as pd


REQUIRED_COLUMNS = (
    "id_venda",
    "data_venda",
    "cliente",
    "produto",
    "quantidade",
    "preco_unitario",
)
_MAX_PRICE = Decimal("999999999.99")
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_BR_DATE = re.compile(r"[0-9]{2}/[0-9]{2}/[0-9]{4}")
_STANDARD_PRICE = re.compile(r"[0-9]+(?:\.[0-9]{1,2})?")
_BR_PRICE = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+),[0-9]{1,2}")


def _missing(value: Any) -> bool:
    if value is None or value is pd.NA or value is pd.NaT:
        return True
    try:
        missing = pd.isna(value)
        return bool(missing) if getattr(missing, "ndim", 0) == 0 else False
    except (TypeError, ValueError, InvalidOperation):
        return False


def _header(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Os cabeçalhos devem ser textos.")
    decomposed = unicodedata.normalize("NFKD", value.strip().lower())
    unaccented = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", "_", unaccented)


def _text(value: Any, *, limit: int) -> str:
    if _missing(value) or not isinstance(value, str):
        raise ValueError("informe um texto não vazio")
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("informe um texto não vazio")
    if len(normalized) > limit:
        raise ValueError(f"o limite é de {limit} caracteres")
    if _CONTROL_CHARACTERS.search(normalized):
        raise ValueError("contém caracteres de controle inválidos")
    return normalized


def _identifier(value: Any) -> str:
    if _missing(value) or isinstance(value, bool):
        raise ValueError("informe um identificador não vazio")
    if isinstance(value, str):
        return _text(value, limit=64)
    if isinstance(value, Integral):
        return _text(str(int(value)), limit=64)
    if isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise ValueError("identificadores numéricos devem ser inteiros finitos")
        if value.adjusted() >= 64:
            raise ValueError("o limite é de 64 caracteres")
        return _text(format(value, "f").split(".")[0], limit=64)
    if isinstance(value, Real):
        number = float(value)
        if not math.isfinite(number) or not number.is_integer():
            raise ValueError("identificadores numéricos devem ser inteiros finitos")
        if abs(number) > 2**53 - 1:
            raise ValueError("identificador numérico excede a precisão segura; use texto")
        return _text(str(int(number)), limit=64)
    raise ValueError("identificador deve ser texto ou número inteiro")


def _sale_date(value: Any) -> date:
    if _missing(value) or isinstance(value, bool):
        raise ValueError("informe uma data válida")
    if isinstance(value, datetime):
        if value.tzinfo is not None or value.time() != time.min or getattr(value, "nanosecond", 0):
            raise ValueError("datas de planilha devem estar sem horário e sem fuso")
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    elif isinstance(value, str):
        value = value.strip()
        if _ISO_DATE.fullmatch(value):
            pattern = "%Y-%m-%d"
        elif _BR_DATE.fullmatch(value):
            pattern = "%d/%m/%Y"
        else:
            raise ValueError("use AAAA-MM-DD ou DD/MM/AAAA")
        try:
            parsed = datetime.strptime(value, pattern).date()
        except ValueError as exc:
            raise ValueError("data inexistente no calendário") from exc
    else:
        raise ValueError("use AAAA-MM-DD ou DD/MM/AAAA")
    if parsed.year < 1000:
        raise ValueError("o ano deve estar entre 1000 e 9999 para compatibilidade com MySQL")
    return parsed


def _quantity(value: Any) -> int:
    if _missing(value) or isinstance(value, bool):
        raise ValueError("informe um inteiro de 1 a 10000")
    if isinstance(value, str):
        value = value.strip()
        if not re.fullmatch(r"[+-]?[0-9]+", value):
            raise ValueError("informe um inteiro de 1 a 10000")
        number = int(value)
    elif isinstance(value, Integral):
        number = int(value)
    elif isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise ValueError("quantidades fracionadas ou não finitas são inválidas")
        if not 1 <= value <= 10000:
            raise ValueError("o valor deve estar entre 1 e 10000")
        number = int(value)
    elif isinstance(value, Real):
        value = float(value)
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError("quantidades fracionadas ou não finitas são inválidas")
        number = int(value)
    else:
        raise ValueError("informe um inteiro de 1 a 10000")
    if not 1 <= number <= 10000:
        raise ValueError("o valor deve estar entre 1 e 10000")
    return number


def _price_cents(value: Any) -> int:
    if _missing(value) or isinstance(value, bool):
        raise ValueError("informe um valor monetário positivo")
    if isinstance(value, str):
        raw = value.strip()
        if raw.startswith("R$"):
            raw = raw[2:].strip()
        if _BR_PRICE.fullmatch(raw):
            raw = raw.replace(".", "").replace(",", ".")
        elif not _STANDARD_PRICE.fullmatch(raw):
            raise ValueError("use 1234.56 ou 1.234,56, com no máximo duas casas decimais")
        number = Decimal(raw)
    elif isinstance(value, Decimal):
        number = value
    elif isinstance(value, Integral):
        number = Decimal(int(value))
    elif isinstance(value, Real):
        number = Decimal(str(value))
    else:
        raise ValueError("informe um valor monetário válido")
    if not number.is_finite() or number <= 0:
        raise ValueError("o valor deve ser positivo e finito")
    if number > _MAX_PRICE:
        raise ValueError("o limite é de 999999999.99")
    if number.as_tuple().exponent < -2:
        raise ValueError("use no máximo duas casas decimais; não há arredondamento implícito")
    return int(number * 100)


def _diagnostic_id(value: Any) -> str:
    if _missing(value):
        return ""
    return " ".join(str(value).split())[:64]


def transform_frame(frame: pd.DataFrame, source: str) -> tuple[list[dict], list[dict]]:
    """Retorne vendas válidas e rejeições, preservando a ordem das linhas.

    Cabeçalhos com espaços, letras maiúsculas e acentos são normalizados.
    Colunas extras são ignoradas; cabeçalhos conflitantes e colunas obrigatórias
    ausentes interrompem o lote com ``ValueError``. Falhas de dados rejeitam
    somente a linha correspondente. ``linha`` começa em 2 e identifica a
    posição lógica do registro considerando uma linha de cabeçalho, inclusive
    para a entrada JSON. Duplicidade de IDs é responsabilidade do pipeline.
    """
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("A entrada deve ser um DataFrame do pandas.")
    if not isinstance(source, str) or not source.strip() or len(source) > 255:
        raise ValueError("O arquivo de origem deve ser um texto de 1 a 255 caracteres.")
    if _CONTROL_CHARACTERS.search(source):
        raise ValueError("O arquivo de origem contém caracteres inválidos.")

    headers = [_header(column) for column in frame.columns]
    if len(headers) != len(set(headers)):
        raise ValueError("Há cabeçalhos duplicados ou conflitantes após a normalização.")
    missing = sorted(set(REQUIRED_COLUMNS) - set(headers))
    if missing:
        raise ValueError("Colunas obrigatórias ausentes: " + ", ".join(missing))

    normalized = frame.copy(deep=False)
    normalized.columns = headers
    accepted: list[dict] = []
    rejected: list[dict] = []
    parsers = {
        "id_venda": _identifier,
        "data_venda": _sale_date,
        "cliente": lambda value: _text(value, limit=120),
        "produto": lambda value: _text(value, limit=120),
        "quantidade": _quantity,
        "preco_unitario": _price_cents,
    }
    for line_number, values in enumerate(
        normalized.loc[:, list(REQUIRED_COLUMNS)].itertuples(index=False, name=None), start=2
    ):
        raw = dict(zip(REQUIRED_COLUMNS, values))
        parsed: dict[str, Any] = {}
        reasons = []
        for field, parse in parsers.items():
            try:
                parsed[field] = parse(raw[field])
            except (ValueError, InvalidOperation, OverflowError) as exc:
                reasons.append(f"{field}: {exc}")
        if reasons:
            rejected.append({
                "arquivo": source,
                "linha": line_number,
                "id_venda": _diagnostic_id(raw["id_venda"]),
                "motivo": "; ".join(reasons),
            })
            continue
        accepted.append({
            "id_venda": parsed["id_venda"],
            "data_venda": parsed["data_venda"],
            "cliente": parsed["cliente"],
            "produto": parsed["produto"],
            "quantidade": parsed["quantidade"],
            "preco_unitario_centavos": parsed["preco_unitario"],
            "valor_total_centavos": parsed["preco_unitario"] * parsed["quantidade"],
            "arquivo_origem": source,
        })
    return accepted, rejected
