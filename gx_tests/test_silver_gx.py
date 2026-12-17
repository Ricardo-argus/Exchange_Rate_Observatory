#test processamento moeda script functions
import great_expectations as gx
import numpy as np
import pandas as pd

from include.scripts.processamento_moeda import _calculate_variations

def _validar_df(df: pd.DataFrame, suite: gx.ExpectationSuite):
    context = gx.get_context()
    ds = context.data_sources.add_pandas("pandas_ds")
    asset = ds.add_dataframe_asset("silver_asset")
    batch_def = asset.add_batch_definition_whole_dataframe("full_batch")
    batch = batch_def.get_batch( batch_parameters={"dataframe": df})
    return batch.validate(expectation_suite=suite)

def test_calculate_variations():
    entrada = pd.DataFrame({
        "cotacao_compra": [5.00, 5.10, 5.05],
        "cotacao_venda": [5.02, 5.12, 5.07],
        "datahoracotacao": pd.to_datetime([
            "2026-12-10 10:00:00",
            "2026-12-10 11:00:00",
            "2026-12-10 12:00:00",
        ]),
        "tipoboletim": ["ABERTURA", "INTERMEDIARIO", "FECHAMENTO"],
    })
    
    # Call the function from processamento_moeda (replace with actual function name)
    resultado = _calculate_variations(entrada)
    
    # Assertions to check the expected behavior
    assert not resultado.empty
    assert set(resultado["moeda"]) == {"USD", "EUR", "BRL"}
    assert all(isinstance(valor, (int, float)) for valor in resultado["valor"])

    assert not np.any(pd.isna(resultado["valor"]))

    suite = gx.ExpectationSuite(name = "suite_variacoes_silver")
    colunas_esoeradas = [
        "cotacao_compra",
        "cotacao_venda",
        "datahoracotacao",
        "tipoboletim",
        "variacao_compra",
        "variacao_venda",
        "variacao_pct_compra",
        "variacao_pct_venda",
    ]
    for col in colunas_esoeradas:
        suite.add_expectation(gx.expectations.expect_column_to_exist(column=col))
        suite.add_expectation(gx.expectations.expect_column_values_to_not_be_null(column=col))

    #first line quote should retrieve 0
    suite.add_expectation(
        gx.expectations.expect_column_values_to_be_in_set(
        column="variacao_compra",
        value_set=[0],
        ).with_row_condition(row_condition="variacao_compra == 5.0")
    )

    resultado = _validar_df(resultado, suite)
    assert resultado.success, [r.expectation_config for r in resultado.results if not r.success]


def test_silver_processamento_moeda(engine_teste, suite_silver_final):

    df_silver = pd.read_sql("SELECT * FROM silver_cambio", engine_teste)

    assert not df_silver.empty, "Silver table is empty"
    resultado = _validar_df(df_silver, suite_silver_final)
    assert resultado.success, [r.expectation_config for r in resultado.results if not r.success]
    
