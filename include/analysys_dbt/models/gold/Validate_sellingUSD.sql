SELECT
    data_publicacao,
    cotacao_venda_dol,
    {{validate_variation('cotacao_venda_dol')}} as exceeded_20pct
FROM {{ source('gold_dol_euro', 'cambio_eur_usd') }}