WITH mean_euro_venda_2025 AS(
    SELECT cotacao_venda, datahoracotacao FROM {{ source('silver', 'silver_cambio') }} s
    JOIN {{ source('silver', 'currency_dimension') }} c USING (currency_code_id)
    WHERE c.currency_code = 'EUR'
)

SELECT AVG(cotacao_venda) as Valor_media FROM mean_euro_venda_2025
WHERE EXTRACT(YEAR FROM datahoracotacao) = 2025
