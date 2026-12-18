# great expectations test for ingestao moeda bronze lake
import great_expectations as gx
import numpy as np
import pandas as pd
import sqlalchemy as sa
import include.scripts.ingestao_moeda as ingestao
from sqlalchemy import inspect

# function to validate a DataFrame against a Great Expectations suite
def _validar_dataframe_gx(df: pd.DataFrame, suite: gx.ExpectationSuite):
    context = gx.get_context()
    data_source = context.data_sources.add_pandas(name="pandas_bronze_ds")
    asset = data_source.add_dataframe_asset(name="bronze_asset")
    batch_def = asset.add_batch_definition_whole_dataframe("bronze_batch")
    batch = batch_def.get_batch(batch_parameters={"dataframe": df})
    return batch.validate(suite)

# Function to create the Great Expectations suite for the Bronze currency table
def _suite_bronze_cambio() -> gx.ExpectationSuite:
    suite = gx.ExpectationSuite(name="suite_bronze_cambio")

    # Colunas esperadas na tabela Bronze
    for col in ("cotacao_compra", "cotacao_venda", "datahoracotacao", "tipoboletim"):
        suite.add_expectation(gx.expectations.ExpectColumnToExist(column=col))
        suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column=col))

    # Cotações cambiais devem ser positivas
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeBetween(
            column="cotacao_compra", min_value=0.0001
        )
    )
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeBetween(
            column="cotacao_venda", min_value=0.0001
        )
    )

    # Timestamp da cotação deve ser único (espelha unique=True em datahoracotacao)
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeUnique(column="datahoracotacao")
    )

    # Boletins esperados após filtro/ingestão
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeInSet(
            column="tipoboletim",
            value_set=["Abertura", "Intermediário", "Fechamento"],
        )
    )

    return suite

# Test for ingest_currency_data function with Great Expectations validation
def test_ingest_currency_data_valida_com_gx(monkeypatch):
    
    engine_teste = sa.create_engine("sqlite:///:memory:")

    payload_falso = [
        {
            "cotacaoCompra": 5.4123,
            "cotacaoVenda": 5.4130,
            "dataHoraCotacao": "2026-12-15 10:02:11.123",
            "tipoBoletim": "Abertura",
        },
        {
            "cotacaoCompra": 5.4500,
            "cotacaoVenda": 5.4510,
            "dataHoraCotacao": "2026-12-15 13:01:05.000",
            "tipoBoletim": "Fechamento",
        },
    ]

    monkeypatch.setattr(ingestao, "_database_engine", lambda: engine_teste)
    monkeypatch.setattr(
        ingestao,
        "_fetch_quotes",
        lambda currency, start, end: payload_falso,
    )

    total_inserido = ingestao.ingest_currency_data(
        currency="USD",
        start_date="2026-12-15",
        end_date="2026-12-15",
        bulletin="TODOS",
    )

    assert total_inserido == 2

    print("Tabelas existentes:", inspect(engine_teste).get_table_names())
    print("Tabela esperada:", ingestao.TABLES_BY_CURRENCY["USD"])

    with engine_teste.connect() as conn:
        df_bronze = pd.read_sql(
            f"SELECT * FROM {ingestao.TABLES_BY_CURRENCY['USD']}",
            conn,
        )

    assert not df_bronze.empty
    resultado_gx = _validar_dataframe_gx(df_bronze, _suite_bronze_cambio())

    falhas = [
        r.expectation_config.type
        for r in resultado_gx.results
        if not r.success
    ]
    assert resultado_gx.success, f"Expectativas falharam no GX: {falhas}"