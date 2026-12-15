# Observatório de Câmbio

Pipeline de monitoramento cambial com aplicação web para iniciar extrações, acompanhar execuções e exportar dados analíticos. As cotações de dólar (USD), euro (EUR) e libra esterlina (GBP), em relação ao real (BRL), são consultadas diretamente na API PTAX do Banco Central do Brasil.

O projeto combina **Airflow**, **PostgreSQL** e **dbt** para organizar os dados em camadas **Bronze**, **Silver** e **Gold**, calcular variações e gerar gráficos. A aplicação web centraliza a operação do pipeline, sem depender de planilhas, VBA, ODBC ou arquivos de BI.

## Tecnologias

- **Python**: ingestão e processamento de dados; a imagem Airflow atual utiliza Python 3.8.
- **Requests e SQLAlchemy**: consulta à PTAX e persistência no PostgreSQL.
- **Pandas e NumPy**: tratamento de dados e cálculo de métricas.
- **Apache Airflow**: orquestração, histórico de tarefas e logs.
- **dbt-postgres**: modelos SQL, macros e testes de dados.
- **PostgreSQL**: armazenamento das camadas analíticas e metadados do Airflow.
- **FastAPI e Uvicorn**: backend da aplicação web e integração com a API REST do Airflow.
- **HTML, CSS e JavaScript**: três páginas responsivas para operar o projeto.
- **Matplotlib e Seaborn**: geração de gráficos.
- **Docker Desktop e Docker Compose**: execução dos serviços em containers.
- **OpenPyXL**: geração de arquivos XLSX para download; não é uma dependência de ingestão.

## Aplicação web

| Página | Endereço | Funcionalidade |
| --- | --- | --- |
| Pipeline | `http://localhost:8000/` | Selecionar moedas, datas e tipo de boletim e enviar uma execução ao Airflow. |
| Execuções | `http://localhost:8000/historico` | Consultar status, moedas e período das execuções, com link para os detalhes no Airflow. |
| Exportação | `http://localhost:8000/exportacao` | Exportar cotações de `gold_cambio` por moeda em CSV ou XLSX. |

A seleção aceita **USD**, **EUR** e **GBP**. A data inicial pode ser escolhida a partir de **01/01/2022**; a data final é preenchida com o dia atual e não pode estar no futuro. Os tipos de boletim disponíveis são **Todos**, **Abertura** e **Fechamento**.

O histórico é consultado na API REST do Airflow. As exportações leem as tabelas Gold diretamente do PostgreSQL e refletem os dados acumulados disponíveis, não apenas uma execução específica.

Para os endpoints e detalhes do backend, consulte [a documentação da aplicação](Currency_API/README.md).

## Fluxo do pipeline

```text
Aplicação web
    |
    +--> API REST do Airflow: monitoramento_cambial
             |
             +--> USD / EUR / GBP: PTAX -> Bronze por moeda
             +--> Dimensões de moeda e boletim -> silver_cambio -> gold_cambio
             +--> Join USD/EUR -> dbt run -> dbt test -> dbt docs generate
                                                       |
                                                       +--> Trigger: graficos_dag
```

As ingestões das moedas selecionadas são executadas em paralelo.

- **Bronze**: o módulo compartilhado `ingestao_moeda.py` monta a consulta PTAX usando moeda e período, cria a tabela quando necessário e faz upsert pela data/hora da cotação.
- **Dimensões**: `currency_dimension` e `bulletin_dimension` identificam moedas e boletins, inclusive boletins intermediários existentes na Bronze.
- **Silver**: `silver_cambio` consolida as cotações e calcula variações cronológicas separadamente por moeda.
- **Gold**: `gold_cambio` mantém os IDs das dimensões e separa data e hora. Os consumidores consultam os nomes nas dimensões.
- **Comparação cambial**: o join das tabelas Gold publica `cambio_eur_usd`.
- **dbt e gráficos**: o pipeline executa os modelos e testes SQL e aciona a DAG de gráficos.

Silver e Gold são reconstruídas a partir dos dados Bronze acumulados, inclusive de moedas não selecionadas na execução atual. O join, dbt e gráficos são executados quando USD e EUR são selecionados; caso contrário são ignorados.

Na primeira execução após a atualização, as tabelas unificadas são preenchidas a partir das tabelas Bronze já existentes. As antigas tabelas Silver e Gold por moeda não são removidas automaticamente. Para adicionar uma moeda, configure sua tabela em `TABLES_BY_CURRENCY` e seu nome em `CURRENCY_NAMES`, além de disponibilizá-la na aplicação; Silver e Gold não precisam de alterações.

Na próxima execução Gold, as colunas redundantes `currency_code`, `currency_name` e `bulletin_type` são removidas de `gold_cambio` existente; seus valores permanecem nas dimensões.

## Testes e integração contínua

O GitHub Actions executa testes unitários e de integração com PostgreSQL 13 em pushes e pull requests. O teste de integração cria e remove um esquema isolado para conferir o reprocessamento e a consolidação de USD, EUR e GBP. Para executá-los localmente, configure as variáveis `POSTGRES_*` e `RUN_POSTGRES_TESTS=1`, e rode `python -m unittest include.test.pytest.pytest1 include.test.pytest.test_processamento_moeda -v`. Sem `RUN_POSTGRES_TESTS=1`, os testes unitários ainda são executados.

Staging/MERGE, Great Expectations e implantação automática seguem como evoluções futuras.

## Executar com Docker Compose

### 1. Pré-requisitos

- Docker Desktop aberto, com Docker Compose disponível.
- Git para clonar o projeto.
- Acesso à internet para baixar as imagens, instalar dependências e consultar a PTAX.

Não é necessário instalar Python ou as bibliotecas do projeto no Windows para executá-lo nos containers.

### 2. Clonar e configurar

```powershell
git clone https://github.com/Ricardo-argus/Exchange_Rate_Observatory.git
cd Exchange_Rate_Observatory
```

Crie um arquivo `.env` na raiz com os valores do seu ambiente:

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

Use senhas fortes e não publique o `.env` nem credenciais no repositório. As credenciais `AIRFLOW_API_USER` e `AIRFLOW_API_PASSWORD` devem corresponder a uma conta existente no Airflow.

Configure também a conexão do dbt em [profiles.yml](include/analysys_dbt/profiles.yml) para apontar ao PostgreSQL utilizado pelo pipeline. Não versione senhas.

### 3. Preparar o Airflow na primeira execução

Construa as imagens e inicie o PostgreSQL:

```powershell
docker compose build
docker compose up -d postgres
docker compose ps postgres
```

Aguarde o PostgreSQL ficar **healthy**. Em seguida, inicialize ou atualize os metadados do Airflow:

```powershell
docker compose run --rm --no-deps --entrypoint airflow airflow-webserver db migrate
```

Se ainda não existir uma conta Airflow com as credenciais definidas no `.env`, crie-a:

```powershell
docker compose run --rm --no-deps --entrypoint /bin/bash airflow-webserver -c 'airflow users create --username "$AIRFLOW_API_USER" --password "$AIRFLOW_API_PASSWORD" --firstname Currency --lastname API --role Admin --email currency-api@example.com'
```

O papel `Admin` simplifica a configuração local. Em ambientes compartilhados, utilize uma conta com as permissões mínimas necessárias e controle o acesso aos serviços.

### 4. Iniciar e acessar

```powershell
docker compose up -d
```

Aguarde a inicialização dos serviços e abra:

- **Aplicação web**: [http://localhost:8000](http://localhost:8000).
- **Airflow**: [http://localhost:8080](http://localhost:8080).
- **PostgreSQL no computador**: `localhost:5433`; entre containers, `postgres:5432`.

No Airflow, ative a DAG **`monitoramento_cambial`** para que as execuções enviadas pela aplicação sejam processadas. Ative também **`graficos_dag`** para que as execuções disparadas pela DAG principal sejam processadas.

### 5. Uso diário

Com o Docker Desktop aberto, execute na raiz do projeto:

```powershell
docker compose up -d
```

O serviço `currency-api` inicia a aplicação automaticamente na porta 8000. O navegador não é aberto automaticamente.

Para parar os serviços sem remover os dados:

```powershell
docker compose stop
```

Após alterar dependências ou o Dockerfile:

```powershell
docker compose up --build -d
```

Após alterar o backend Python:

```powershell
docker compose restart currency-api
```

Para alterações de HTML/CSS/JavaScript, atualize o navegador; use `Ctrl+F5` se houver cache.

## Estrutura do projeto

Árvore resumida do código e dos diretórios operacionais, sem caches ou artefatos gerados do dbt:

```text
Exchange_Rate_Observatory/
|-- Currency_API/
|   |-- backend/
|   |   |-- main.py
|   |   |-- database/
|   |   |-- models/
|   |   |-- routes/
|   |   `-- services/
|   |-- frontend/
|   |   |-- pages/
|   |   |   |-- index.html
|   |   |   |-- historico.html
|   |   |   `-- exportacao.html
|   |   |-- css/
|   |   `-- JS/
|   `-- README.md
|-- dags/
|   |-- monitoramento_dolar.py
|   `-- graficos_gen.py
|-- include/
|   |-- scripts/
|   |   |-- ingestao_moeda.py
|   |   |-- ingestao_dol.py
|   |   |-- ingestao_euro.py
|   |   |-- processamento_dol.py
|   |   |-- processamento_euro.py
|   |   |-- Gold_dol.py
|   |   |-- Gold_euro.py
|   |   |-- variacoes_cambio.py
|   |   `-- graficos.py
|   |-- analysys_dbt/
|   |   |-- dbt_project.yml
|   |   |-- profiles.yml
|   |   |-- macros/
|   |   |-- models/
|   |   |   |-- silver/
|   |   |   `-- gold/
|   |   |-- analyses/
|   |   |-- seeds/
|   |   |-- snapshots/
|   |   `-- tests/
|   `-- test/
|       |-- pytest/
|       |   `-- pytest1.py
|       `-- gx_tests/
|           `-- gx1.py
|-- charts/
|-- logs/
|-- config/
|   `-- airflow_settings.yaml
|-- Dockerfile
|-- docker-compose.yaml
|-- requirements.txt
`-- README.md
```

## DAGs e observabilidade

- **`monitoramento_cambial`**, definida em [monitoramento_dolar.py](dags/monitoramento_dolar.py): ingestão, processamento, Gold, join e tarefas dbt. Possui agendamento diário, sem recuperação automática de todo o histórico (`catchup=False`). Sem parâmetros manuais, consulta o dia atual para USD e EUR.
- **`graficos_dag`**, definida em [graficos_gen.py](dags/graficos_gen.py): geração de gráficos por Python e SQL. É acionada pela DAG principal e também possui agendamento diário próprio.

O histórico da aplicação mostra os estados das execuções. Para investigar falhas de tarefas, consulte os logs na interface do Airflow ou no diretório `logs`. Os gráficos gerados são armazenados em `charts`.

Para consultar os logs dos serviços:

```powershell
docker compose logs --tail=100 currency-api airflow-webserver airflow-scheduler
```

## Modelos dbt e qualidade de dados

O projeto dbt está em [include/analysys_dbt](include/analysys_dbt), com modelos Silver e Gold para médias, variações e comparações de USD/EUR. Alguns modelos ainda utilizam recortes fixos de 2024 e 2025.

As macros existentes verificam duplicidade, preenchem valores nulos com `COALESCE` e identificam variações acima de um limite. O esquema de testes atual declara `unique` para `media_pct_venda` no modelo `mean_pct_venda_2025`; testes `not_null` e regras adicionais devem ser ampliados conforme a evolução dos modelos.

Para executar os modelos e testes manualmente no ambiente do Airflow:

```powershell
docker compose exec -T airflow-scheduler dbt run --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
docker compose exec -T airflow-scheduler dbt test --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
```

Os testes Python existentes validam a interpretação dos horários PTAX, inclusive frações de segundo no Python 3.8:

```powershell
docker compose exec -T airflow-scheduler python -m unittest discover -s include/test/pytest -p pytest1.py -v
```

O diretório `gx_tests` está reservado para validações com Great Expectations; sua implementação ainda não está integrada ao pipeline.

## Limitações e próximas evoluções

- O pipeline atual suporta apenas USD e EUR, com tabelas específicas por moeda.
- A ingestão utiliza upsert; a migração para staging e merge ainda não está implementada.
- A exportação atual oferece tabelas Gold em CSV/XLSX, não gráficos ou relatórios PDF.
- Suporte a outras moedas, modelo dimensão/fato unificado, ampliação dos testes de qualidade e relatórios PDF são evoluções futuras.
