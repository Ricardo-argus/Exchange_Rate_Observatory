# dbt - observatorio_cambio

Este diretorio contem os modelos dbt usados para analisar as camadas Silver e Gold
do Observatorio de Cambio.

## Estrutura

```text
analysys_dbt/
|-- dbt_project.yml
|-- profiles.yml
|-- macros/
|   |-- check_duplicates.sql
|   |-- fill_null_prices.sql
|   `-- validate_variation.sql
`-- models/
    |-- src_models.yml
    |-- schema.yml
    |-- silver/
    `-- gold/
```

## Fontes

O projeto usa tabelas PostgreSQL no schema `public`:

- `silver_cambio`: cotacoes consolidadas na camada Silver;
- `currency_dimension`: dimensao de moedas;
- `gold_cambio`: cotacoes consolidadas na camada Gold;
- `bulletin_dimension`: dimensao dos tipos de boletim;
- `cambio_eur_usd`: comparacao consolidada entre EUR e USD.

As credenciais e o banco sao fornecidos pelas variaveis de ambiente
`POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD` e
`POSTGRES_DB`.

## Modelos

### Silver

| Modelo | Descricao |
| --- | --- |
| `duplicate_rows_dol` | Lista grupos duplicados por moeda, boletim e data/hora da cotacao. |
| `fill_nullselling` | Substitui cotacoes USD nulas por zero. |
| `mean_euro_venda_2025` | Calcula a media da cotacao de venda do EUR em 2025. |
| `mean_pct_venda_2025` | Calcula a media da variacao percentual de venda do USD. |

### Gold

| Modelo | Descricao |
| --- | --- |
| `greatest_closed_quote_by_currency` | Maior cotacao de venda registrada para cada moeda. |
| `most_expensive_selling_USD_closed_value` | Maior cotacao de venda registrada para USD. |
| `Max_purchaseEURUSD_2025` | Maior variacao de compra EUR/USD em 2025. |
| `avg_2024_to_2025selling` | Media da cotacao de venda EUR/USD a partir de 2024. |
| `variation_sellingEURUSD_2025` | Media da variacao de venda EUR/USD em 2025. |
| `Validate_sellingUSD` | Marca variacoes diarias acima de 20% na cotacao de venda do USD. |

Os modelos de SQL sao criados como views no schema `public`. Os nomes com letras
maiusculas seguem o nome original dos modelos; o alias de banco de dados coincide
com o nome do arquivo.

## Execucao

A partir da raiz do projeto Docker:

```powershell
docker compose exec -T airflow-scheduler dbt deps --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
docker compose exec -T airflow-scheduler dbt run --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
docker compose exec -T airflow-scheduler dbt test --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
docker compose exec -T airflow-scheduler dbt docs generate --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt
```

Para validar localmente, quando o perfil estiver configurado:

```powershell
cd include\analysys_dbt
dbt debug --profiles-dir .
dbt parse --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
```
