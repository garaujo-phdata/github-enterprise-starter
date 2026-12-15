-- Deploys the demo objects. Safe to re-run: nothing is dropped, rows are merged by key.
-- Variables (passed by the workflow with -D): db, schema. Both must already exist (see README).
-- Every identifier is fully qualified, so the session's active database/schema is never relied on.

-- Prerequisite check: refuse to touch same-named objects that this example does not own.
EXECUTE IMMEDIATE $$
DECLARE
    not_ours EXCEPTION (-20000, 'deploy refused: DEMO_SALES or DEMO_SALES_BY_UNIT exists without the phdata-demo:snowflake-cd comment');
    foreign_objects NUMBER;
BEGIN
    SELECT COUNT(*) INTO :foreign_objects FROM <% db %>.INFORMATION_SCHEMA.TABLES
    WHERE table_schema = UPPER('<% schema %>')
      AND table_name IN ('DEMO_SALES', 'DEMO_SALES_BY_UNIT')
      AND COALESCE(comment, '') NOT LIKE 'phdata-demo:snowflake-cd%';
    IF (foreign_objects > 0) THEN RAISE not_ours; END IF;
END;
$$;

CREATE TABLE IF NOT EXISTS <% db %>.<% schema %>.DEMO_SALES (
    reporting_period DATE          NOT NULL,
    business_unit    VARCHAR(50)   NOT NULL,
    transactions     NUMBER(10, 0) NOT NULL,
    revenue          NUMBER(12, 2) NOT NULL
)
COMMENT = 'phdata-demo:snowflake-cd (synthetic data, safe to drop)';

-- Fixed synthetic rows, merged on (reporting_period, business_unit).
MERGE INTO <% db %>.<% schema %>.DEMO_SALES AS t
USING (
    SELECT * FROM VALUES
        ('2025-01-01'::DATE, 'Retail',     100, 12000.00),
        ('2025-01-01'::DATE, 'Wholesale',   40, 30000.00),
        ('2025-02-01'::DATE, 'Retail',     120, 14400.00),
        ('2025-02-01'::DATE, 'Wholesale',   50, 37500.00)
        AS v (reporting_period, business_unit, transactions, revenue)
) AS s
ON t.reporting_period = s.reporting_period AND t.business_unit = s.business_unit
WHEN MATCHED THEN UPDATE SET transactions = s.transactions, revenue = s.revenue
WHEN NOT MATCHED THEN INSERT (reporting_period, business_unit, transactions, revenue)
    VALUES (s.reporting_period, s.business_unit, s.transactions, s.revenue);

-- The controlled update: a view is replaced in place from its version-controlled definition.
-- To demonstrate a change, edit this definition in a pull request and redeploy.
CREATE OR REPLACE VIEW <% db %>.<% schema %>.DEMO_SALES_BY_UNIT
    COMMENT = 'phdata-demo:snowflake-cd'
AS
SELECT
    business_unit,
    SUM(transactions) AS total_transactions,
    SUM(revenue)      AS total_revenue
FROM <% db %>.<% schema %>.DEMO_SALES
GROUP BY business_unit;
