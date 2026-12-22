-- Macro for validating variation percentage in quotes
{% macro validar_variacao_cotacao(
    model,
    coluna_valor,
    coluna_particao='currency_code',
    coluna_data='datahoracotacao',
    limite=0.2
) %}

WITH cotacoes AS (

    SELECT
        *,
        LAG({{ coluna_valor }}) OVER (
            PARTITION BY {{ coluna_particao }}
            ORDER BY {{ coluna_data }}
        ) AS cotacao_anterior

    FROM {{ model }}

),

validacao AS (

    SELECT
        *,
        ABS(
            ({{ coluna_valor }} - cotacao_anterior)
            / NULLIF(cotacao_anterior, 0)
        ) AS variacao_percentual

    FROM cotacoes

)

SELECT *
FROM validacao
WHERE variacao_percentual > {{ limite }}

{% endmacro %}