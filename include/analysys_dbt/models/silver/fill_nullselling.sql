SELECT {{null_prices('cotacao_venda', 0)}}
FROM {{source('silver', 'silver_cambio')}} s
JOIN {{source('silver', 'currency_dimension')}} c USING (currency_code_id)
WHERE c.currency_code = 'USD'