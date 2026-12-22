-- Analysis: Variation per Currency
-- Description: This analysis calculates the variation of quotes per currency, including the average, minimum, and maximum values for both buying and selling rates.
SELECT
    currency_code,

    COUNT(*) AS quantidade_cotacoes,

    ROUND(AVG(cotacao_compra)::numeric, 4)
        AS media_cotacao_compra,

    ROUND(AVG(cotacao_venda)::numeric, 4)
        AS media_cotacao_venda,

    MIN(cotacao_venda) AS menor_cotacao_venda,

    MAX(cotacao_venda) AS maior_cotacao_venda

FROM {{ ref('validate_variation_quotes') }}

GROUP BY currency_code

ORDER BY currency_code;