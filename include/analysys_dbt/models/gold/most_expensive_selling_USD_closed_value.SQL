    WITH gold_structure AS (
        SELECT 
        gc.currency_code_id, 
        gc.bulletin_id, 
        gc.data_publicacao, gc.cotacao_venda
        cd.currency_code,
        b.bulletin_type
        FROM {{ source('gold', 'gold_cambio') }} gc
        LEFT JOIN {{ source('gold', 'currency_dimension') }} as cd
        ON cd.currency_code_id = gc.currency_code_id
        LEFT JOIN {{ source('gold', 'bulletin') }} as b
        ON b.bulletin_id = gc.bulletin_id
    )
    WITH filtered_applied_gold AS (
        SELECT *
        FROM gold_structure
        WHERE cd.currency_code = 'USD'
        AND b.bulletin_id = 3
    )

    SELECT 
    DATA_PUBLICACAO,
    CURRENCY_CODE,
    greatest(cotacao_venda) as maior_valor_venda
    BULLETIN_TYPE
    FROM filtered_applied_gold

