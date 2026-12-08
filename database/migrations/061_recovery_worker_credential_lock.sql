-- Preserve the credential row lock shared with password changes and confirmations.
-- The worker gets only the delivery fields and does not need UPDATE on credentials.
CREATE OR REPLACE FUNCTION socialmei.lock_recovery_delivery_account(account_id BIGINT)
RETURNS TABLE (user_id BIGINT, password_changed_at TIMESTAMPTZ, email TEXT, active BOOLEAN)
LANGUAGE SQL
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT c.user_id, c.senha_alterada_em, u.email::TEXT, c.ativo
    FROM socialmei.auth_credenciais AS c
    JOIN socialmei.users AS u ON u.id = c.user_id
    WHERE c.user_id = account_id
      AND EXISTS (
          SELECT 1 FROM socialmei.auth_recuperacao_envios AS delivery
          WHERE delivery.user_id = c.user_id
      )
    FOR UPDATE OF c
$function$;

REVOKE ALL ON FUNCTION socialmei.lock_recovery_delivery_account(BIGINT) FROM PUBLIC;

-- Keep the 060 worker rollout reversible while it still uses the legacy login.
DO $grants$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'socialmei_candidate040') THEN
        GRANT EXECUTE ON FUNCTION socialmei.lock_recovery_delivery_account(BIGINT) TO socialmei_candidate040;
    END IF;
END
$grants$;
