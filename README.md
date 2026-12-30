# ETL e Automação de Dados

![Fluxo de extração, validação, carga SQL e relatórios](docs/pipeline.svg)

Pipeline ETL de vendas que reúne arquivos CSV, JSON e Excel, valida os registros e mantém uma base SQL sem duplicar vendas em novas execuções. Gera uma tabela tratada, um relatório por produto e arquivos para acompanhar rejeições e resultados da carga.

Projeto pessoal de portfólio criado em **2026**. Os dados de exemplo são **100% fictícios**, produzidos pelo gerador incluído neste repositório. Não representam clientes, empresas, operações ou resultados profissionais reais.

**Python · pandas · SQLAlchemy · SQLite / MySQL · Docker**

[Rodar a demo](#demonstração-rápida) · [Regras de dados](#entradas-e-regras) · [MySQL](#usar-mysql-com-docker) · [Testes](#executar-os-testes)

## Demonstração rápida

Com Python 3.11+ instalado, clone o repositório e rode a demonstração. Ela cria um banco SQLite e relatórios em uma pasta temporária, executa a carga duas vezes, valida os resultados e apaga somente a pasta temporária dela.

**Windows (PowerShell)**

```powershell
git clone https://github.com/Elionay1029/etl-automacao-dados.git
cd etl-automacao-dados
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe scripts/run_demo.py
```

**Linux/macOS**

```bash
git clone https://github.com/Elionay1029/etl-automacao-dados.git
cd etl-automacao-dados
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python scripts/run_demo.py
```

```text
DEMONSTRAÇÃO ETL · DADOS FICTÍCIOS
Entradas: 3 arquivos | 18 linhas
Qualidade: 3 rejeições | 3 duplicatas descartadas
Primeira carga: 12 vendas inseridas
Segunda carga: 0 inseridas | 12 inalteradas
Receita fictícia: R$ 1.039,90
```

![Cartão da demonstração: 18 linhas, 3 rejeições, 3 duplicatas, 12 inserções na primeira carga e nenhuma na segunda](docs/resultado-demo.svg)

O cartão acima é produzido diretamente pelas duas execuções do pipeline, sem depender de biblioteca gráfica. Para regenerá-lo, execute, em um ambiente com o pacote instalado:

```bash
python scripts/run_demo.py --svg docs/resultado-demo.svg
```

O caminho indicado é sobrescrito somente quando a opção `--svg` é informada. Um teste automatizado compara uma nova execução com a imagem publicada, detectando divergências.

Para manter o banco e abrir os CSVs gerados, siga a [execução local com SQLite](#começar-no-windows-com-sqlite). Veja também o [resumo JSON da demonstração](docs/resultado-demo.json).

## O que o projeto demonstra

- Extração de CSV, JSON em formato de lista de objetos e da primeira aba de arquivos `.xlsx`.
- Tratamento com Python e pandas, com validação de datas, campos obrigatórios, quantidades e preços.
- Cálculo financeiro com `Decimal` e armazenamento de valores monetários em centavos inteiros.
- Remoção de duplicatas entre formatos e identificação de registros conflitantes.
- Carga com SQLAlchemy em SQLite ou MySQL, usando transação e upsert.
- Execução por linha de comando, relatórios CSV e resumo JSON.

```text
CSV / JSON / XLSX
        |
        v
Extração -> Normalização -> Validação -> Deduplicação
                                |             |
                         rejeitados.csv       v
                                      SQLite / MySQL
                                             |
                                             v
                                Dados tratados e relatórios
```

## Arquitetura e modelo de dados

A persistência usa uma única tabela `vendas`, compartilhada por SQLite e MySQL. Veja o [diagrama SQL, restrições e responsabilidades de cada módulo](docs/arquitetura.md), fiel ao esquema que o código cria, e as [consultas de análise](sql/analises.sql).

## Começar no Windows com SQLite

Requisitos: **Python 3.11 ou superior** e um terminal PowerShell. SQLite já faz parte da biblioteca padrão do Python; Docker e MySQL são opcionais nesta primeira execução.

1. Baixe este repositório em **Code > Download ZIP** e extraia a pasta, ou faça um clone com Git.
2. Abra o PowerShell na pasta que contém `pyproject.toml`.
3. Crie e ative um ambiente virtual:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

4. Execute o pipeline com os dados incluídos:

```powershell
python -m etl_automacao --input data/raw --output data/processed
```

O banco padrão é `data/warehouse.db`, com URL `sqlite:///data/warehouse.db`. Os arquivos de saída ficam em `data/processed`.

Se o PowerShell bloquear a ativação do ambiente virtual, use seu interpretador diretamente:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m etl_automacao --input data/raw --output data/processed
```

Não é necessário mudar a política de execução do Windows para seguir esse caminho.

## Auditoria de qualidade antes da carga

Em um ambiente com o pacote instalado:

~~~bash
python -m etl_automacao --input data/raw --audit-only
~~~

O modo auditoria lê os mesmos CSV, JSON e XLSX e aplica as mesmas regras de validação e deduplicação da carga normal. Retorna JSON apenas no terminal, com contagens por arquivo e totais de linhas válidas, rejeições, duplicatas, vendas únicas e receita do lote em centavos. A massa fictícia incluída deve produzir 18 linhas extraídas, 15 válidas, 3 rejeitadas, 3 duplicatas, 12 vendas únicas e receita de 103990 centavos. Esses totais são do lote de entrada, não do banco acumulado: não antecipam inserções ou atualizações.

Nenhum banco é configurado ou conectado e nenhum relatório é criado ou sobrescrito; `--output` e `--database-url` são ignorados nesse modo. A auditoria sem registros válidos retorna `auditoria_sem_registros_validos` para permitir diagnóstico; erros de leitura, esquema ou IDs conflitantes interrompem o comando com código 2, como na carga normal. Utilize o modo normal somente após conferir o resultado.

## Entradas e regras

O diretório de entrada pode conter mais de um arquivo e formato. Cada arquivo deve ter estes campos:

| Campo | Exemplo | Regra principal |
| --- | --- | --- |
| `id_venda` | `V001` | Identificador obrigatório da venda |
| `data_venda` | `2026-01-05` ou `05/01/2026` | Data real em um dos dois formatos indicados |
| `cliente` | `Cliente Aurora` | Texto obrigatório |
| `produto` | `Caderno` | Texto obrigatório |
| `quantidade` | `2` | Inteiro entre 1 e 10.000 |
| `preco_unitario` | `18,90` ou `18.90` | Positivo, até 999.999.999,99, com até duas casas decimais |

CSV aceita separador vírgula ou ponto e vírgula. O JSON de exemplo é uma lista de objetos, com as mesmas chaves da tabela. Para Excel, a leitura usa a primeira aba. Preços em texto no JSON e Excel preservam sua representação decimal original.

Cabeçalhos duplicados ou que se tornem iguais após a normalização são rejeitados. Objetos JSON com chaves duplicadas também interrompem o lote. Identificadores inteiros no JSON são preservados exatamente, mesmo se outro registro tiver ID ausente ou nulo; apenas as linhas inválidas são rejeitadas. Para IDs com zeros à esquerda, use texto. As datas devem estar entre os anos 1000 e 9999, intervalo compartilhado pelos bancos suportados. IDs são sensíveis a maiúsculas e acentos nos dois bancos.

IDs repetidos com o mesmo conteúdo normalizado são reduzidos a uma única venda no lote. Se o mesmo ID tiver conteúdos diferentes no mesmo lote, a execução é interrompida antes da gravação no banco: a origem precisa ser corrigida, sem escolher silenciosamente uma versão.

Na execução seguinte, um ID já existente é atualizado por upsert. Reprocessar a mesma entrada mantém uma única linha por venda. Os valores monetários são calculados com `Decimal` e persistidos em **centavos inteiros**, para evitar diferenças de ponto flutuante entre SQLite e MySQL.

## Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `vendas_tratadas.csv` | Vendas do estado acumulado do banco, após a carga |
| `relatorio_por_produto.csv` | Agregação por produto do estado acumulado do banco |
| `rejeitados.csv` | Registros inválidos do lote atual e seus motivos |
| `resumo_execucao.json` | Contadores do lote e total de vendas no banco |

As linhas válidas do resumo são contadas **antes** da deduplicação. Duplicatas removidas têm um contador separado. Rejeições se referem à execução atual; os relatórios de vendas incluem as cargas anteriores que continuam no banco.

## Conferir a demonstração

O conjunto incluído tem 18 linhas distribuídas em três arquivos: 12 vendas válidas únicas, 3 repetições entre formatos e 3 linhas inválidas. Os erros foram inseridos de propósito: data inexistente, quantidade zero e preço negativo.

Em um **banco novo**, a expectativa calculada para esses dados é:

| Produto | Quantidade | Receita |
| --- | ---: | ---: |
| Caderno | 6 | R$ 113,40 |
| Caneta | 35 | R$ 87,50 |
| Garrafa | 6 | R$ 239,40 |
| Mochila | 4 | R$ 599,60 |
| **Total** | **51** | **R$ 1.039,90** |

São 15 linhas válidas antes da deduplicação, 3 duplicatas removidas e 3 rejeições. Uma segunda execução com os mesmos arquivos deve manter **12 vendas** no banco. Esses valores descrevem a massa fictícia de demonstração; não são indicadores de uma operação real.

Para experimentar sem misturar os resultados com outra base existente, selecione um arquivo SQLite diferente:

```powershell
python -m etl_automacao --input data/raw --output data/processed --database-url sqlite:///data/demo.db
```

Também é possível definir `DATABASE_URL` no ambiente. Evite compartilhar capturas de tela ou comandos que mostrem uma URL com senha.

## Usar MySQL com Docker

Instale e inicie o Docker Desktop com suporte a contêineres Linux. O Compose usa MySQL **8.4**, armazenamento persistente e uma execução separada para o ETL.

Na raiz do repositório:

```powershell
Copy-Item .env.example .env
```

Abra `.env` e configure as senhas locais conforme os campos do exemplo. Não publique esse arquivo. Depois execute:

```powershell
docker compose up -d --wait mysql
docker compose run --rm etl
```

O serviço `etl` recebe a configuração MySQL pelo Compose e executa a mesma carga. A inicialização do banco precisa terminar antes da conexão; `--wait` aguarda o estado de saúde definido no Compose.

```powershell
docker compose down
```

Esse comando encerra os serviços e preserva o volume do banco. Alterar as variáveis de inicialização em `.env` não troca as credenciais de um banco que já foi criado.

## Gerar novamente os exemplos

```powershell
python scripts/generate_sample_data.py
```

O gerador usa uma semente fixa e datas fixas de janeiro de 2026. Ele recria somente `vendas_01.csv`, `vendas_02.json` e `vendas_03.xlsx` em `data/raw`, preservando outros arquivos da pasta.

## Executar os testes

```powershell
python -m unittest discover -s tests -v
```

O comando é a forma de verificar o projeto no ambiente local. Consulte o resultado da execução e os checks do GitHub para o estado atual da validação.

As versões usadas na validação local com Python 3.12 estão registradas em `requirements-tested-py312.txt`. O resultado real da demonstração está em [`docs/resultado-demo.json`](docs/resultado-demo.json). As consultas em [`sql/analises.sql`](sql/analises.sql) funcionam nos dois bancos.

O workflow `.github/workflows/ci.yml` verifica Python 3.11/3.12 com SQLite e inclui uma integração com MySQL 8.4 em um serviço descartável. O teste MySQL local só roda ao definir `TEST_MYSQL_URL` para um schema dedicado cujo nome começa com `etl_test_`; ele remove as tabelas de teste desse schema.

## Agendamento opcional

No Windows, o script abaixo mostra como cadastrar uma execução diária no Agendador de Tarefas. Primeiro confira a simulação:

```powershell
.\scripts\register_windows_task.ps1 -Time '09:00' -WhatIf
```

Para registrar, execute o mesmo comando sem `-WhatIf`. A tarefa usa o Python da `.venv`, a conta atual e SQLite por padrão. Não substitui uma tarefa existente e ignora novas instâncias enquanto uma execução estiver ativa. O computador precisa estar ligado, com a conta disponível. O script não é executado automaticamente ao instalar o projeto.

Em Linux, uma entrada de cron pode usar o interpretador do ambiente virtual e o diretório do projeto:

```cron
0 9 * * * cd /caminho/etl-automacao-dados && .venv/bin/python -m etl_automacao --input data/raw --output data/processed >> etl.log 2>&1
```

## Estrutura

```text
data/raw/                       Entradas fictícias da demonstração
data/processed/                 Saídas geradas pelo pipeline
docs/                            Ilustração do pipeline, resultado e descrição para currículo
scripts/run_demo.py               Demo isolada que verifica duas cargas
scripts/generate_sample_data.py  Gerador reproduzível dos exemplos
src/etl_automacao/               Pacote e linha de comando
tests/                          Testes com unittest
compose.yaml                    Execução com MySQL 8.4 e ETL
.env.example                    Modelo das configurações locais
pyproject.toml                  Instalação e dependências do pacote
```

## Escopo

O projeto trabalha com arquivos locais que seguem o contrato de entrada acima e processa os dados em memória, uma execução por vez. A transação protege a carga SQL; os arquivos de relatório são substituídos individualmente e não participam dessa transação. Não faz integração com sistemas de empresas ou tratamento de dados pessoais reais. O agendamento é um exemplo local, não uma plataforma de orquestração de produção.

## Referências técnicas

- pandas: [CSV](https://pandas.pydata.org/docs/reference/api/pandas.read_csv.html), [Excel](https://pandas.pydata.org/docs/reference/api/pandas.read_excel.html) e [DataFrame a partir de registros](https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.from_records.html).
- Python: [Decimal](https://docs.python.org/3/library/decimal.html) e [JSON](https://docs.python.org/3/library/json.html).
- SQLAlchemy: [transações](https://docs.sqlalchemy.org/en/20/core/connections.html#connect-and-begin-once-from-the-engine), [upsert SQLite](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#insert-on-conflict-upsert) e [upsert MySQL](https://docs.sqlalchemy.org/en/20/dialects/mysql.html#insert-on-duplicate-key-update-upsert).
- [Imagem oficial MySQL](https://hub.docker.com/_/mysql) e [instalação do PyMySQL com suporte RSA](https://pymysql.readthedocs.io/en/latest/user/installation.html).
