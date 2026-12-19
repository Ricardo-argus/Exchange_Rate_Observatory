{% macro validate_variation(column_name, threshold=0.2) %}
    case
        when lag({{ column_name }}) over (order by data_publicacao) is null
            then false
        when lag({{ column_name }}) over (order by data_publicacao) = 0
            then false
        else (
            abs({{ column_name }} - lag({{ column_name }}) over (order by data_publicacao))
            / abs(lag({{ column_name }}) over (order by data_publicacao))
        ) > {{ threshold }}
    end
{% endmacro %}