# Pipewright Parity Kit: Oracle to Snowflake

**Pipewright: tested data engineering kits.**

Runnable checks for the silent data-loss traps in Oracle to Snowflake migrations: the cases where the load finishes, row counts match, and the values are still wrong.

Example: an Oracle `NUMBER` holding `12.75` becomes `13` in Snowflake when it is mapped to the default `NUMBER(38,0)`. No error, no warning.

## What is tested

| Area | Snowflake | Oracle 11g XE |
|---|---|---|
| Five silent traps (NUMBER, DATE, empty string vs NULL, concatenation with NULL, CHAR padding) | 11 checks | 5 checks |
| Syntax cheat sheet (NVL, NVL2, DECODE, DUAL, MINUS, LISTAGG, sequences, QUALIFY) | 12 checks | 10 checks |
| MERGE with duplicate source keys (errors by default in Snowflake) | 1 check | - |
| Safe load procedure: count, MERGE, reconcile, commit or roll back (good batch and bad batch) | 5 checks | - |
| Row-hash reconciliation, matched against an independent Python MD5 | 2 checks | 2 checks |
| Difference query between two hash lists | 1 check | - |

Results from the last run are in `reports/`: Snowflake 32 of 32 passed, Oracle 17 of 17 passed.

## What was NOT tested

- The Oracle 12c+ `STANDARD_HASH` form was not run. The test database was Oracle 11g XE, which does not have it. The 11g route (`DBMS_OBFUSCATION_TOOLKIT.MD5`) was tested.
- Results come from one Snowflake account and one Oracle 11g XE instance. Behaviour can differ by version, parameters and session settings. Always test in your own environment before production use.

## Setup

Use a test or trial account. Fake data only. Never use employer or client data or accounts.

### Snowflake
1. Run `sql/01_setup_test_user.sql` in Snowsight as an admin to create a small warehouse, a test role and a test user.
2. Run `python tests/make_keypair.py` to create a key pair (the private key is saved outside this repository), then add the printed public key to the test user as the script explains.
3. Create a file named `.playbook.env` in your home folder (not in this repository) with:

       SNOWFLAKE_ACCOUNT=orgname-accountname
       SNOWFLAKE_USER=PLAYBOOK_USER
       SNOWFLAKE_ROLE=PLAYBOOK_ROLE
       SNOWFLAKE_WAREHOUSE=PLAYBOOK_WH
       SNOWFLAKE_PRIVATE_KEY_FILE=/path/to/playbook_key.p8
       SNOWFLAKE_PRIVATE_KEY_PASSPHRASE=...

4. Install and run (Python 3.10+):

       pip install snowflake-connector-python cryptography
       python tests/check_connection.py
       python tests/run_snowflake_tests.py

The run creates a database named `PLAYBOOK_TEST` and writes `reports/snowflake_test_report.md`. Clean-up statements are at the end of `sql/01_setup_test_user.sql`.

The `PLAYBOOK` names are the test object names the scripts use. They are kept as they are so the published results stay valid.

### Oracle
1. In SQL Developer, connected as an administrator, run `oracle/01_create_test_user.sql` as a script (F5). It asks for a password for the new test user.
2. Connect as that test user and run `oracle/02_oracle_tests.sql` as a script (F5). The report is spooled to `oracle_test_report.txt`.

## Want the full toolkit?

This free kit is the starting point. The full Pipewright guide and toolkit explain each trap with the SQL, a type-mapping table, the safe load procedure and a pre-cutover checklist.

Coming soon. To be notified when it is released, get the free kit download (with a short email series) at https://payhip.com/b/KqsgW or star and watch this repository.

## Notes

Educational material, provided as-is under the MIT licence. Not professional advice. Pipewright is not affiliated with Snowflake or Oracle. Snowflake and Oracle are trademarks of their respective owners.
