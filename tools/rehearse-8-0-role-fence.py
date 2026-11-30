"""Prove PostgreSQL role separation on a disposable schema 046→060."""

from pathlib import Path
import re
import secrets
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
IMAGE = "sha256:526f86d93c6ea08fd3f1fe5605650cacc781b2c6013169a0ad8f42c7d3d84f32"
DB = "socialmei_fence_fixture"
LEGACY = "socialmei_candidate040"
API, MENU, RECOVERY = ("fence_api", "fence_menu", "fence_recovery")
APPOINTMENT = "84000000-0000-4000-8000-000000000001"
OPERATION = "84000000-0000-4000-8000-000000000002"


def docker(*args, stdin=None, check=True):
    return subprocess.run(["docker", *args], input=stdin, text=True, encoding="utf-8",
                          capture_output=True, timeout=45, check=check)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wait(probe, message):
    for _ in range(60):
        if probe():
            return
        time.sleep(0.25)
    raise RuntimeError(message)


class Lab:
    def __init__(self):
        self.container = "socialmei-fence-" + secrets.token_hex(6)
        self.passwords = {role: secrets.token_urlsafe(24) for role in ("postgres", LEGACY, API, MENU, RECOVERY)}

    def psql_args(self, role):
        return ("-e", "PGPASSWORD=" + self.passwords[role], self.container,
                "psql", "-XqAt", "-h", "127.0.0.1", "-U", role, "-d", DB,
                "-v", "ON_ERROR_STOP=1")

    def query(self, sql, role="postgres", *, check=True):
        return docker("exec", "-i", *self.psql_args(role), stdin=sql, check=check)

    def apply(self, files):
        commands = ["BEGIN;\n" + f.read_text(encoding="utf-8")
                    + f"\nINSERT INTO socialmei.schema_migrations(version) VALUES ('{f.name}');\nCOMMIT;\n"
                    for f in files]
        self.query("\n".join(commands))

    def seed(self):
        self.query(f"""
            INSERT INTO socialmei.workspaces(id,slug,nome) VALUES(91,'fence-fixture','Synthetic');
            INSERT INTO socialmei.users(id,email,nome) VALUES(91,'fence@example.test','Synthetic');
            INSERT INTO socialmei.agenda_resources(workspace_id,id,nome,creation_fingerprint)
            VALUES(91,'{APPOINTMENT}','Staff',repeat('a',64));
            INSERT INTO socialmei.agenda_appointments(
                workspace_id,id,resource_id,client_name,service_name,duration_minutes,
                price,scheduled_for,ends_at,creation_fingerprint)
            VALUES(91,'{APPOINTMENT}','{APPOINTMENT}','Client','Service',60,
                   100,'2030-01-02T10:00Z','2030-01-02T11:00Z',repeat('b',64));
            INSERT INTO socialmei.crm_financeiro(id,workspace_id,descricao,tipo,valor,vencimento,status)
            VALUES(91,91,'Invoice','receita',100,'2030-01-02','aberto');
            INSERT INTO socialmei.crm_produtos(id,workspace_id,nome,tipo,preco,estoque,minimo)
            VALUES(91,91,'Product','Produto',10,10,1);
            INSERT INTO socialmei.auth_recuperacao_envios(user_id,generation,status)
            VALUES(91,'{OPERATION}','pending');
        """)

    def split_roles(self):
        for role in (API, MENU, RECOVERY):
            self.query(f"CREATE ROLE {role} LOGIN PASSWORD '{self.passwords[role]}';"
                       f"GRANT {LEGACY} TO {role} WITH ADMIN FALSE, INHERIT TRUE, SET FALSE;")
        # Private legacy app-role privileges modeled only for the selected probes.
        self.query(f"""
            GRANT USAGE ON SCHEMA socialmei TO {LEGACY};
            GRANT SELECT,UPDATE ON socialmei.crm_financeiro,socialmei.auth_recuperacao_envios TO {LEGACY};
            GRANT SELECT ON socialmei.agenda_appointments TO {LEGACY};
            GRANT SELECT,UPDATE ON socialmei.crm_produtos TO {LEGACY};
        """)

    def confirm_memberships(self):
        for role in (API, MENU, RECOVERY):
            identity = self.query("SELECT current_user,session_user;", role).stdout.strip()
            require(identity == f"{role}|{role}", "distinct runtime identity not observed")
            require(self.query(f"SET ROLE {LEGACY};", role, check=False).returncode != 0,
                    "runtime can assume legacy identity")
        require(self.query(f"""
            SELECT count(*)=3 AND bool_and(inherit_option AND NOT set_option AND NOT admin_option)
            FROM pg_auth_members WHERE roleid='{LEGACY}'::regrole;
        """).stdout.strip() == "t", "unexpected membership capabilities")

    def fence(self):
        # A pre-existing legacy session holds an uncommitted change.
        docker("exec", "-d", *self.psql_args(LEGACY), "-c",
               "BEGIN; UPDATE socialmei.crm_financeiro SET descricao='uncommitted' WHERE id=91;"
               "SELECT pg_sleep(120); COMMIT;")
        wait(lambda: self.query(f"""
            SELECT count(*)=1 FROM pg_stat_activity
            WHERE datname=current_database() AND usename='{LEGACY}' AND wait_event='PgSleep';
        """).stdout.strip() == "t", "legacy fixture did not enter the transaction")
        # NOLOGIN commits first. Termination is a separate operation after the fence exists.
        self.query(f"ALTER ROLE {LEGACY} NOLOGIN PASSWORD NULL;")
        self.query(f"SELECT pg_terminate_backend(pid,5000) FROM pg_stat_activity WHERE usename='{LEGACY}';")
        denied = self.query("SELECT 1;", LEGACY, check=False)
        require(denied.returncode != 0 and "not permitted to log in" in denied.stderr,
                "legacy login was not fenced")
        require(self.query(f"SELECT count(*) FROM pg_stat_activity WHERE usename='{LEGACY}';").stdout.strip()
                == "0", "legacy connection survived the fence")
        require(self.query("SELECT descricao FROM socialmei.crm_financeiro WHERE id=91;").stdout.strip()
                == "Invoice", "legacy uncommitted change was not rolled back")

    def verify_supplemental_acl(self):
        supplemental = (ROOT / "tools/release-8-0-role-acl.sql").read_text(encoding="utf-8")
        self.query("BEGIN;\n" + supplemental + "\nCOMMIT;")
        self.query(f"""
            BEGIN;
            INSERT INTO socialmei.mei_tracking_revisions
            (workspace_id,revision,operation_id,actor_id,opened_on,source_note)
            VALUES(91,1,'{OPERATION}',91,'2030-01-01','');
            INSERT INTO socialmei.mei_das_revisions
            (workspace_id,competencia,revision,operation_id,actor_id,referencia)
            VALUES(91,'2030-01-01',1,'{OPERATION}',91,'Synthetic');
            INSERT INTO socialmei.editorial_draft_assets(workspace_id,id,fingerprint,image_bytes,actor_id)
            VALUES(91,'{OPERATION}',repeat('c',64),decode('aa','hex'),91);
            SELECT 1 FROM socialmei.editorial_draft_assets
            WHERE workspace_id=91 AND id='{OPERATION}' FOR KEY SHARE;
            INSERT INTO socialmei.editorial_draft_revisions
            (workspace_id,draft_id,revision,operation_id,actor_id,document,asset_id)
            VALUES(91,'{OPERATION}',1,'{OPERATION}',91,'{{}}','{OPERATION}');
            UPDATE socialmei.crm_produtos SET estoque=8 WHERE workspace_id=91 AND id=91;
            COMMIT;
        """, API)
        require(self.query("SELECT previous_stock,current_stock FROM socialmei.stock_movements "
                           "WHERE workspace_id=91 AND product_id=91;", API).stdout.strip() == "10|8",
                "stock trigger did not record the movement under application credentials")
        require(self.query("UPDATE socialmei.editorial_draft_assets SET image_bytes=decode('bb','hex') "
                           "WHERE workspace_id=91;", API, check=False).returncode != 0,
                "editorial asset bytes became mutable")

    def run(self):
        docker("run", "--detach", "--pull", "never", "--network", "none", "--name", self.container,
               "--tmpfs", "/var/lib/postgresql/data", "-e", "POSTGRES_DB=" + DB,
               "-e", "POSTGRES_PASSWORD=" + self.passwords["postgres"], IMAGE)
        try:
            wait(lambda: self.query("SELECT 1;", check=False).returncode == 0, "fixture database unavailable")
            self.query(f"CREATE ROLE {LEGACY} LOGIN PASSWORD '{self.passwords[LEGACY]}';"
                       "CREATE SCHEMA socialmei; CREATE TABLE socialmei.schema_migrations(version text PRIMARY KEY);")
            files = sorted((ROOT / "database/migrations").glob("*.sql"))[:60]
            require(len(files) == 60 and all(
                    re.fullmatch(fr"{index:03d}_[a-z0-9_]+\.sql", file.name)
                    for index, file in enumerate(files, 1)),
                    "expected migration boundaries 046 and 060")
            self.apply(files[:46])
            self.seed()
            self.split_roles()
            self.apply(files[46:])
            # 051 relies on a migration-owner default ACL or explicit object grants.
            view = "SELECT sum(valor) FROM socialmei.crm_financeiro_caixa WHERE workspace_id=91;"
            require(self.query(view, API, check=False).returncode != 0, "missing ACL was not detected")
            self.verify_supplemental_acl()
            self.query(f"""
                BEGIN;
                INSERT INTO socialmei.crm_financeiro_liquidacoes(workspace_id,id,lancamento_id,valor,data,autor_id)
                VALUES(91,'{OPERATION}',91,40,'2030-01-02',91);
                UPDATE socialmei.crm_financeiro SET liquidado_parcial=40 WHERE id=91;
                COMMIT;
            """, API)
            self.query(f"""
                BEGIN;
                UPDATE socialmei.crm_financeiro_liquidacoes
                SET estornado_em=now(),estornado_por=91,motivo_estorno='Synthetic'
                WHERE workspace_id=91 AND id='{OPERATION}' RETURNING valor;
                ROLLBACK;
            """, API)
            self.confirm_memberships()
            self.fence()
            require(self.query(view, API).stdout.strip() == "40.00", "recorded installment did not survive")
            self.query(f"""
                INSERT INTO socialmei.agenda_attendance_events
                (workspace_id,operation_id,appointment_id,expected_revision,revision,status,scheduled_for,actor_id)
                VALUES(91,'{OPERATION}','{APPOINTMENT}',1,2,'confirmed','2030-01-02T10:00Z',91);
                INSERT INTO socialmei.agenda_appointment_reminder_preferences
                (workspace_id,appointment_id,appointment_revision,revision,lead_minutes,enabled,consented_at,consented_by)
                VALUES(91,'{APPOINTMENT}',2,1,60,true,now(),91);
            """, MENU)
            require(self.query("UPDATE socialmei.auth_recuperacao_envios SET status='processing' "
                               "WHERE user_id=91 AND status='pending' RETURNING status;", RECOVERY)
                    .stdout.strip() == "processing", "recovery worker path did not survive")
            require(self.query("SELECT count(*) FROM socialmei.schema_migrations;").stdout.strip() == "60",
                    "ledger did not survive")
        finally:
            docker("rm", "-fv", self.container)
        print("Schema 046 to 060: three login identities, named grants, legacy fence and preserved installment verified.")


if __name__ == "__main__":
    lab = Lab()
    try:
        lab.run()
    except subprocess.CalledProcessError as error:
        output = error.stderr or "Docker operation failed"
        for password in lab.passwords.values():
            output = output.replace(password, "[synthetic]")
        raise SystemExit(output[-2000:]) from None
