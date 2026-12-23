from datetime import datetime
import great_expectations as gx
import pandas as pd
import pytest
import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
import include.scripts.processamento_gold as processamento_gold
from include.scripts.processamento_moeda import silver

# Function to validate a DataFrame against a Great Expectations suite
def _validar_dataframe_gx(df: pd.DataFrame, suite: gx.ExpectationSuite, context):
    data_source = context.data_sources.add_pandas(name="pandas_gold_ds")
    asset = data_source.add_dataframe_asset(name="gold_asset")
    batch_definition = asset.add_batch_definition_whole_dataframe("gold_batch")
    batch = batch_definition.get_batch(batch_parameters={"dataframe": df})
    return batch.validate(suite)

# Function to define the Great Expectations suite for the gold cambio data
def _suite_gold_cambio() -> gx.ExpectationSuite:
    suite = gx.ExpectationSuite(name="suite_gold_cambio")

    colunas_esperadas = [
        "currency_code_id",
        "bulletin_id",
        "data_publicacao",
        "hora_publicacao",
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
    # Add expectation for the combination of currency_code_id, bulletin_id, data_publicacao, and hora_publicacao to be unique
    suite.add_expectation(
        gx.expectations.ExpectCompoundColumnsToBeUnique(
            column_list=[
                "currency_code_id",
                "bulletin_id",
                "data_publicacao",
                "hora_publicacao",
            ]
        )
    )
    return suite

# Pytest fixture to create a temporary SQLite engine for the gold database
@pytest.fixture
def engine_gold(tmp_path):
    caminho_banco = tmp_path / "gold_test.db"
    engine = sa.create_engine(f"sqlite:///{caminho_banco}")
    yield engine
    engine.dispose()

# Test function to validate the processing of gold data with Great Expectations
def test_process_gold_data_valida_com_gx(monkeypatch, engine_gold):
    class SQLiteInsertAdapter:
        def __init__(self, table):
            self.table = table
            self.statement = None

        # Initialize the statement as None
        @property
        def excluded(self):
            return self.statement.excluded

        # Define the from_select method to create an insert statement from a select query
        def from_select(self, columns, query):
            self.statement = sqlite_insert(self.table).from_select(
                columns,
                query.where(sa.true()),
            )
            return self
        
        # Define the on_conflict_do_update method to handle conflict resolution
        def on_conflict_do_update(self, **kwargs):
            return self.statement.on_conflict_do_update(**kwargs)

    # Patch the insert method in processamento_gold to use the SQLiteInsertAdapter
    monkeypatch.setattr(
        processamento_gold,
        "_database_engine",
        lambda: engine_gold,
    )
    monkeypatch.setattr(
        processamento_gold,
        "insert",
        SQLiteInsertAdapter,
    )

    # Create all tables defined in the silver metadata within the gold engine
    silver.metadata.create_all(engine_gold)

    with engine_gold.begin() as conn:
        conn.execute(
            silver.insert(),
            [
                {
                    "currency_code_id": 1,
                    "bulletin_id": 1,
                    "datahoracotacao": datetime(2026, 12, 15, 10, 2, 11),
                    "cotacao_compra": 5.4123,
                    "cotacao_venda": 5.4130,
                    "variacao_compra": 0.0,
                    "variacao_venda": 0.0,
                    "variacao_pct_compra": 0.0,
                    "variacao_pct_venda": 0.0,
                },
                {
                    "currency_code_id": 1,
                    "bulletin_id": 2,
                    "datahoracotacao": datetime(2026, 12, 15, 13, 1, 5),
                    "cotacao_compra": 5.4500,
                    "cotacao_venda": 5.4510,
                    "variacao_compra": 0.04,
                    "variacao_venda": 0.04,
                    "variacao_pct_compra": 0.70,
                    "variacao_pct_venda": 0.70,
                },
            ],
        )

    processamento_gold.process_gold_data()

    with engine_gold.connect() as conn:
        df_gold = pd.read_sql(
            sa.text("SELECT * FROM gold_cambio"),
            conn,
        )

    # Print the contents of the gold DataFrame for debugging purposes
    assert len(df_gold) == 2
    assert sorted(df_gold["cotacao_compra"].astype(float).tolist()) == [5.41, 5.45]
    assert sorted(df_gold["cotacao_venda"].astype(float).tolist()) == [5.41, 5.45]

    # Validate the gold DataFrame against the Great Expectations suite
    context = gx.get_context(mode="ephemeral")
    resultado_gx = _validar_dataframe_gx(
        df_gold,
        _suite_gold_cambio(),
        context,
    )

    # Extract the types of failed expectations for reporting purposes
    falhas = [
        resultado.expectation_config.type
        for resultado in resultado_gx.results
        if not resultado.success
    ]
    assert resultado_gx.success, f"Falhas nas expectativas Gold: {falhas}"
