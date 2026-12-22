-- Collect the greatest closed quote by currency from the gold layer
WITH ranked_quotes AS (
    SELECT
        gc.currency_code_id,
        gc.bulletin_id,
        gc.data_publicacao,
        gc.hora_publicacao,
        gc.cotacao_venda,
        ROW_NUMBER() OVER (
            PARTITION BY gc.currency_code_id
            ORDER BY gc.cotacao_venda DESC,
                     gc.data_publicacao DESC,
                     gc.hora_publicacao DESC
        ) AS rn
    FROM {{ source('gold', 'gold_cambio') }} gc
),
final_joined_result AS (
    SELECT
        rq.currency_code_id,
        cd.currency_code,
        rq.bulletin_id,
        bd.bulletin_type,
        rq.data_publicacao,
        rq.hora_publicacao,
        rq.cotacao_venda
    FROM ranked_quotes rq
    JOIN {{ source('silver', 'currency_dimension') }} cd
      ON cd.currency_code_id = rq.currency_code_id
    JOIN {{ source('silver', 'bulletin_dimension') }} bd
      ON bd.bulletin_id = rq.bulletin_id
    WHERE rq.rn = 1
)
SELECT * FROM final_joined_result
ORDER BY currency_code
