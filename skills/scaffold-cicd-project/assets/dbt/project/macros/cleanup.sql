{# Guards for the three demo objects (SALES_BY_UNIT, STG_SALES, RAW_SALES) in the target schema.
   An object is "ours" only if its comment starts with the `phdata-demo:dbt-cd` marker, which
   persist_docs sets from the descriptions. The marker is a safety check against same-named objects,
   not an access control: whoever can comment on an object can set it.

   dbt build replaces same-named objects, so check_target_schema runs BEFORE deploy and refuses if any
   of the three exists without the marker. cleanup_demo_objects drops them, all or nothing, and never
   drops a schema or database.
   Run: dbt run-operation check_target_schema   |   dbt run-operation cleanup_demo_objects #}

{% macro _demo_objects(drop) %}
    {# database and schema are interpolated into SQL: accept plain unquoted identifiers only #}
    {% for value in [target.database, target.schema] %}
        {% if not modules.re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', value) %}
            {{ exceptions.raise_compiler_error("refused: database and schema must be unquoted identifiers, got '" ~ value ~ "'") }}
        {% endif %}
    {% endfor %}
    {% set found = run_query(
        "select table_name, table_type, coalesce(comment, '') as comment from "
        ~ target.database ~ ".information_schema.tables where table_schema = upper('"
        ~ target.schema ~ "') and table_name in ('SALES_BY_UNIT', 'STG_SALES', 'RAW_SALES')"
    ) %}
    {# Check every object first, so a refusal drops nothing. #}
    {% for row in found.rows %}
        {% if not row['COMMENT'].startswith('phdata-demo:dbt-cd') %}
            {{ exceptions.raise_compiler_error("refused: " ~ row['TABLE_NAME'] ~ " exists in " ~ target.schema ~ " without the phdata-demo:dbt-cd comment") }}
        {% endif %}
        {% if row['TABLE_TYPE'] not in ['BASE TABLE', 'VIEW'] %}
            {{ exceptions.raise_compiler_error("refused: " ~ row['TABLE_NAME'] ~ " is a " ~ row['TABLE_TYPE'] ~ ", expected a table or view") }}
        {% endif %}
    {% endfor %}
    {% if not drop %}
        {{ log("target schema ok: " ~ (found.rows | length) ~ " existing demo object(s), all owned by this project", info=True) }}
    {% else %}
        {% for row in found.rows %}
            {% set kind = 'view' if row['TABLE_TYPE'] == 'VIEW' else 'table' %}
            {% do run_query("drop " ~ kind ~ " if exists " ~ target.database ~ "." ~ target.schema ~ "." ~ row['TABLE_NAME']) %}
            {{ log("dropped " ~ kind ~ " " ~ row['TABLE_NAME'], info=True) }}
        {% else %}
            {{ log("nothing to clean up", info=True) }}
        {% endfor %}
    {% endif %}
{% endmacro %}

{% macro check_target_schema() %}
    {% if execute %}{{ _demo_objects(false) }}{% endif %}
{% endmacro %}

{% macro cleanup_demo_objects() %}
    {% if execute %}{{ _demo_objects(true) }}{% endif %}
{% endmacro %}
