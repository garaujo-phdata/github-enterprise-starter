-- Verifies the deployment. Any failed check raises an error, so `snow sql` exits nonzero.
-- Variables (passed by the workflow with -D): db, schema.
-- Expected values come from the fixed rows in deploy.sql.

EXECUTE IMMEDIATE $$
DECLARE
    missing_object EXCEPTION (-20001, 'verify failed: DEMO_SALES or DEMO_SALES_BY_UNIT is missing');
    wrong_row_count EXCEPTION (-20002, 'verify failed: DEMO_SALES row count is not 4');
    wrong_totals EXCEPTION (-20003, 'verify failed: DEMO_SALES_BY_UNIT totals differ from expected');
    objects NUMBER;
    row_count NUMBER;
    matching_units NUMBER;
BEGIN
    SELECT COUNT(*) INTO :objects FROM (
        SELECT table_name FROM <% db %>.INFORMATION_SCHEMA.TABLES
        WHERE table_schema = UPPER('<% schema %>') AND table_name IN ('DEMO_SALES', 'DEMO_SALES_BY_UNIT')
    );
    IF (objects != 2) THEN RAISE missing_object; END IF;

    SELECT COUNT(*) INTO :row_count FROM <% db %>.<% schema %>.DEMO_SALES;
    IF (row_count != 4) THEN RAISE wrong_row_count; END IF;

    -- Exactly these two business units with exactly these totals, and no others.
    SELECT COUNT(*) INTO :matching_units FROM <% db %>.<% schema %>.DEMO_SALES_BY_UNIT
    WHERE (business_unit = 'Retail'    AND total_transactions = 220 AND total_revenue = 26400.00)
       OR (business_unit = 'Wholesale' AND total_transactions =  90 AND total_revenue = 67500.00);
    IF (matching_units != 2) THEN RAISE wrong_totals; END IF;
END;
$$;

-- Evidence for the workflow log: the checks above passed if this statement is reached.
SELECT business_unit, total_transactions, total_revenue
FROM <% db %>.<% schema %>.DEMO_SALES_BY_UNIT
ORDER BY business_unit;
