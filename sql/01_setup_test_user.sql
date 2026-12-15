-- Run this in a Snowsight worksheet in YOUR OWN trial account, as ACCOUNTADMIN.
-- Step 0 (optional): find your account identifier to put in .playbook.env
--   SELECT CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME() AS account_identifier;

USE ROLE ACCOUNTADMIN;

CREATE WAREHOUSE IF NOT EXISTS PLAYBOOK_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;

CREATE ROLE IF NOT EXISTS PLAYBOOK_ROLE;
GRANT USAGE, OPERATE ON WAREHOUSE PLAYBOOK_WH TO ROLE PLAYBOOK_ROLE;
GRANT CREATE DATABASE ON ACCOUNT TO ROLE PLAYBOOK_ROLE;

-- A service-type user logs in with a key pair (no password, no multi-factor prompt).
CREATE USER IF NOT EXISTS PLAYBOOK_USER
  TYPE = SERVICE
  DEFAULT_ROLE = PLAYBOOK_ROLE
  DEFAULT_WAREHOUSE = PLAYBOOK_WH;

GRANT ROLE PLAYBOOK_ROLE TO USER PLAYBOOK_USER;

-- After running tests\make_keypair.py, paste the PUBLIC key text it prints
-- (one long line, no BEGIN/END lines) between the quotes, then run this line:
-- ALTER USER PLAYBOOK_USER SET RSA_PUBLIC_KEY = '<paste public key here>';

-- Clean-up when you are finished testing:
-- DROP DATABASE IF EXISTS PLAYBOOK_TEST;
-- DROP USER IF EXISTS PLAYBOOK_USER;
-- DROP ROLE IF EXISTS PLAYBOOK_ROLE;
-- DROP WAREHOUSE IF EXISTS PLAYBOOK_WH;
