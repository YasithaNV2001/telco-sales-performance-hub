-- =============================================================================
-- 02_service_user.sql: login for scripts and Power BI
--
-- SVC_TELCO is a SERVICE user: it has no password, cannot sign in to Snowsight,
-- and authenticates only with a key pair. The private key stays on your PC;
-- Snowflake stores only the public key.
--
-- Before running: replace PASTE_PUBLIC_KEY_HERE below with the body of your
-- public key (rsa_key.pub without the BEGIN and END lines), in the Snowsight
-- worksheet only. This file keeps the placeholder.
--
-- Safe to re-run. Running it with a new public key replaces the old one;
-- for a rotation with no downtime, set RSA_PUBLIC_KEY_2 first, switch the
-- scripts to the new key, then unset the old one.
-- =============================================================================

USE ROLE USERADMIN;

CREATE USER IF NOT EXISTS SVC_TELCO
    TYPE = SERVICE
    COMMENT = 'Key-pair login for the Python scripts and Power BI';

ALTER USER SVC_TELCO SET
    DEFAULT_ROLE = TELCO_DEV
    DEFAULT_WAREHOUSE = TELCO_WH
    DEFAULT_NAMESPACE = TELCO_DB
    RSA_PUBLIC_KEY = 'PASTE_PUBLIC_KEY_HERE';

GRANT ROLE TELCO_DEV TO USER SVC_TELCO;

-- Check: TYPE is SERVICE, and RSA_PUBLIC_KEY_FP matches the fingerprint that
-- scripts/test_connection.py prints (a fingerprint is not secret).
DESC USER SVC_TELCO;
SELECT "property", "value"
FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))
WHERE "property" IN ('TYPE', 'DEFAULT_ROLE', 'DEFAULT_WAREHOUSE',
                     'DEFAULT_NAMESPACE', 'RSA_PUBLIC_KEY_FP');
