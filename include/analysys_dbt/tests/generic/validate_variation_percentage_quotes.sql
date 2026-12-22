-- Test for validating variation percentage in quotes
{% test variacao_cotacao(
    model,
    column_name,
    coluna_particao='currency_code',
    coluna_data='datahoracotacao',
    limite=0.2
) %}

    {{ validar_variacao_cotacao(
        model=model,
        coluna_valor=column_name,
        coluna_particao=coluna_particao,
        coluna_data=coluna_data,
        limite=limite
    ) }}

{% endtest %}