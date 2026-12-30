# Arquitetura e modelo SQL

O pipeline é local, processa um lote de cada vez e persiste uma linha por venda válida. O modelo é propositalmente simples: há **uma única tabela SQL, `vendas`**, sem tabelas independentes de clientes ou produtos, nem chaves estrangeiras. Os campos cliente e produto são textos na própria venda.

## Modelo implementado

```mermaid
erDiagram
    vendas {
        VARCHAR_64 id_venda PK "NOT NULL"
        DATE data_venda "NOT NULL"
        VARCHAR_120 cliente "NOT NULL"
        VARCHAR_120 produto "NOT NULL"
        INTEGER quantidade "NOT NULL"
        BIGINT preco_unitario_centavos "NOT NULL"
        BIGINT valor_total_centavos "NOT NULL"
        VARCHAR_255 arquivo_origem "NOT NULL"
    }
```

O modelo é declarado em [`storage.py`](../src/etl_automacao/storage.py) via SQLAlchemy e a tabela é criada automaticamente em SQLite ou MySQL.

| Restrição SQL | Regra |
| --- | --- |
| `PRIMARY KEY (id_venda)` | Uma linha por identificador |
| `ck_vendas_quantidade` | `quantidade > 0` |
| `ck_vendas_preco` | `preco_unitario_centavos > 0` |
| `ck_vendas_total` | `valor_total_centavos = quantidade * preco_unitario_centavos` |

Todas as colunas são obrigatórias. As larguras de texto representam o esquema SQLAlchemy; no SQLite, o tamanho de VARCHAR não é imposto pelo próprio tipo. O transformador valida os comprimentos, datas no intervalo 1000–9999, quantidades até 10.000 e preços até R$ 999.999.999,99 com duas casas decimais antes da carga. Esses limites adicionais são regras da aplicação, não restrições CHECK do banco.

Os valores monetários são inteiros em centavos. O identificador tem comparação sensível a maiúsculas e acentos: o SQLite usa a comparação binária padrão, e o MySQL declara charset `utf8mb4` e collation `utf8mb4_bin`.

## Responsabilidades do código

| Módulo | Responsabilidade |
| --- | --- |
| [`cli.py`](../src/etl_automacao/cli.py) | Entrada de comandos e configuração de caminhos e banco |
| [`extract.py`](../src/etl_automacao/extract.py) | Descoberta e leitura de CSV, JSON e Excel |
| [`transform.py`](../src/etl_automacao/transform.py) | Normalização, validação e conversão monetária exata |
| [`pipeline.py`](../src/etl_automacao/pipeline.py) | Orquestração, deduplicação e geração de relatórios |
| [`storage.py`](../src/etl_automacao/storage.py) | Definição SQL, upsert e contadores de inserção, atualização e registros inalterados |

A deduplicação de registros normalizados ocorre antes do banco. Conflitos de conteúdo para o mesmo ID no lote interrompem a carga. Quando o lote é válido, a transação SQL compara os campos de negócio e aplica alterações em blocos de até 100 registros; a divergência apenas em `arquivo_origem` não altera uma venda existente.

Após a transação, os relatórios de venda e de produtos refletem o estado acumulado do banco, enquanto as rejeições representam somente a execução atual. As saídas CSV/JSON não são tabelas SQL e não participam da transação de carga. Consulte o [README](../README.md#saídas) para o contrato de saída e [as consultas SQL](../sql/analises.sql) para exemplos de agregação.
