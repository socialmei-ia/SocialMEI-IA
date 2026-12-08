\set ON_ERROR_STOP on
-- Run as the migration owner after 061. Provision the three LOGIN roles and
-- their distinct passwords out of band. The legacy login stays untouched.
BEGIN;

DO $preflight$
DECLARE
    service_name TEXT;
BEGIN
    IF to_regprocedure('socialmei.lock_recovery_delivery_account(bigint)') IS NULL THEN
        RAISE EXCEPTION 'Apply migration 061 before provisioning service grants';
    END IF;
    FOREACH service_name IN ARRAY ARRAY['socialmei_api061', 'socialmei_menu061', 'socialmei_recovery061'] LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_catalog.pg_roles AS r
            WHERE r.rolname = service_name AND r.rolcanlogin
              AND NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
              AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members WHERE member = r.oid)
              AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_namespace WHERE nspowner = r.oid)
              AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_class WHERE relowner = r.oid)
              AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_proc WHERE proowner = r.oid)
              AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_database WHERE datdba = r.oid)
        ) THEN
            RAISE EXCEPTION 'Expected a dedicated unprivileged LOGIN: %', service_name;
        END IF;
    END LOOP;
END
$preflight$;

REVOKE ALL ON SCHEMA socialmei FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA socialmei FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA socialmei FROM PUBLIC;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA socialmei FROM PUBLIC;

GRANT USAGE ON SCHEMA socialmei TO socialmei_api061, socialmei_menu061, socialmei_recovery061;

-- Preserve the existing API object's allow-list. Copy grants, not membership,
-- ownership, grant options, defaults or permissions for other schemas.
\ir release-8-0-role-acl.sql
DO $api$
DECLARE
    item RECORD;
BEGIN
    FOR item IN
        SELECT c.relname, c.relkind, a.privilege_type
        FROM pg_catalog.pg_class AS c
        CROSS JOIN LATERAL pg_catalog.aclexplode(c.relacl) AS a
        WHERE c.relnamespace = 'socialmei'::regnamespace
          AND c.relkind IN ('r','p','v','m','f','S')
          AND a.grantee = 'socialmei_candidate040'::regrole
          AND (
              (c.relkind = 'S' AND a.privilege_type IN ('SELECT', 'USAGE'))
              OR (c.relkind <> 'S' AND a.privilege_type IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE'))
          )
    LOOP
        EXECUTE format('GRANT %s ON %s socialmei.%I TO socialmei_api061',
                       item.privilege_type,
                       CASE WHEN item.relkind = 'S' THEN 'SEQUENCE' ELSE 'TABLE' END,
                       item.relname);
    END LOOP;
    FOR item IN
        SELECT c.relname, col.attname, a.privilege_type
        FROM pg_catalog.pg_attribute AS col
        JOIN pg_catalog.pg_class AS c ON c.oid = col.attrelid
        CROSS JOIN LATERAL pg_catalog.aclexplode(col.attacl) AS a
        WHERE c.relnamespace = 'socialmei'::regnamespace AND NOT col.attisdropped
          AND a.grantee = 'socialmei_candidate040'::regrole
          AND a.privilege_type IN ('SELECT', 'INSERT', 'UPDATE')
    LOOP
        EXECUTE format('GRANT %s (%I) ON socialmei.%I TO socialmei_api061',
                       item.privilege_type, item.attname, item.relname);
    END LOOP;
END
$api$;

-- Read/dispatch and booking operations. Business scoping remains in the
-- authenticated menu routes. This role has no access to credential tables.
GRANT SELECT ON TABLE
    socialmei.workspaces, socialmei.workspace_profiles, socialmei.crm_canais,
    socialmei.crm_eventos_canal, socialmei.crm_produtos, socialmei.wa_bot_access,
    socialmei.wa_catalog_access, socialmei.me_conversations, socialmei.me_messages,
    socialmei.wa_human_replies, socialmei.agenda_resources
TO socialmei_menu061;
GRANT SELECT, INSERT, UPDATE ON TABLE
    socialmei.wa_bot_conversations, socialmei.wa_bot_decisions,
    socialmei.agenda_appointments, socialmei.agenda_attendance_events,
    socialmei.agenda_appointment_reminder_preferences
TO socialmei_menu061;
GRANT INSERT ON socialmei.agenda_appointment_history TO socialmei_menu061;
GRANT UPDATE (status, claimed_at, provider_message_id, finished_at)
ON socialmei.wa_human_replies TO socialmei_menu061;
-- Row-level locking of the workspace during booking requires UPDATE on a column.
GRANT UPDATE (atualizado_em) ON socialmei.workspaces TO socialmei_menu061;

GRANT EXECUTE ON FUNCTION socialmei.lock_recovery_delivery_account(BIGINT)
TO socialmei_recovery061;
GRANT SELECT (user_id, generation, status, queued_at, started_at),
      UPDATE (status, started_at, finished_at)
ON socialmei.auth_recuperacao_envios TO socialmei_recovery061;
GRANT SELECT (user_id, token_hash, senha_alterada_em, expira_em),
      INSERT (user_id, token_hash, senha_alterada_em, expira_em),
      UPDATE (token_hash, senha_alterada_em, expira_em, usado_em)
ON socialmei.auth_recuperacoes TO socialmei_recovery061;

COMMIT;
