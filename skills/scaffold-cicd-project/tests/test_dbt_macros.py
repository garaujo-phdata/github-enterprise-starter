"""Behaviour of the dbt guard and cleanup macros, rendered offline with Jinja and a stubbed warehouse.

This is NOT a Snowflake test: `run_query` is a fake and no SQL is executed. It proves the macro's logic
(what it refuses, what it drops, in what order); only a real run proves the SQL is accepted by Snowflake.
"""

import re
from types import SimpleNamespace

import pytest
from conftest import require

OURS = "phdata-demo:dbt-cd Synthetic"


class Refused(Exception):
    pass


def run_macro(render_dir, macro, rows, database="DEMO_DB", schema="DEMO_SCHEMA"):
    jinja2 = pytest.importorskip("jinja2")
    source = (render_dir / "dbt/macros/cleanup.sql").read_text()
    queries, logs = [], []

    def run_query(sql):
        queries.append(sql)
        if sql.lstrip().startswith("select"):
            return SimpleNamespace(
                rows=[dict(zip(("TABLE_NAME", "TABLE_TYPE", "COMMENT"), r, strict=True)) for r in rows]
            )
        return None

    def raise_compiler_error(message):
        raise Refused(message)

    env = jinja2.Environment(extensions=["jinja2.ext.do"], undefined=jinja2.StrictUndefined)
    template = env.from_string(source + "{{ " + macro + "() }}")
    template.render(
        execute=True,
        target=SimpleNamespace(database=database, schema=schema),
        run_query=run_query,
        exceptions=SimpleNamespace(raise_compiler_error=raise_compiler_error),
        modules=SimpleNamespace(re=re),
        log=lambda message, info=False: logs.append(message) or "",
    )
    drops = [q for q in queries if q.startswith("drop ")]
    return drops, logs, queries


def test_cleanup_drops_only_owned_objects_by_exact_name(render):
    require("yaml")
    out = render("dbt")
    rows = [("SALES_BY_UNIT", "BASE TABLE", OURS), ("STG_SALES", "VIEW", OURS), ("RAW_SALES", "BASE TABLE", OURS)]
    drops, _, queries = run_macro(out, "cleanup_demo_objects", rows)
    assert drops == [
        "drop table if exists DEMO_DB.DEMO_SCHEMA.SALES_BY_UNIT",
        "drop view if exists DEMO_DB.DEMO_SCHEMA.STG_SALES",
        "drop table if exists DEMO_DB.DEMO_SCHEMA.RAW_SALES",
    ]
    assert not any(re.search(r"drop\s+(schema|database)", q, re.I) for q in queries)


def test_cleanup_is_all_or_nothing_when_one_object_is_foreign(render):
    out = render("dbt")
    rows = [("SALES_BY_UNIT", "BASE TABLE", OURS), ("STG_SALES", "VIEW", "someone else's view")]
    with pytest.raises(Refused, match="STG_SALES exists in DEMO_SCHEMA without the phdata-demo:dbt-cd comment"):
        run_macro(out, "cleanup_demo_objects", rows)


def test_cleanup_refuses_an_object_without_any_comment(render):
    with pytest.raises(Refused, match="without"):
        run_macro(render("dbt"), "cleanup_demo_objects", [("RAW_SALES", "BASE TABLE", "")])


def test_cleanup_refuses_unexpected_object_types(render):
    with pytest.raises(Refused, match="expected a table or view"):
        run_macro(render("dbt"), "cleanup_demo_objects", [("RAW_SALES", "EXTERNAL TABLE", OURS)])


def test_cleanup_of_an_empty_schema_is_a_no_op(render):
    drops, logs, _ = run_macro(render("dbt"), "cleanup_demo_objects", [])
    assert drops == [] and logs == ["nothing to clean up"]


@pytest.mark.parametrize(
    ("database", "schema"),
    [("DEMO_DB", "x; drop database y"), ("DEMO_DB", 'a"b'), ("a.b", "S"), ("DEMO_DB", "1abc"), ("DEMO_DB", "")],
)
@pytest.mark.parametrize("macro", ["cleanup_demo_objects", "check_target_schema"])
def test_non_identifier_target_names_are_refused_before_any_sql(render, macro, database, schema):
    out = render("dbt")
    queries = []
    with pytest.raises(Refused, match="unquoted identifiers"):
        _, _, queries = run_macro(out, macro, [], database=database, schema=schema)
    assert queries == []


def test_deploy_guard_refuses_a_foreign_object_that_dbt_build_would_replace(render):
    with pytest.raises(Refused, match="SALES_BY_UNIT exists in DEMO_SCHEMA without"):
        run_macro(render("dbt"), "check_target_schema", [("SALES_BY_UNIT", "BASE TABLE", "")])


def test_deploy_guard_allows_first_and_repeat_deployments_and_never_drops(render):
    out = render("dbt")
    for rows in ([], [("SALES_BY_UNIT", "BASE TABLE", OURS), ("STG_SALES", "VIEW", OURS)]):
        drops, logs, _ = run_macro(out, "check_target_schema", rows)
        assert drops == [] and "target schema ok" in logs[0]


def test_workflow_runs_the_guard_before_building_and_token_is_a_dbt_secret(render):
    out = render("dbt")
    workflow = (out / ".github/workflows/deploy-dbt.yml").read_text()
    assert workflow.index("run: dbt run-operation check_target_schema") < workflow.index("run: dbt build")
    assert "DBT_ENV_SECRET_SNOWFLAKE_TOKEN" in (out / "dbt/profiles.yml").read_text()
    assert "env_var('SNOWFLAKE_TOKEN'" not in (out / "dbt/profiles.yml").read_text()
