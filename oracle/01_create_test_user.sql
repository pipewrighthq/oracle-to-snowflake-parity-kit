-- Run in Oracle SQL Developer as SYSTEM (connection to XE), as a SCRIPT (press F5).
-- SQL Developer will ask you to type a password for the new test user.
-- Choose a simple one: letters and digits only, starting with a letter. Do not paste it, or output showing it, into any chat.

SET DEFINE ON
DEFINE playbook_pw = ""
ACCEPT playbook_pw CHAR PROMPT 'Choose a password for the PLAYBOOK test user: ' HIDE

CREATE USER playbook IDENTIFIED BY "&&playbook_pw"
  DEFAULT TABLESPACE users
  QUOTA UNLIMITED ON users;

GRANT CREATE SESSION, CREATE TABLE, CREATE SEQUENCE, CREATE PROCEDURE TO playbook;
-- This grant may fail on Oracle XE if DBMS_CRYPTO is not installed. That is fine: the test falls back to DBMS_OBFUSCATION_TOOLKIT.
WHENEVER SQLERROR CONTINUE
GRANT EXECUTE ON SYS.DBMS_CRYPTO TO playbook;

-- Clean-up when you are finished testing:
-- DROP USER playbook CASCADE;
