-- Oracle-side tests for the Pipewright Oracle to Snowflake Parity Kit (written for Oracle 11g XE; works on newer versions).
-- Run in Oracle SQL Developer connected as PLAYBOOK (the test user), as a SCRIPT (press F5).
-- Fake data only. Output is saved to oracle_test_report.txt in the folder SQL Developer is working from (copy it into reports/).

SET DEFINE OFF
SET SERVEROUTPUT ON SIZE UNLIMITED
SET FEEDBACK OFF
SPOOL oracle_test_report.txt

DECLARE
  g_pass PLS_INTEGER := 0;
  g_fail PLS_INTEGER := 0;
  v_str  VARCHAR2(4000);
  v_hash VARCHAR2(64);
  v_ver  VARCHAR2(200);

  PROCEDURE chk(p_name VARCHAR2, p_actual VARCHAR2, p_expected VARCHAR2) IS
  BEGIN
    IF p_actual = p_expected THEN
      g_pass := g_pass + 1;
      DBMS_OUTPUT.PUT_LINE('PASS  ' || p_name);
    ELSE
      g_fail := g_fail + 1;
      DBMS_OUTPUT.PUT_LINE('FAIL  ' || p_name || ' -> expected [' || p_expected || '] got [' || NVL(p_actual, 'NULL') || ']');
    END IF;
  END;

  FUNCTION q(p_sql VARCHAR2) RETURN VARCHAR2 IS
    v VARCHAR2(4000);
  BEGIN
    EXECUTE IMMEDIATE p_sql INTO v;
    RETURN v;
  EXCEPTION WHEN OTHERS THEN
    RETURN 'ERROR: ' || SQLERRM;
  END;

  PROCEDURE ddl(p_sql VARCHAR2) IS
  BEGIN
    EXECUTE IMMEDIATE p_sql;
  EXCEPTION WHEN OTHERS THEN
    NULL; -- ignore "does not exist" on drops
  END;
BEGIN
  v_ver := q('SELECT banner FROM v$version WHERE ROWNUM = 1');
  DBMS_OUTPUT.PUT_LINE('Oracle test run: ' || TO_CHAR(SYSDATE, 'YYYY-MM-DD HH24:MI:SS'));
  DBMS_OUTPUT.PUT_LINE('Version: ' || v_ver);
  DBMS_OUTPUT.PUT_LINE('');

  -- ---- Setup (fake data) ----
  ddl('DROP TABLE t_num PURGE');
  ddl('DROP TABLE t_date PURGE');
  ddl('DROP TABLE t_char PURGE');
  ddl('DROP TABLE recon_h PURGE');
  ddl('DROP SEQUENCE seq_t');
  EXECUTE IMMEDIATE 'CREATE TABLE t_num (a NUMBER)';
  EXECUTE IMMEDIATE 'INSERT INTO t_num VALUES (12.75)';
  EXECUTE IMMEDIATE 'CREATE TABLE t_date (d DATE)';
  EXECUTE IMMEDIATE 'INSERT INTO t_date VALUES (TO_DATE(''2026-01-05 13:45:10'',''YYYY-MM-DD HH24:MI:SS''))';
  EXECUTE IMMEDIATE 'CREATE TABLE t_char (c CHAR(5))';
  EXECUTE IMMEDIATE 'INSERT INTO t_char VALUES (''ab'')';
  EXECUTE IMMEDIATE 'CREATE SEQUENCE seq_t';
  EXECUTE IMMEDIATE 'CREATE TABLE recon_h (order_id NUMBER, customer_id NUMBER, amount NUMBER(18,4), updated_at DATE)';
  EXECUTE IMMEDIATE 'INSERT INTO recon_h VALUES (1, 10, 12.75, TO_DATE(''2026-01-05 13:45:10'',''YYYY-MM-DD HH24:MI:SS''))';
  COMMIT;

  -- ---- Five silent traps: Oracle side ----
  chk('Trap1 plain NUMBER keeps decimals (12.75)', q('SELECT TO_CHAR(a) FROM t_num'), '12.75');
  chk('Trap2 Oracle DATE holds a time part', q('SELECT TO_CHAR(d, ''HH24:MI:SS'') FROM t_date'), '13:45:10');
  chk('Trap3 empty string IS NULL in Oracle', q(q'[SELECT CASE WHEN '' IS NULL THEN 'Y' ELSE 'N' END FROM dual]'), 'Y');
  chk('Trap4 ''A'' || NULL returns ''A'' in Oracle', q(q'[SELECT 'A' || NULL FROM dual]'), 'A');
  chk('Trap5 CHAR(5) is blank-padded to length 5', q('SELECT TO_CHAR(LENGTH(c)) FROM t_char'), '5');

  -- ---- Behaviours the chapter compares against ----
  chk('date - date gives fractional days (0 < diff < 1)',
      q(q'[SELECT CASE WHEN d > 0 AND d < 1 THEN 'Y' ELSE 'N' END FROM (SELECT TO_DATE('2026-03-18 00:01','YYYY-MM-DD HH24:MI') - TO_DATE('2026-03-17 23:59','YYYY-MM-DD HH24:MI') AS d FROM dual)]'), 'Y');
  chk('NVL', q(q'[SELECT NVL(NULL, 'x') FROM dual]'), 'x');
  chk('NVL2', q(q'[SELECT NVL2(NULL, 'a', 'b') FROM dual]'), 'b');
  chk('DECODE', q(q'[SELECT DECODE(2, 1,'one', 2,'two', 'other') FROM dual]'), 'two');
  chk('ROWNUM limits rows', q('SELECT TO_CHAR(COUNT(*)) FROM (SELECT LEVEL x FROM dual CONNECT BY LEVEL <= 5) WHERE ROWNUM <= 2'), '2');
  chk('CONNECT BY LEVEL generates rows', q('SELECT TO_CHAR(COUNT(*)) FROM dual CONNECT BY LEVEL <= 3'), '3');
  chk('MINUS', q('SELECT TO_CHAR(COUNT(*)) FROM (SELECT 1 x FROM dual UNION ALL SELECT 2 FROM dual MINUS SELECT 2 FROM dual)'), '1');
  chk('LISTAGG', q(q'[SELECT LISTAGG(x, ',') WITHIN GROUP (ORDER BY x) FROM (SELECT 'a' x FROM dual UNION ALL SELECT 'b' FROM dual)]'), 'a,b');
  chk('seq.NEXTVAL', q('SELECT TO_CHAR(seq_t.NEXTVAL) FROM dual'), '1');
  chk('(+) outer join', q('SELECT TO_CHAR(COUNT(*)) FROM (SELECT 1 id FROM dual) a, (SELECT 2 id FROM dual) b WHERE a.id = b.id(+)'), '1');

  -- ---- Hash reconciliation: Oracle hash must equal the Python MD5 used in the Snowflake test ----
  v_str := q(q'[SELECT NVL(TO_CHAR(order_id), '~') || '|' ||
         NVL(TO_CHAR(customer_id), '~') || '|' ||
         NVL(TO_CHAR(amount, 'FM999999990.0000'), '~') || '|' ||
         NVL(TO_CHAR(updated_at, 'YYYY-MM-DD HH24:MI:SS'), '~')
    FROM recon_h]');
  chk('Hash input string is built as expected', v_str, '1|10|12.7500|2026-01-05 13:45:10');
  BEGIN
    EXECUTE IMMEDIATE 'BEGIN :h := LOWER(RAWTOHEX(DBMS_CRYPTO.HASH(UTL_RAW.CAST_TO_RAW(:s), 2))); END;'
      USING OUT v_hash, IN v_str;
    chk('DBMS_CRYPTO MD5 equals independent Python MD5', v_hash, '6ac1ebfa69148dd5058257d2bbb2936c');
  EXCEPTION WHEN OTHERS THEN
    DBMS_OUTPUT.PUT_LINE('INFO  DBMS_CRYPTO not usable here (' || SQLERRM || '); trying DBMS_OBFUSCATION_TOOLKIT');
    BEGIN
      EXECUTE IMMEDIATE 'BEGIN :h := LOWER(RAWTOHEX(DBMS_OBFUSCATION_TOOLKIT.MD5(input => UTL_RAW.CAST_TO_RAW(:s)))); END;'
        USING OUT v_hash, IN v_str;
      chk('DBMS_OBFUSCATION_TOOLKIT MD5 equals independent Python MD5', v_hash, '6ac1ebfa69148dd5058257d2bbb2936c');
    EXCEPTION WHEN OTHERS THEN
      g_fail := g_fail + 1;
      DBMS_OUTPUT.PUT_LINE('FAIL  No MD5 package available -> ' || SQLERRM);
    END;
  END;

  -- ---- Version note: STANDARD_HASH exists only from Oracle 12c ----
  v_hash := q(q'[SELECT LOWER(RAWTOHEX(STANDARD_HASH('x','MD5'))) FROM dual]');
  IF v_hash LIKE 'ERROR:%' THEN
    DBMS_OUTPUT.PUT_LINE('INFO  STANDARD_HASH is NOT available on this version (expected on 11g). Use DBMS_OBFUSCATION_TOOLKIT or DBMS_CRYPTO.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('INFO  STANDARD_HASH is available on this version.');
  END IF;

  DBMS_OUTPUT.PUT_LINE('');
  DBMS_OUTPUT.PUT_LINE(g_pass || '/' || (g_pass + g_fail) || ' passed.');
END;
/

SPOOL OFF
