# Snowflake test report
Run at 2026-11-25 11:41:48. Passed 32 of 32.

| Result | Test | Detail |
|---|---|---|
| PASS | Trap1 plain NUMBER rounds 12.75 to 13 |  |
| PASS | Trap1 NUMBER(18,4) keeps 12.7500 |  |
| PASS | Trap2 DATE drops the time part |  |
| PASS | Trap2 TIMESTAMP_NTZ(0) keeps the time part |  |
| PASS | Trap3 empty string is NOT NULL |  |
| PASS | Trap3 NULLIF(TRIM(x),'') converts blanks to NULL |  |
| PASS | Trap4 'A' || NULL is NULL |  |
| PASS | Trap4 CONCAT_WS does NOT skip NULLs (returns NULL) |  |
| PASS | Trap4 ARRAY_TO_STRING(ARRAY_CONSTRUCT_COMPACT()) skips NULLs |  |
| PASS | Trap4 COALESCE concat keeps 'A' |  |
| PASS | Trap5 CHAR(5) is not blank-padded |  |
| PASS | NVL |  |
| PASS | NVL2 |  |
| PASS | DECODE |  |
| PASS | SYSDATE() returns a value |  |
| PASS | DATE_TRUNC month |  |
| PASS | DATEADD day |  |
| PASS | DATEDIFF counts boundaries (23:59 to 00:01 next day = 1) |  |
| PASS | SELECT without FROM (DUAL replacement) |  |
| PASS | MINUS works |  |
| PASS | QUALIFY ROW_NUMBER replaces ROWNUM |  |
| PASS | LISTAGG |  |
| PASS | seq.NEXTVAL syntax |  |
| PASS | MERGE with duplicate source keys errors by default |  |
| PASS | Procedure good batch returns OK |  |
| PASS | Latest duplicate wins (order 1 = 13.0000) |  |
| PASS | Procedure bad batch returns FAILED |  |
| PASS | Bad batch was rolled back (no RUN2 rows) |  |
| PASS | Good batch rows are untouched after rollback |  |
| PASS | Row hash equals independent Python MD5 |  |
| PASS | Hash uses NULL marker (NULL customer differs from empty) |  |
| PASS | Diff query finds exactly 3 problems (mismatch, missing in SF, missing in Oracle) |  |