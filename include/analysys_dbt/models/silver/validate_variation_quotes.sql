-- validate quotes in silver lake by checking for inconsistencies 
SELECT 
cd.currency_code,
bd.bulletin_type,
s.datahoracotacao,
s.cotacao_compra,
s.cotacao_venda
FROM {{ source('silver', 'silver_cambio') }} s
LEFT JOIN {{ source('silver', 'bulletin_dimension') }} bd
ON s.bulletin_id = bd.bulletin_id
LEFT JOIN {{ source('silver', 'currency_dimension') }} cd
ON s.currency_code_id = cd.currency_code_id
