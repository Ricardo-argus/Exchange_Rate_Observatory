from datetime import datetime
import great_expectations as gx
import pandas as pd
import pytest
import sqlalchemy as sa
import include.scripts.processamento_moeda as processamento_moeda
from include.scripts.dimensao_bulletin import bulletin_dimension
from include.scripts.dimensao_currency import currency_dimension

# Function to validate a DataFrame against a Great Expectations suite
def _validar_dataframe_gx(df: pd.DataFrame, suite: gx.ExpectationSuite, context):
    data_source = context.data_sources.add_pandas(name="pandas_silver_ds")
    asset = data_source.add_dataframe_asset(name="silver_asset")
    batch_definition = asset.add_batch_definition_whole_dataframe("silver_batch")
    batch = batch_definition.get_batch(batch_parameters={"dataframe": df})
    return batch.validate(suite)

# Function to define the Great Expectations suite for the silver cambio data
def _suite_silver_cambio() -> gx.ExpectationSuite:
    suite = gx.ExpectationSuite(name="suite_silver_cambio")

    colunas_esperadas = [
        "currency_code_id",
        "bulletin_id",
        "datahoracotacao",
        "cotacao_compra",
        "cotacao_venda",
        "variacao_compra",
        "variacao_venda",
        "variacao_pct_compra",
        "variacao_pct_venda",
    ]

    # Add expectations for each expected column to exist and not be null
    for coluna in colunas_esperadas:
        suite.add_expectation(gx.expectations.ExpectColumnToExist(column=coluna))
        suite.add_expectation(
            gx.expectations.ExpectColumnValuesToNotBeNull(column=coluna)
        )

    # Add expectations for cotacao_compra and cotacao_venda to be greater than 0.0001
    for coluna in ("cotacao_compra", "cotacao_venda"):
        suite.add_expectation(
            gx.expectations.ExpectColumnValuesToBeBetween(
                column=coluna,
                min_value=0.0001,
            )
        )

    # Add expectation for the combination of currency_code_id, bulletin_id, and datahoracotacao to be unique
    suite.add_expectation(
        gx.expectations.ExpectCompoundColumnsToBeUnique(
            column_list=[
                "currency_code_id",
                "bulletin_id",
                "datahoracotacao",
            ]
        )
    )
    return suite

# Pytest fixture to create a temporary SQLite engine for the silver database
@pytest.fixture
def engine_silver(tmp_path):
    caminho_banco = tmp_path / "silver_test.db"
    engine = sa.create_engine(f"sqlite:///{caminho_banco}")
    yield engine
    engine.dispose()

# Test function to validate the processing of silver data with Great Expectations
def test_process_silver_data_valida_com_gx(monkeypatch, engine_silver):
    monkeypatch.setattr(
        processamento_moeda,
        "_database_engine",
        lambda: engine_silver,
    )

    # Create the necessary dimension tables in the silver engine if they don't exist
    currency_dimension.create(engine_silver, checkfirst=True)
    bulletin_dimension.create(engine_silver, checkfirst=True)

    # Insert initial data into the dimension tables
    with engine_silver.begin() as conn:
        conn.execute(
            currency_dimension.insert().values(
                currency_code_id=1,
                currency_code="USD",
                currency_name="Dólar Americano",
            )
        )
        conn.execute(
            bulletin_dimension.insert(),
            [
                {"bulletin_id": 1, "bulletin_type": "ABERTURA"},
                {"bulletin_id": 2, "bulletin_type": "FECHAMENTO"},
            ],
        )
    # Create the bronze table and insert initial data into it
        bronze = sa.Table(
            "bronze_dol_cambio",
            sa.MetaData(),
            sa.Column("id_cambio", sa.Integer, primary_key=True),
            sa.Column("cotacao_compra", sa.Numeric(10, 4)),
            sa.Column("cotacao_venda", sa.Numeric(10, 4)),
            sa.Column("datahoracotacao", sa.TIMESTAMP, nullable=False),
            sa.Column("tipoboletim", sa.String(50)),
        )

        # Create the bronze table if it doesn't exist and insert initial data into it
        bronze.create(conn, checkfirst=True)
        conn.execute(
            bronze.insert(),
            [
                {
                    "cotacao_compra": 5.4123,
                    "cotacao_venda": 5.4130,
                    "datahoracotacao": datetime(2026, 12, 15, 10, 2, 11),
                    "tipoboletim": "Abertura",
                },
                {
                    "cotacao_compra": 5.4500,
                    "cotacao_venda": 5.4510,
                    "datahoracotacao": datetime(2026, 12, 15, 13, 1, 5),
                    "tipoboletim": "Fechamento",
                },
            ],
        )

    processamento_moeda.process_silver_data()

    with engine_silver.connect() as conn:
        df_silver = pd.read_sql(
            sa.text("SELECT * FROM silver_cambio"),
            conn,
        )

    # Validate the contents of the silver DataFrame for basic correctness before running Great Expectations
    assert len(df_silver) == 2
    assert "id_cambio" in df_silver.columns
    assert df_silver["currency_code_id"].eq(1).all()
    assert set(df_silver["bulletin_id"]) == {1, 2}
    assert df_silver["variacao_compra"].notna().all()
    assert df_silver["variacao_venda"].notna().all()

    # Create a Great Expectations context for validating the silver DataFrame
    context = gx.get_context(mode="ephemeral")
    resultado_gx = _validar_dataframe_gx(
        df_silver,
        _suite_silver_cambio(),
        context,
    )

    # Extract the types of failed expectations for reporting purposes
    falhas = [
        resultado.expectation_config.type
        for resultado in resultado_gx.results
        if not resultado.success
    ]
    assert resultado_gx.success, f"Falhas nas expectativas Silver: {falhas}"


# Seed dimensions and the USD bronze table with the given quotes
def _seed_bronze(engine, quotes):
    currency_dimension.create(engine, checkfirst=True)
    bulletin_dimension.create(engine, checkfirst=True)
    with engine.begin() as conn:
        conn.execute(currency_dimension.insert().values(
            currency_code_id=1, currency_code="USD", currency_name="Dólar Americano",
        ))
        conn.execute(bulletin_dimension.insert(), [
            {"bulletin_id": 1, "bulletin_type": "ABERTURA"},
            {"bulletin_id": 2, "bulletin_type": "FECHAMENTO"},
        ])
        bronze = sa.Table(
            "bronze_dol_cambio", sa.MetaData(),
            sa.Column("id_cambio", sa.Integer, primary_key=True),
            sa.Column("cotacao_compra", sa.Numeric(10, 4)),
            sa.Column("cotacao_venda", sa.Numeric(10, 4)),
            sa.Column("datahoracotacao", sa.TIMESTAMP, nullable=False),
            sa.Column("tipoboletim", sa.String(50)),
        )
        bronze.create(conn, checkfirst=True)
        conn.execute(bronze.insert(), [
            {"cotacao_compra": compra, "cotacao_venda": venda,
             "datahoracotacao": quando, "tipoboletim": boletim}
            for quando, boletim, compra, venda in quotes
        ])

# Helper function to read the silver table into a DataFrame for testing purposes
def _read_silver(engine):
    with engine.connect() as conn:
        df = pd.read_sql(sa.text(
            "SELECT bulletin_id, datahoracotacao, variacao_venda, variacao_pct_venda "
            "FROM silver_cambio ORDER BY datahoracotacao"
        ), conn)
    df["datahoracotacao"] = pd.to_datetime(df["datahoracotacao"])
    return df

# Sample quotes for two consecutive days used in tests
QUOTES_TWO_DAYS = [
    (datetime(2026, 12, 14, 10, 0), "Abertura", 5.0000, 5.0000),
    (datetime(2026, 12, 14, 13, 0), "Fechamento", 5.2000, 5.2000),
    (datetime(2026, 12, 15, 10, 0), "Abertura", 5.1000, 5.1000),
    (datetime(2026, 12, 15, 13, 0), "Fechamento", 5.2500, 5.2500),
]

# Test that variations are calculated only for the same bulletin type
def test_variacao_compara_somente_mesmo_boletim(monkeypatch, engine_silver):
    monkeypatch.setattr(processamento_moeda, "_database_engine", lambda: engine_silver)
    _seed_bronze(engine_silver, QUOTES_TWO_DAYS)

    processamento_moeda.process_silver_data()

    # Read the silver table after processing to check the calculated variations
    df = _read_silver(engine_silver).set_index("datahoracotacao")


    assert df.loc["2026-12-15 10:00", "variacao_venda"] == pytest.approx(0.1)
    assert df.loc["2026-12-15 10:00", "variacao_pct_venda"] == pytest.approx(2.0)

  
    assert df.loc["2026-12-15 13:00", "variacao_venda"] == pytest.approx(0.05)
    assert df.loc["2026-12-14 13:00", "variacao_venda"] == pytest.approx(0.0)

# Test that incremental processing uses the previous quote as reference for variations
def test_processamento_incremental_usa_cotacao_anterior(monkeypatch, engine_silver):
    monkeypatch.setattr(processamento_moeda, "_database_engine", lambda: engine_silver)
    _seed_bronze(engine_silver, QUOTES_TWO_DAYS)

    resultado = processamento_moeda.process_silver_data(start_date="2026-12-15")

    # Verify that the incremental processing result contains the expected start date
    assert resultado == {"start_date": "2026-12-15"}
    df = _read_silver(engine_silver).set_index("datahoracotacao")
    
    # Only the window is written, but variations use the last quote before it as reference
    assert list(df.index.strftime("%Y-%m-%d %H:%M")) == ["2026-12-15 10:00", "2026-12-15 13:00"]
    assert df.loc["2026-12-15 10:00", "variacao_venda"] == pytest.approx(0.1)
    assert df.loc["2026-12-15 13:00", "variacao_venda"] == pytest.approx(0.05)

    # A full refresh afterwards yields the same values for the window and fills the history
    processamento_moeda.process_silver_data()
    completo = _read_silver(engine_silver).set_index("datahoracotacao")
    assert len(completo) == 4
    assert completo.loc["2026-12-15 10:00", "variacao_venda"] == pytest.approx(0.1)
