-- Removes only the two demo objects, by exact name. Never drops a database or schema.
-- Variables (passed by the workflow with -D): db, schema.
-- Prerequisite check: an object is dropped only if it carries this example's marker comment,
-- so a same-named object created by someone else is left alone and the run fails.

EXECUTE IMMEDIATE $$
DECLARE
    not_ours EXCEPTION (-20010, 'cleanup refused: DEMO_SALES or DEMO_SALES_BY_UNIT lacks the phdata-demo:snowflake-cd comment');
    foreign_objects NUMBER;
BEGIN
    SELECT COUNT(*) INTO :foreign_objects FROM <% db %>.INFORMATION_SCHEMA.TABLES
    WHERE table_schema = UPPER('<% schema %>')
      AND table_name IN ('DEMO_SALES', 'DEMO_SALES_BY_UNIT')
      AND COALESCE(comment, '') NOT LIKE 'phdata-demo:snowflake-cd%';
    IF (foreign_objects > 0) THEN RAISE not_ours; END IF;
END;
$$;

DROP VIEW IF EXISTS <% db %>.<% schema %>.DEMO_SALES_BY_UNIT;
DROP TABLE IF EXISTS <% db %>.<% schema %>.DEMO_SALES;
