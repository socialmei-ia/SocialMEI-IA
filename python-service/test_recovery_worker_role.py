"""Exercise the deployed privilege boundary with real PostgreSQL logins."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import secrets
import unittest
from unittest.mock import patch

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

import account_recovery
import test_account_auth as accounts


ROOT = Path(__file__).resolve().parents[1]
ROLES = ("socialmei_api061", "socialmei_menu061", "socialmei_recovery061")


@unittest.skipUnless(accounts.DB, "Disposable PostgreSQL required")
class RecoveryWorkerRoleTests(unittest.TestCase):
    login = accounts.AccountDatabaseTests.login

    @classmethod
    def setUpClass(cls):
        accounts.AccountDatabaseTests.setUpClass.__func__(cls)
        cls.dsns = {}
        with psycopg.connect(accounts.DB, autocommit=True) as owner:
            if not owner.execute("SELECT 1 FROM pg_roles WHERE rolname='socialmei_candidate040'").fetchone():
                owner.execute("CREATE ROLE socialmei_candidate040 NOLOGIN")
                cls.addClassCleanup(cls.drop_legacy)
            for role in ROLES:
                password = secrets.token_hex(24)
                owner.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
                cls.addClassCleanup(cls.drop_role, role)
                cls.dsns[role] = make_conninfo(accounts.DB, user=role, password=password)
            # An example existing API grant exercised by the direct-copy gate.
            owner.execute("GRANT SELECT ON socialmei.crm_clientes TO socialmei_candidate040")
            provision = (ROOT / "tools/release-8-0-service-roles.sql").read_text(encoding="utf-8")
            acl = (ROOT / "tools/release-8-0-role-acl.sql").read_text(encoding="utf-8")
            owner.execute(
                provision.replace("\\set ON_ERROR_STOP on", "").replace("\\ir release-8-0-role-acl.sql", acl),
                prepare=False,
            )

    @classmethod
    def drop_role(cls, role):
        with psycopg.connect(accounts.DB, autocommit=True) as owner:
            owner.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            owner.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))

    @classmethod
    def drop_legacy(cls):
        cls.drop_role("socialmei_candidate040")

    def setUp(self):
        accounts.AccountDatabaseTests.setUp(self)
        env = patch.dict("os.environ", {
            "SOCIALMEI_RECOVERY_MODE": "smtp",
            "SOCIALMEI_SMTP_HOST": "smtp.example.test",
            "SOCIALMEI_SMTP_USER": "sender@example.test",
            "SOCIALMEI_SMTP_PASSWORD": "fake-test-only",
            "SOCIALMEI_SMTP_FROM": "sender@example.test",
        })
        env.start()
        self.addCleanup(env.stop)

    def connect_role(self, role):
        return psycopg.connect(self.dsns[role], connect_timeout=4)

    def prepare_account(self):
        address = "admin@example.com"
        account_recovery.queue_recovery(address)
        with psycopg.connect(accounts.DB) as owner:
            return owner.execute("SELECT id FROM socialmei.users WHERE email=%s", (address,)).fetchone()[0]

    def test_independent_logins_and_acl(self):
        for role in ROLES:
            with self.connect_role(role) as conn:
                row = conn.execute("SELECT session_user, current_user").fetchone()
                self.assertEqual(row, (role, role))
                self.assertFalse(conn.execute(
                    "SELECT pg_has_role(session_user,'socialmei_candidate040','MEMBER')"
                ).fetchone()[0])
                self.assertFalse(conn.execute(
                    "SELECT has_schema_privilege(current_user,'socialmei','CREATE')"
                ).fetchone()[0])
        with self.connect_role(ROLES[0]) as api:
            api.execute("SELECT 1 FROM socialmei.crm_clientes LIMIT 1")
            api.execute("SELECT 1 FROM socialmei.crm_financeiro_caixa LIMIT 1")
            self.assertFalse(api.execute(
                "SELECT has_table_privilege(current_user,'socialmei.crm_clientes','SELECT WITH GRANT OPTION')"
            ).fetchone()[0])
        with self.connect_role(ROLES[1]) as menu:
            menu.execute("SELECT 1 FROM socialmei.agenda_appointments LIMIT 1")
            menu.execute("UPDATE socialmei.wa_human_replies SET status='dispatching',claimed_at=now() WHERE false")
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                menu.execute("SELECT senha_hash FROM socialmei.auth_credenciais")
        account = self.prepare_account()
        with self.connect_role(ROLES[2]) as recovery:
            self.assertEqual(recovery.execute(
                "SELECT user_id FROM socialmei.lock_recovery_delivery_account(%s)", (account,)
            ).fetchone()[0], account)
        for statement in (
            "SELECT senha_hash FROM socialmei.auth_credenciais",
            "UPDATE socialmei.auth_credenciais SET senha_alterada_em=now() WHERE false",
            "SELECT 1 FROM socialmei.crm_clientes",
            "SELECT 1 FROM socialmei.auth_sessoes",
        ):
            with self.connect_role(ROLES[2]) as recovery:
                with recovery.transaction(force_rollback=True):
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        recovery.execute(statement)
        with self.connect_role(ROLES[1]) as menu:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                menu.execute("SELECT * FROM socialmei.lock_recovery_delivery_account(%s)", (account,))

    def test_definer_uses_same_row_lock_without_update_and_releases_on_rollback(self):
        account = self.prepare_account()
        with self.connect_role(ROLES[2]) as recovery:
            recovery.execute("SET LOCAL lock_timeout='150ms'")
            with psycopg.connect(accounts.DB) as owner:
                owner.execute("SELECT 1 FROM socialmei.auth_credenciais WHERE user_id=%s FOR UPDATE", (account,))
                with self.assertRaises(psycopg.errors.LockNotAvailable):
                    recovery.execute("SELECT * FROM socialmei.lock_recovery_delivery_account(%s)", (account,))
            recovery.rollback()
            recovery.execute("SELECT * FROM socialmei.lock_recovery_delivery_account(%s)", (account,))
            with psycopg.connect(accounts.DB) as owner:
                owner.execute("SET LOCAL lock_timeout='150ms'")
                with owner.transaction(force_rollback=True):
                    with self.assertRaises(psycopg.errors.LockNotAvailable):
                        owner.execute("UPDATE socialmei.auth_credenciais SET senha_alterada_em=now() WHERE user_id=%s", (account,))
            recovery.rollback()
        with psycopg.connect(accounts.DB) as owner:
            owner.execute("SELECT 1 FROM socialmei.auth_credenciais WHERE user_id=%s FOR UPDATE NOWAIT", (account,))

    def test_two_workers_use_restricted_role_and_claim_once(self):
        account = self.prepare_account()
        connect = account_recovery.connect

        def connect_worker(*, worker=False):
            if worker:
                return self.connect_role(ROLES[2])
            return connect()

        with patch.object(account_recovery, "connect", side_effect=connect_worker), patch.object(
            account_recovery, "send_recovery_mail"
        ) as mail, ThreadPoolExecutor(max_workers=2) as pool:
            results = [f.result(timeout=10) for f in [pool.submit(account_recovery.process_one) for _ in range(2)]]
        self.assertCountEqual(results, [True, False])
        self.assertEqual(mail.call_count, 1)
        with psycopg.connect(accounts.DB) as owner:
            self.assertEqual(owner.execute(
                "SELECT status FROM socialmei.auth_recuperacao_envios WHERE user_id=%s", (account,)
            ).fetchone()[0], "sent")
