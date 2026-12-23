# Observatório de Câmbio

Pipeline de monitoramento cambial com aplicação web para iniciar execuções, acompanhar o histórico no Apache Airflow e exportar dados consolidados em PostgreSQL.

O projeto consulta diretamente a API PTAX do Banco Central do Brasil para USD, EUR, GBP, AUD, CAD, JPY, CHF, DKK, SEK e NOK. Os dados passam pelas camadas Bronze, Silver e Gold e podem ser analisados por meio de modelos dbt e gráficos gerados pelo Airflow.

## Visão geral

- Ingestão da API PTAX com upsert por data e hora da cotação.
- Processamento das três camadas analíticas em PostgreSQL.
- Dimensões separadas de moeda e tipo de boletim.
- Cálculo de variações absolutas e percentuais por moeda e boletim.
- Comparação consolidada entre USD e EUR.
- Interface web para seleção de moedas e período, histórico e exportação.
- Execução diária das DAGs e documentação/ testes dbt.
- Validação de dados Bronze com Great Expectations.

```text
PTAX (Banco Central)
          |
          v
      Bronze por moeda
          |
          v
currency_dimension + bulletin_dimension
          |
          v
     silver_cambio
          |
          v
       gold_cambio
       /           \
      v             v
cambio_eur_usd   CSV / XLSX
      |
      v
dbt + gráficos
```

## Tecnologias

| Camada | Tecnologias |
| --- | --- |
| Orquestração | Apache Airflow 2.7, LocalExecutor |
| Dados | PostgreSQL 13, SQLAlchemy, Pandas, NumPy |
| Transformação | dbt-postgres |
| Ingestão | Python 3.8 na imagem do Airflow, Requests |
| Qualidade | Great Expectations, dbt test |
| Web | FastAPI, Uvicorn, HTML, CSS e JavaScript |
| Visualização | Matplotlib e Seaborn |
| Exportação | CSV e OpenPyXL/XLSX |
| Infraestrutura | Docker Desktop e Docker Compose |
| Integração contínua | GitHub Actions, Python 3.13, PostgreSQL 13 |

## Moedas e boletins

Moedas suportadas:

| Código | Nome |
| --- | --- |
| USD | Dólar dos Estados Unidos |
| EUR | Euro |
| GBP | Libra Esterlina |
| AUD | Dólar Australiano |
| CAD | Dólar Canadense |
| JPY | Iene Japonês |
| CHF | Franco Suíço |
| DKK | Coroa Dinamarquesa |
| SEK | Coroa Sueca |
| NOK | Coroa Norueguesa |

Tipos de boletim:

- Todos
- Abertura
- Fechamento
- Intermediário

Novas moedas exigem entradas correspondentes em `TABLES_BY_CURRENCY`, `CURRENCY_NAMES` e `MOEDAS_DISPONIVEIS`.

## Aplicação web

| Página | Endereço | Uso |
| --- | --- | --- |
| Pipeline | `http://localhost:8000/` | Selecionar moedas, período e boletim e disparar a DAG. |
| Execuções | `http://localhost:8000/historico` | Consultar execuções recentes e abrir o detalhe no Airflow. |
| Exportação | `http://localhost:8000/exportacao` | Baixar os dados consolidados Gold em CSV ou XLSX. |

O formulário aceita o período a partir de 01/01/2022. A data final não pode ficar no futuro e o usuário pode executar uma ou mais moedas em uma mesma execução.

### API da aplicação

| Método | Endpoint | Descrição |
| --- | --- | --- |
| `GET` | `/api/moedas` | Lista moedas e tipos de boletim disponíveis. |
| `POST` | `/api/pipelines/executar` | Dispara a DAG `monitoramento_cambial`. |
| `GET` | `/api/execucoes?limit=50` | Lista execuções da DAG no Airflow. |
| `GET` | `/api/exportacoes/gold?moeda=USD&formato=csv` | Exporta Gold por moeda em CSV; use `formato=xlsx` para Excel. |

Exemplo:

```json
{
  "currencies": ["USD", "EUR", "GBP"],
  "start_date": "2026-01-01",
  "end_date": "2026-12-17",
  "bulletin": "TODOS"
}
```

## Arquitetura das camadas

### Bronze

Cada moeda possui uma tabela específica, definida em `TABLES_BY_CURRENCY`. `ingestao_moeda.py` consulta a PTAX, cria a tabela quando necessário e aplica PostgreSQL `ON CONFLICT` pela chave única `datahoracotacao`.

### Dimensões

- `currency_dimension`: código, nome e metadados de cada moeda.
- `bulletin_dimension`: tipos de boletim encontrados na Bronze e os tipos configurados no pipeline.

Boletins como `Abertura`, `Fechamento` e `Intermediário` são normalizados em maiúsculas.

### Silver

`silver_cambio` consolida todas as tabelas Bronze existentes. Para cada combinação de moeda e boletim, calcula (sempre em relação à cotação anterior **do mesmo boletim**, com 4 casas decimais):

- `variacao_compra`
- `variacao_venda`
- `variacao_pct_compra`
- `variacao_pct_venda`

O processamento é incremental: recebe uma data inicial e recalcula apenas as cotações a partir dela, usando a última cotação anterior de cada boletim como referência. Os registros da janela são atualizados por conflito e removidos quando deixaram de existir na Bronze. Sem data inicial, faz o reprocessamento completo. Quando a lógica de cálculo muda (versão gravada como comentário da tabela), a próxima execução faz o reprocessamento completo automaticamente.

### Gold

`gold_cambio` usa IDs das dimensões e separa data e hora em `data_publicacao` e `hora_publicacao`. Cotações e variações mantêm as 4 casas decimais da PTAX (`NUMERIC(10,4)`), preservando moedas de valor baixo como JPY. A Gold processa a mesma janela usada pela Silver.

Na primeira execução, dados já existentes na Bronze são consolidados nas tabelas Silver e Gold. O processamento remove registros Gold sem correspondência em Silver (dentro da janela processada) e remove, quando existentes, as antigas colunas redundantes `currency_code`, `currency_name` e `bulletin_type`. Tabelas antigas com 2 casas decimais (`gold_cambio` e `cambio_eur_usd`) são migradas automaticamente para 4 casas; as views dependentes (modelos dbt) são removidas na migração e recriadas pelo `dbt run` da mesma DAG.

### Comparação USD/EUR

`joins_cambio` cria `cambio_eur_usd` com os dados Gold correspondentes de USD e EUR pela data e pelo boletim. A comparação é executada quando ambas as moedas são selecionadas na configuração da execução.

## DAGs

### `monitoramento_cambial`

Definida em `dags/monitoramento_cambial.py`:

- Agendamento diário em `@daily`, com `catchup=False` e 2 tentativas automáticas por tarefa.
- Ingestão paralela das moedas selecionadas.
- Uma ingestão parcial não impede as tarefas independentes que obtiveram sucesso.
- Atualização das dimensões e do processamento Silver/Gold incremental.
- Join USD/EUR somente quando USD e EUR estão presentes.
- Execução de `dbt run`, `dbt test` e `dbt docs generate`.
- Disparo da DAG de gráficos.

Sem configuração manual, a DAG usa o intervalo de dados da execução (`data_interval_start`/`data_interval_end`) com uma folga de 7 dias para trás, recuperando automaticamente execuções perdidas, fins de semana e feriados, e processa todas as moedas configuradas. Parâmetros opcionais de `conf`: `start_date`, `end_date`, `currencies`, `bulletin`, `lookback_days` e `full_refresh` (`true` reprocessa Silver/Gold por completo).

### `graficos_dag`

Definida em `dags/graficos_gen.py`:

- Pode ser acionada pela DAG principal ou agendada diariamente.
- Executa gráficos gerados com Pandas/Seaborn/Matplotlib.
- Grava os resultados em `charts/` e no volume `./charts`.

Os gráficos atuais usam a cotação de fechamento da camada Gold e incluem: evolução da cotação de venda (USD, EUR, GBP e CHF), histogramas da variação diária percentual entre fechamentos consecutivos, comparação ano a ano do dólar e do euro (média mensal por ano e variação contra o mesmo mês do ano anterior) e médias mensais de USD versus EUR nos últimos 12 meses.

## Executar com Docker Compose

### Pré-requisitos

- Docker Desktop aberto.
- Git.
- Acesso à API PTAX.
- Uma conta existente no Apache Airflow para autenticação Basic da API REST.

Não é necessário instalar Python ou bibliotecas diretamente no Windows.

### 1. Clonar e configurar

```powershell
git clone https://github.com/Ricardo-argus/Exchange_Rate_Observatory.git
cd Exchange_Rate_Observatory
```

Crie um `.env` na raiz:

```env
POSTGRES_USER=seu_usuario_postgres
POSTGRES_PASSWORD=sua_senha_postgres
POSTGRES_DB=observatorio_cambio
POSTGRES_HOST=postgres
POSTGRES_PORT=5432

AIRFLOW_API_USER=seu_usuario_airflow
AIRFLOW_API_PASSWORD=sua_senha_airflow
AIRFLOW_WEB_URL=http://localhost:8080
```

Não versione o `.env` nem credenciais reais.

### 2. Construir e iniciar o PostgreSQL

```powershell
docker compose build
docker compose up -d postgres
docker compose ps postgres
```

Aguarde o serviço aparecer como **healthy**.

### 3. Inicializar ou atualizar o metadado do Airflow

```powershell
docker compose run --rm --no-deps --entrypoint airflow airflow-webserver db migrate
```

Se ainda não existir uma conta com as credenciais do `.env`, crie-a:

```powershell
docker compose run --rm --no-deps --entrypoint /bin/bash airflow-webserver -c 'airflow users create --username "$AIRFLOW_API_USER" --password "$AIRFLOW_API_PASSWORD" --firstname Currency --lastname API --role Admin --email currency-api@example.com'
```

Em ambientes compartilhados, conceda apenas as permissões necessárias.

### 4. Iniciar todos os serviços

```powershell
docker compose up -d
```

Acesse:

- Aplicação web: `http://localhost:8000`
- Airflow: `http://localhost:8080`
- PostgreSQL via computador: `localhost:5433`
- PostgreSQL entre containers: `postgres:5432`

No Airflow, ative:

- `monitoramento_cambial`
- `graficos_dag`

### Uso diário

```powershell
docker compose up -d
docker compose stop
docker compose logs --tail=100 currency-api airflow-webserver airflow-scheduler
```

Após alterar dependências ou Dockerfile:

```powershell
docker compose up --build -d
```

Após alterar apenas o backend Python:

```powershell
docker compose restart currency-api
```

HTML, CSS e JavaScript são disponibilizados pelo volume montado da aplicação; atualize o navegador e use `Ctrl+F5` se houver cache.

## dbt

O projeto dbt está em `include/analysys_dbt/`.

Para executar manualmente no container do Airflow:

```powershell
docker compose exec -T airflow-scheduler dbt run --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
docker compose exec -T airflow-scheduler dbt test --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
docker compose exec -T airflow-scheduler dbt docs generate --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
```

Os modelos dbt atuais incluem métricas, médias e validações baseadas em fontes Silver/Gold, incluindo recortes históricos configurados nos arquivos SQL. A documentação gerada pode ser visualizada por meio dos artefatos em `include/analysys_dbt/target/`.

## Testes e integração contínua

A GitHub Actions executa em pushes e pull requests:

- Python 3.13.
- PostgreSQL 13 em serviço local.
- Instalação das dependências necessárias.
- Teste Bronze com Great Expectations.

Execute o teste localmente:

```powershell
python -m pytest gx_tests/test_bronze_gx.py -v --tb=short
```

O teste cria um banco SQLite temporário, simula o payload da PTAX e valida:

- colunas esperadas;
- valores não nulos;
- cotação positiva;
- timestamp único;
- tipos de boletim permitidos.

Os testes unitários da API de exportação e das respostas estáticas também podem ser executados a partir da raiz:

```powershell
cd Currency_API
python -m unittest backend.tests.test_exportacao backend.tests.test_frontend_cache -v
```

## Estrutura do projeto

```text
Exchange_Rate_Observatory/
|-- Currency_API/
|   |-- backend/
|   |   |-- main.py
|   |   |-- database/
|   |   |-- models/
|   |   |-- routes/
|   |   |-- services/
|   |   `-- tests/
|   `-- frontend/
|       |-- JS/
|       |-- css/
|       `-- pages/
|-- dags/
|   |-- monitoramento_dolar.py
|   `-- graficos_gen.py
|-- include/
|   |-- scripts/
|   |   |-- ingestao_moeda.py
|   |   |-- dimensao_currency.py
|   |   |-- dimensao_bulletin.py
|   |   |-- processamento_moeda.py
|   |   |-- processamento_gold.py
|   |   |-- variacoes_cambio.py
|   |   |-- schema_utils.py
|   |   `-- graficos.py
|   `-- analysys_dbt/
|-- gx_tests/
|-- charts/
|-- logs/
|-- config/
|-- .github/workflows/
|-- Dockerfile
|-- docker-compose.yaml
|-- requirements.txt
`-- README.md
```

## Observabilidade e manutenção

- Os estados das execuções podem ser acompanhados na página `/historico` ou na interface do Airflow.
- Logs individuais das tarefas estão disponíveis na interface do Airflow e em `logs/`.
- Logs dos serviços podem ser consultados pelo Docker Compose.
- Os gráficos gerados ficam em `charts/` no host e em `/opt/airflow/output_charts` nos containers.
- As tabelas antigas ou dados acumulados não são apagados automaticamente pela nova execução; Bronze é atualizado por upsert e Silver/Gold são reconciliados a partir do conteúdo disponível.