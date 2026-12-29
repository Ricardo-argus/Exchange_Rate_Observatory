import great_expectations as gx
import pandas as pd
import pytest
import sqlalchemy as sa
import include.scripts.ingestao_moeda as ingestao


# Validate DataFrame against Great Expectations suite
def _validar_dataframe_gx(df: pd.DataFrame, suite: gx.ExpectationSuite,context,):

    data_source = context.data_sources.add_pandas(
        name="pandas_bronze_ds"
    )

    asset = data_source.add_dataframe_asset(
        name="bronze_asset"
    )

    batch_definition = asset.add_batch_definition_whole_dataframe(
        "bronze_batch"
    )

    batch = batch_definition.get_batch(
        batch_parameters={"dataframe": df}
    )

    return batch.validate(suite)

# Create and return a Great Expectations suite for bronze-level exchange rate data
def _suite_bronze_cambio() -> gx.ExpectationSuite:

    suite = gx.ExpectationSuite(
        name="suite_bronze_cambio"
    )

    colunas_esperadas = [
        "cotacao_compra",
        "cotacao_venda",
        "datahoracotacao",
        "tipoboletim",
    ]

    # validate expected columns and non-null values
    for coluna in colunas_esperadas:

        suite.add_expectation(
            gx.expectations.ExpectColumnToExist(
                column=coluna
            )
        )

        suite.add_expectation(
            gx.expectations.ExpectColumnValuesToNotBeNull(
                column=coluna
            )
        )

    # positive quotes
    for coluna in (
        "cotacao_compra",
        "cotacao_venda",
    ):

        suite.add_expectation(
            gx.expectations.ExpectColumnValuesToBeBetween(
                column=coluna,
                min_value=0.0001,
            )
        )

    # unique timestamp
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeUnique(
            column="datahoracotacao"
        )
    )

    # allowed bulletins
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeInSet(
            column="tipoboletim",
            value_set=[
                "Abertura",
                "Intermediário",
                "Fechamento",
            ],
        )
    )

    return suite

# Test for validating bronze-level currency ingestion with Great Expectations
@pytest.fixture
def engine_bronze(tmp_path):

    # SQLite in a temporary file to keep data available across connections.
    caminho_banco = tmp_path / "bronze_test.db"

    engine = sa.create_engine(
        f"sqlite:///{caminho_banco}"
    )

    yield engine

    engine.dispose()

# Fixture for providing a sample payload for bronze-level ingestion tests
@pytest.fixture
def payload_bronze():

    return [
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


def test_ingest_currency_data_valida_com_gx(
    monkeypatch,
    engine_bronze,
    payload_bronze,
):

    # Replace application database connection
    monkeypatch.setattr(
        ingestao,
        "_database_engine",
        lambda: engine_bronze,
    )

    # Mock API response
    monkeypatch.setattr(
        ingestao,
        "_fetch_quotes",
        lambda currency, start, end: payload_bronze,
    )

    # Simulate an existing table that still has the legacy primary key name.
    legacy_table = sa.Table(
        ingestao.TABLES_BY_CURRENCY["USD"],
        sa.MetaData(),
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("cotacao_compra", sa.Numeric(10, 4)),
        sa.Column("cotacao_venda", sa.Numeric(10, 4)),
        sa.Column("datahoracotacao", sa.TIMESTAMP, nullable=False, unique=True),
        sa.Column("tipoboletim", sa.String(50)),
    )
    legacy_table.create(engine_bronze)

    # Execute actual ingestion
    total_inserido = ingestao.ingest_currency_data(
        currency="USD",
        start_date="2026-12-15",
        end_date="2026-12-15",
        bulletin="TODOS",
    )

    # Validate returned count
    assert total_inserido == 2, (
        f"Esperados 2 registros, recebidos {total_inserido}"
    )

    tabela_bronze = ingestao.TABLES_BY_CURRENCY["USD"]

    # Check existing tables
    inspector = sa.inspect(engine_bronze)

    tabelas = inspector.get_table_names()

    assert tabela_bronze in tabelas, (
        f"Tabela {tabela_bronze} nao encontrada. "
        f"Tabelas existentes: {tabelas}"
    )

    # Query persisted data
    with engine_bronze.connect() as conn:

        df_bronze = pd.read_sql(
            sa.text(f'SELECT * FROM "{tabela_bronze}"'),
            conn,
        )

    # Validate persistence
    assert not df_bronze.empty, (
        "A tabela Bronze foi criada, mas esta vazia."
    )

    assert len(df_bronze) == 2, (
        f"Esperados 2 registros na Bronze, "
        f"encontrados {len(df_bronze)}"
    )
    assert "id_cambio" in df_bronze.columns

    # Validate integrity of persisted values
    assert sorted(
        df_bronze["cotacao_compra"].astype(float).round(4).tolist()
    ) == [5.4123, 5.45]

    assert sorted(
        df_bronze["cotacao_venda"].astype(float).round(4).tolist()
    ) == [5.413, 5.451]

    # Run Great Expectations
    context = gx.get_context(mode="ephemeral")

    # create Great Expectations context
    suite = _suite_bronze_cambio()

    # run validation with Great Expectations
    resultado_gx = _validar_dataframe_gx(
        df_bronze,
        suite,
        context,
    )

    # Retrieve failed expectations
    falhas = [
        resultado.expectation_config.type
        for resultado in resultado_gx.results
        if not resultado.success
    ]

    assert resultado_gx.success, (
        f"Falhas nas expectativas Bronze: {falhas}"
    )