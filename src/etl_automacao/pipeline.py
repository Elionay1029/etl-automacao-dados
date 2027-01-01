"""Orquestracao da extracao, validacao, deduplicacao, carga e relatorios."""
from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from sqlalchemy.engine import URL

from .extract import discover_files, read_frame
from .storage import load_records, payload
from .transform import transform_frame

REJECT_FIELDS = ['arquivo', 'linha', 'id_venda', 'motivo']
EXPORT_FIELDS = ['id_venda', 'data_venda', 'cliente', 'produto', 'quantidade',
                 'preco_unitario', 'valor_total', 'arquivo_origem']


def money(cents: int) -> str:
    return f'{cents // 100}.{cents % 100:02d}'


def write_csv(path: Path, fields: list[str], records: list[dict]) -> None:
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(records)
    os.replace(temporary, path)


def write_json(path: Path, content: dict) -> None:
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(content, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, path)


def _prepare_batch(files: list[Path]) -> tuple:
    """Apply the same extraction, validation and deduplication to load and audit."""
    valid, rejected = [], []
    extracted = 0
    sources = []
    for path in files:
        frame = read_frame(path)
        records, errors = transform_frame(frame, path.name)
        extracted += len(frame)
        valid.extend(records)
        rejected.extend(errors)
        sources.append({
            "arquivo": path.name, "linhas_extraidas": len(frame),
            "linhas_validas": len(records), "linhas_rejeitadas": len(errors),
        })
    unique: dict[str, dict] = {}
    duplicates = 0
    for record in valid:
        identifier = record['id_venda']
        old = unique.get(identifier)
        if old is not None:
            if payload(old) != payload(record):
                raise ValueError(f'Conflito no lote: id_venda {identifier!r} possui conteudos diferentes. Banco preservado.')
            duplicates += 1
        else:
            unique[identifier] = record
    return extracted, valid, rejected, unique, duplicates, sources


def audit_batch(input_path: str | Path) -> dict:
    """Preview input quality using the production rules; no database or report writes."""
    files = discover_files(input_path)
    extracted, valid, rejected, unique, duplicates, sources = _prepare_batch(files)
    return {
        'status': 'auditoria_concluida' if unique else 'auditoria_sem_registros_validos',
        'arquivos_processados': len(files),
        'fontes': sources,
        'linhas_extraidas': extracted,
        'linhas_validas': len(valid),
        'linhas_rejeitadas': len(rejected),
        'duplicatas_removidas': duplicates,
        'vendas_unicas_no_lote': len(unique),
        'receita_lote_centavos': sum(row['valor_total_centavos'] for row in unique.values()),
        'quantidade_lote': sum(row['quantidade'] for row in unique.values()),
    }


def run_pipeline(input_path: str | Path, output_dir: str | Path,
                 database_url: str | URL = 'sqlite:///data/warehouse.db') -> dict:
    started = perf_counter()
    start_time = datetime.now(timezone.utc).isoformat()
    files = discover_files(input_path)
    destination = Path(output_dir)
    # Report files must not overwrite raw input, even with custom filenames.
    if destination.resolve() == (Path(input_path) if Path(input_path).is_dir() else Path(input_path).parent).resolve():
        raise ValueError('Use uma pasta de saida diferente da pasta dos dados de entrada.')
    extracted, valid, rejected, unique, duplicates, _ = _prepare_batch(files)
    destination.mkdir(parents=True, exist_ok=True)
    if not unique:
        write_csv(destination / 'rejeitados.csv', REJECT_FIELDS, rejected)
        write_json(destination / 'resumo_execucao.json', {
            'status': 'sem_registros_validos', 'arquivos_processados': len(files),
            'linhas_extraidas': extracted, 'linhas_validas': 0,
            'linhas_rejeitadas': len(rejected), 'duplicatas_removidas': 0,
        })
        raise ValueError('Nenhuma venda valida; consulte rejeitados.csv. Banco preservado.')
    warehouse, counts = load_records(list(unique.values()), database_url)
    exports, grouped = [], defaultdict(lambda: {'quantidade': 0, 'receita_centavos': 0, 'vendas': 0})
    for record in warehouse:
        exports.append({key: value for key, value in record.items() if key in EXPORT_FIELDS} | {
            'data_venda': record['data_venda'].isoformat(),
            'preco_unitario': money(record['preco_unitario_centavos']),
            'valor_total': money(record['valor_total_centavos']),
        })
        product = grouped[record['produto']]
        product['quantidade'] += record['quantidade']
        product['receita_centavos'] += record['valor_total_centavos']
        product['vendas'] += 1
    product_report = [{'produto': name, 'quantidade': values['quantidade'],
                       'vendas': values['vendas'], 'receita_total': money(values['receita_centavos'])}
                      for name, values in sorted(grouped.items())]
    summary = {
        'status': 'concluido_com_rejeicoes' if rejected else 'concluido',
        'execucao_id': str(uuid4()), 'iniciada_em_utc': start_time,
        'concluida_em_utc': datetime.now(timezone.utc).isoformat(),
        'duracao_segundos': round(perf_counter() - started, 4),
        'arquivos_processados': len(files), 'fontes': [path.name for path in files],
        'linhas_extraidas': extracted, 'linhas_validas': len(valid),
        'linhas_rejeitadas': len(rejected), 'duplicatas_removidas': duplicates,
        **counts, 'total_no_banco': len(warehouse),
        'receita_total_centavos': sum(record['valor_total_centavos'] for record in warehouse),
        'quantidade_total': sum(record['quantidade'] for record in warehouse),
    }
    write_csv(destination / 'vendas_tratadas.csv', EXPORT_FIELDS, exports)
    write_csv(destination / 'relatorio_por_produto.csv', ['produto', 'quantidade', 'vendas', 'receita_total'], product_report)
    write_csv(destination / 'rejeitados.csv', REJECT_FIELDS, rejected)
    write_json(destination / 'resumo_execucao.json', summary)
    return summary
