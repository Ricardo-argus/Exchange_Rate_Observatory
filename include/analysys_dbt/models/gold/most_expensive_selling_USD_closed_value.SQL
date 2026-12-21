WITH usd_quotes AS (
    SELECT
        gc.currency_code_id,
        gc.bulletin_id,
        gc.data_publicacao,
        gc.hora_publicacao,
        gc.cotacao_venda,
        cd.currency_code,
        bd.bulletin_type
    FROM {{ source('gold', 'gold_cambio') }} gc
    JOIN {{ source('silver', 'currency_dimension') }} cd
      ON cd.currency_code_id = gc.currency_code_id
    JOIN {{ source('silver', 'bulletin_dimension') }} bd
      ON bd.bulletin_id = gc.bulletin_id
    WHERE cd.currency_code = 'USD'
),
ranked_quotes AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            ORDER BY cotacao_venda DESC,
                     data_publicacao DESC,
                     hora_publicacao DESC
        ) AS rn
    FROM usd_quotes
)

SELECT
    currency_code,
    bulletin_type,
    data_publicacao,
    hora_publicacao,
    cotacao_venda AS maior_valor_venda
FROM ranked_quotes
WHERE rn = 1

