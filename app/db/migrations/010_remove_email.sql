-- 010: e-mail alerts removed. Reports reach ANA in the app only (the report panel on the ANA
-- page). The outbox and the account e-mail address existed only for those alerts.

DROP TABLE IF EXISTS email_outbox;

ALTER TABLE app_user DROP COLUMN email;
