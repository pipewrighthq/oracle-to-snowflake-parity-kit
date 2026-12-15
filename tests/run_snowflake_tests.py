"""
Snowflake test runner for the Pipewright Oracle to Snowflake Parity Kit.

Runs every Snowflake-side claim in the sample chapter against YOUR trial account
using fake data only, then writes reports/snowflake_test_report.md.

Credentials: NEVER put them in this folder (it may be synced or committed).
Create the file  C:\\Users\\<you>\\.playbook.env  (outside any synced or committed folder) with lines like:
    SNOWFLAKE_ACCOUNT=orgname-accountname
    SNOWFLAKE_USER=PLAYBOOK_TEST_USER
    SNOWFLAKE_PASSWORD=...            (or a programmatic access token)
    SNOWFLAKE_ROLE=PLAYBOOK_TEST_ROLE
    SNOWFLAKE_WAREHOUSE=PLAYBOOK_WH
Optional instead of password (key-pair login):
    SNOWFLAKE_PRIVATE_KEY_FILE=C:\\Users\\<you>\\.ssh\\snowflake_key.p8
    SNOWFLAKE_PRIVATE_KEY_PASSPHRASE=...
"""
import hashlib
import os
import sys
import datetime
import warnings

warnings.filterwarnings("ignore", category=FutureWarning)
from pathlib import Path

try:
    import snowflake.connector
except ImportError:
    sys.exit("Install the connector first:  pip install snowflake-connector-python")

DB = "PLAYBOOK_TEST"


def load_env():
    path = Path(os.environ.get("PLAYBOOK_ENV_FILE", Path.home() / ".playbook.env"))
    if not path.exists():
        sys.exit(f"Credentials file not found: {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def connect():
    args = dict(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        role=os.environ.get("SNOWFLAKE_ROLE"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE"),
    )
    key_file = os.environ.get("SNOWFLAKE_PRIVATE_KEY_FILE")
    if key_file:
        from cryptography.hazmat.primitives import serialization
        pw = os.environ.get("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE")
        key = serialization.load_pem_private_key(
            Path(key_file).read_bytes(), password=pw.encode() if pw else None
        )
        args["private_key"] = key.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    else:
        args["password"] = os.environ["SNOWFLAKE_PASSWORD"]
    return snowflake.connector.connect(**{k: v for k, v in args.items() if v})


results = []


def record(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  -> {detail}" if detail and not ok else ""))


def one(cur, sql):
    cur.execute(sql)
    return cur.fetchone()[0]


def check(cur, name, sql, expected):
    try:
        got = one(cur, sql)
        record(name, got == expected, f"expected {expected!r}, got {got!r}")
    except Exception as e:  # noqa
        record(name, False, f"error: {e}")


def expect_error(cur, name, sql, contains=None):
    try:
        cur.execute(sql)
        record(name, False, "expected an error but statement succeeded")
    except Exception as e:  # noqa
        ok = contains is None or contains.lower() in str(e).lower()
        record(name, ok, f"unexpected error text: {e}")


PROC = """
CREATE OR REPLACE PROCEDURE etl.load_orders(p_run_id VARCHAR)
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS CALLER
AS
$$
DECLARE
  v_src_count NUMBER DEFAULT 0;
  v_tgt_count NUMBER DEFAULT 0;
  recon_failed EXCEPTION (-20001, 'Row count mismatch between staging and target');
BEGIN
  SELECT COUNT(DISTINCT order_id) INTO :v_src_count
  FROM stg.orders
  WHERE run_id = :p_run_id;

  BEGIN TRANSACTION;

  MERGE INTO dw.orders t
  USING (
    SELECT order_id, customer_id, amount, updated_at
    FROM stg.orders
    WHERE run_id = :p_run_id
    QUALIFY ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY updated_at DESC) = 1
  ) s
  ON t.order_id = s.order_id
  WHEN MATCHED THEN UPDATE SET
    t.customer_id = s.customer_id,
    t.amount      = s.amount,
    t.updated_at  = s.updated_at,
    t.last_run_id = :p_run_id
  WHEN NOT MATCHED THEN INSERT (order_id, customer_id, amount, updated_at, last_run_id)
    VALUES (s.order_id, s.customer_id, s.amount, s.updated_at, :p_run_id);

  SELECT COUNT(*) INTO :v_tgt_count
  FROM dw.orders
  WHERE last_run_id = :p_run_id;

  IF (v_src_count <> v_tgt_count) THEN
    RAISE recon_failed;
  END IF;

  COMMIT;
  RETURN 'OK: ' || v_tgt_count || ' rows';
EXCEPTION
  WHEN recon_failed THEN
    ROLLBACK;
    RETURN 'FAILED: ' || SQLERRM;
  WHEN OTHER THEN
    ROLLBACK;
    RAISE;
END;
$$
"""


def main():
    load_env()
    conn = connect()
    cur = conn.cursor()
    started = datetime.datetime.now()
    try:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS {DB}")
        cur.execute(f"USE DATABASE {DB}")
        for s in ("stg", "dw", "etl", "recon", "scratch"):
            cur.execute(f"CREATE OR REPLACE SCHEMA {s}")
        cur.execute("USE SCHEMA scratch")

        # ---- Five silent traps ----
        cur.execute("CREATE OR REPLACE TABLE t_num (a NUMBER, b NUMBER(18,4))")
        cur.execute("INSERT INTO t_num VALUES (12.75, 12.75)")
        check(cur, "Trap1 plain NUMBER rounds 12.75 to 13", "SELECT a FROM t_num", 13)
        check(cur, "Trap1 NUMBER(18,4) keeps 12.7500", "SELECT b::VARCHAR FROM t_num", "12.7500")

        check(cur, "Trap2 DATE drops the time part",
              "SELECT TO_VARCHAR('2026-01-05 13:45:10'::TIMESTAMP_NTZ::DATE::TIMESTAMP_NTZ, 'HH24:MI:SS')",
              "00:00:00")
        check(cur, "Trap2 TIMESTAMP_NTZ(0) keeps the time part",
              "SELECT TO_VARCHAR('2026-01-05 13:45:10'::TIMESTAMP_NTZ(0), 'HH24:MI:SS')",
              "13:45:10")

        check(cur, "Trap3 empty string is NOT NULL", "SELECT ('' IS NULL)", False)
        check(cur, "Trap3 NULLIF(TRIM(x),'') converts blanks to NULL", "SELECT (NULLIF(TRIM('  '), '') IS NULL)", True)

        check(cur, "Trap4 'A' || NULL is NULL", "SELECT (('A' || NULL) IS NULL)", True)
        check(cur, "Trap4 CONCAT_WS does NOT skip NULLs (returns NULL)", "SELECT (CONCAT_WS('', 'A', NULL) IS NULL)", True)
        check(cur, "Trap4 ARRAY_TO_STRING(ARRAY_CONSTRUCT_COMPACT()) skips NULLs",
              "SELECT ARRAY_TO_STRING(ARRAY_CONSTRUCT_COMPACT('A', NULL, 'B'), ',')", "A,B")
        check(cur, "Trap4 COALESCE concat keeps 'A'", "SELECT COALESCE('A','') || COALESCE(NULL,'')", "A")

        cur.execute("CREATE OR REPLACE TABLE t_char (c CHAR(5))")
        cur.execute("INSERT INTO t_char VALUES ('ab')")
        check(cur, "Trap5 CHAR(5) is not blank-padded", "SELECT LENGTH(c) FROM t_char", 2)

        # ---- Syntax cheat sheet ----
        check(cur, "NVL", "SELECT NVL(NULL, 'x')", "x")
        check(cur, "NVL2", "SELECT NVL2(NULL, 'a', 'b')", "b")
        check(cur, "DECODE", "SELECT DECODE(2, 1,'one', 2,'two', 'other')", "two")
        check(cur, "SYSDATE() returns a value", "SELECT (SYSDATE() IS NOT NULL)", True)
        check(cur, "DATE_TRUNC month", "SELECT TO_VARCHAR(DATE_TRUNC('MONTH', '2026-03-17'::DATE))", "2026-03-01")
        check(cur, "DATEADD day", "SELECT TO_VARCHAR(DATEADD('day', 1, '2026-03-17'::DATE))", "2026-03-18")
        check(cur, "DATEDIFF counts boundaries (23:59 to 00:01 next day = 1)",
              "SELECT DATEDIFF('day', '2026-03-17 23:59:00'::TIMESTAMP_NTZ, '2026-03-18 00:01:00'::TIMESTAMP_NTZ)", 1)
        check(cur, "SELECT without FROM (DUAL replacement)", "SELECT 1", 1)
        check(cur, "MINUS works",
              "SELECT COUNT(*) FROM (SELECT 1 AS x UNION ALL SELECT 2 MINUS SELECT 2)", 1)
        check(cur, "QUALIFY ROW_NUMBER replaces ROWNUM",
              "SELECT COUNT(*) FROM (SELECT x FROM (SELECT 1 AS x UNION ALL SELECT 2 UNION ALL SELECT 3) QUALIFY ROW_NUMBER() OVER (ORDER BY x) <= 2)", 2)
        check(cur, "LISTAGG", "SELECT LISTAGG(x, ',') WITHIN GROUP (ORDER BY x) FROM (SELECT 'a' AS x UNION ALL SELECT 'b')", "a,b")
        cur.execute("CREATE OR REPLACE SEQUENCE seq_t")
        check(cur, "seq.NEXTVAL syntax", "SELECT seq_t.NEXTVAL", 1)

        # ---- MERGE non-deterministic behaviour ----
        cur.execute("CREATE OR REPLACE TABLE m_t (id NUMBER, v VARCHAR)")
        cur.execute("INSERT INTO m_t VALUES (1,'old')")
        cur.execute("CREATE OR REPLACE TABLE m_s (id NUMBER, v VARCHAR)")
        cur.execute("INSERT INTO m_s VALUES (1,'a'),(1,'b')")
        expect_error(cur, "MERGE with duplicate source keys errors by default",
                     "MERGE INTO m_t t USING m_s s ON t.id = s.id WHEN MATCHED THEN UPDATE SET t.v = s.v",
                     "duplicate row")

        # ---- Safe load procedure ----
        cur.execute("""CREATE OR REPLACE TABLE stg.orders (
            run_id VARCHAR, order_id NUMBER, customer_id NUMBER, amount NUMBER(18,4), updated_at TIMESTAMP_NTZ(0))""")
        cur.execute("""CREATE OR REPLACE TABLE dw.orders (
            order_id NUMBER, customer_id NUMBER, amount NUMBER(18,4), updated_at TIMESTAMP_NTZ(0), last_run_id VARCHAR)""")
        cur.execute(PROC)

        # Good batch: duplicates inside the batch must be de-duplicated
        cur.execute("""INSERT INTO stg.orders VALUES
            ('RUN1', 1, 10, 12.75, '2026-01-05 13:45:10'),
            ('RUN1', 1, 10, 13.00, '2026-01-05 14:00:00'),
            ('RUN1', 2, 11, 99.99, '2026-01-06 09:00:00')""")
        check(cur, "Procedure good batch returns OK", "CALL etl.load_orders('RUN1')", "OK: 2 rows")
        check(cur, "Latest duplicate wins (order 1 = 13.0000)",
              "SELECT amount::VARCHAR FROM dw.orders WHERE order_id = 1", "13.0000")

        # Bad batch: a NULL key makes the counts disagree, so the load must roll back
        cur.execute("""INSERT INTO stg.orders VALUES
            ('RUN2', 3, 12, 5.00, '2026-01-07 10:00:00'),
            ('RUN2', 4, 13, 6.00, '2026-01-07 11:00:00'),
            ('RUN2', NULL, 14, 7.00, '2026-01-07 12:00:00')""")
        got = one(cur, "CALL etl.load_orders('RUN2')")
        record("Procedure bad batch returns FAILED", str(got).startswith("FAILED"), f"got {got!r}")
        check(cur, "Bad batch was rolled back (no RUN2 rows)",
              "SELECT COUNT(*) FROM dw.orders WHERE last_run_id = 'RUN2'", 0)
        check(cur, "Good batch rows are untouched after rollback",
              "SELECT COUNT(*) FROM dw.orders WHERE last_run_id = 'RUN1'", 2)

        # ---- Hash reconciliation: Snowflake hash must equal an independent Python MD5 ----
        cur.execute("CREATE OR REPLACE TABLE recon.h (order_id NUMBER, customer_id NUMBER, amount NUMBER(18,4), updated_at TIMESTAMP_NTZ(0))")
        cur.execute("INSERT INTO recon.h VALUES (1, 10, 12.75, '2026-01-05 13:45:10')")
        expected = hashlib.md5("1|10|12.7500|2026-01-05 13:45:10".encode()).hexdigest()
        sf_hash = """SELECT MD5(
            COALESCE(TO_VARCHAR(order_id),'~')||'|'||
            COALESCE(TO_VARCHAR(customer_id),'~')||'|'||
            COALESCE(TO_VARCHAR(amount,'FM999999990.0000'),'~')||'|'||
            COALESCE(TO_VARCHAR(updated_at,'YYYY-MM-DD HH24:MI:SS'),'~')) FROM recon.h"""
        check(cur, "Row hash equals independent Python MD5", sf_hash, expected)

        # NULL marker keeps columns from shifting
        check(cur, "Hash uses NULL marker (NULL customer differs from empty)",
              "SELECT MD5(COALESCE(TO_VARCHAR(NULL::NUMBER),'~')||'|'||'x') <> MD5(''||'|'||'x')", True)

        # FULL OUTER JOIN diff query finds mismatches
        cur.execute("CREATE OR REPLACE TABLE recon.oracle_hashes (order_id NUMBER, row_hash VARCHAR)")
        cur.execute("CREATE OR REPLACE TABLE recon.snowflake_hashes (order_id NUMBER, row_hash VARCHAR)")
        cur.execute("INSERT INTO recon.oracle_hashes VALUES (1,'aaa'),(2,'bbb'),(3,'ccc')")
        cur.execute("INSERT INTO recon.snowflake_hashes VALUES (1,'aaa'),(2,'XXX'),(4,'ddd')")
        cur.execute("""
            SELECT COALESCE(o.order_id, s.order_id) AS order_id,
                   CASE WHEN o.order_id IS NULL THEN 'MISSING_IN_ORACLE'
                        WHEN s.order_id IS NULL THEN 'MISSING_IN_SNOWFLAKE'
                        ELSE 'VALUE_MISMATCH' END AS issue
            FROM recon.oracle_hashes o
            FULL OUTER JOIN recon.snowflake_hashes s ON o.order_id = s.order_id
            WHERE o.order_id IS NULL OR s.order_id IS NULL OR o.row_hash <> s.row_hash
            ORDER BY 1""")
        rows = cur.fetchall()
        record("Diff query finds exactly 3 problems (mismatch, missing in SF, missing in Oracle)",
               rows == [(2, "VALUE_MISMATCH"), (3, "MISSING_IN_SNOWFLAKE"), (4, "MISSING_IN_ORACLE")],
               f"got {rows!r}")
    finally:
        cur.close()
        conn.close()
        write_report(started)


def write_report(started):
    passed = sum(1 for _, ok, _ in results if ok)
    out = Path(__file__).resolve().parent.parent / "reports" / "snowflake_test_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Snowflake test report",
        f"Run at {started:%Y-%m-%d %H:%M:%S}. Passed {passed} of {len(results)}.",
        "",
        "| Result | Test | Detail |",
        "|---|---|---|",
    ]
    for name, ok, detail in results:
        lines.append(f"| {'PASS' if ok else 'FAIL'} | {name} | {'' if ok else detail} |")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{passed}/{len(results)} passed. Report: {out}")


if __name__ == "__main__":
    main()
