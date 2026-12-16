{# Drops exactly the three demo objects, by name, in the target schema. Never drops a schema or database.
   An object is dropped only if its comment starts with the `phdata-demo:dbt-cd` marker (set by
   persist_docs from the descriptions); a same-named object owned by someone else makes the run fail.
   Run: dbt run-operation cleanup_demo_objects #}
{% macro cleanup_demo_objects() %}
    {% set names = ['SALES_BY_UNIT', 'STG_SALES', 'RAW_SALES'] %}
    {% if execute %}
        {% set found = run_query(
            "select table_name, table_type, coalesce(comment, '') as comment from "
            ~ target.database ~ ".information_schema.tables where table_schema = upper('"
            ~ target.schema ~ "') and table_name in ('SALES_BY_UNIT', 'STG_SALES', 'RAW_SALES')"
        ) %}
        {% for row in found.rows %}
            {% if not row['COMMENT'].startswith('phdata-demo:dbt-cd') %}
                {{ exceptions.raise_compiler_error("cleanup refused: " ~ row['TABLE_NAME'] ~ " lacks the phdata-demo:dbt-cd comment") }}
            {% endif %}
        {% endfor %}
        {% for row in found.rows %}
            {% set kind = 'view' if row['TABLE_TYPE'] == 'VIEW' else 'table' %}
            {% do run_query("drop " ~ kind ~ " if exists " ~ target.database ~ "." ~ target.schema ~ "." ~ row['TABLE_NAME']) %}
            {{ log("dropped " ~ kind ~ " " ~ row['TABLE_NAME'], info=True) }}
        {% endfor %}
    {% endif %}
{% endmacro %}
