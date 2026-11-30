"""Rehearse the 8.0 rollback against disposable Postgres, without external egress."""

import json
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://rollback.example.test"
IMAGES = {
    "legacy_api": "sha256:051cda78a17f23da42244e9db827d0c248be2395b5c95ac31da1689f484b58ea",
    "legacy_gateway": "sha256:b567a72a6f2c8e801456a196eeaacc5c148ac94eb1e8188f96d91017d82116cb",
    "legacy_menu": "sha256:d7f83bd9449c2d172ed7742df351b638319a16f83c5fe600fb2ba9694dc1f889",
    "api": "sha256:e6c4c6fbce9b0d2f51684d48274ed8c589aa7638a1daac190ba462ff25b5227e",
    "gateway": "sha256:8b3d712e0d79abe67441f41ae03a6adfbda53406e1580861024b17871b9f4331",
    "menu": "sha256:7d3467523deed357b6d9069193f0d6d85c424f4290835e48d98c098e32676f59",
    "worker": "sha256:aaed81c235fedb2693dd5f53ab15dd40fce02d2e8d3ab219450cc2727e234c2b",
    "instagram": "sha256:696a6b3717a8932ce0231b55ee5e33b2b98fd5413fea1a0793bd21b865960f1a",
    "edge": "sha256:0dce4dbfdf56700bcc512ecaa375a0f7076d7dda59d16f0ef79988565acd46c3",
    "db": "sha256:526f86d93c6ea08fd3f1fe5605650cacc781b2c6013169a0ad8f42c7d3d84f32",
}
FIXTURE_SIGNING_KEY = "isolated-rehearsal-waha-signing-key-01"
AFFECTED = (
    "schema_migrations", "crm_eventos_canal", "me_conversations", "me_messages", "crm_clientes",
    "crm_produtos", "agenda_appointments", "agenda_appointment_history",
    "agenda_attendance_events", "agenda_appointment_reminder_preferences",
    "crm_opportunities", "crm_opportunity_events", "crm_opportunity_operations", "crm_vendas",
    "crm_venda_operacoes", "crm_financeiro", "crm_financeiro_operacoes",
    "crm_financeiro_liquidacoes", "stock_movements",
)
DRIVER = Path(__file__).with_name("rehearse-8-0-journeys.py").read_text(encoding="utf-8")
API_FIXTURES = (
    "import os; from pathlib import Path; "
    "os.umask(0o077); Path(os.environ['SOCIALMEI_WAHA_REGISTRY_FILE']).write_text(os.environ.pop('FIXTURE_REGISTRY')); "
    "os.execvp('python', ['python','-m','uvicorn','app:app','--host','0.0.0.0','--port','8000'])"
)


def docker(*args, stdin=None, check=True):
    return subprocess.run(["docker", *args], input=stdin, text=True, encoding="utf-8",
                          capture_output=True, check=check, timeout=90)


def wait(probe):
    for _ in range(32):
        result = probe()
        if result.returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError("isolated service did not pass readiness: " + result.stderr[-700:])


class Lab:
    def __init__(self, private):
        self.name = "socialmei80-" + secrets.token_hex(5)
        self.private = private
        self.containers = []
        self.images = {}
        self.bindings = []
        self.password = secrets.token_urlsafe(24)
        self.role_passwords = {role: secrets.token_urlsafe(24) for role in ("legacy", "candidate")}
        self.gateway = private / "Caddyfile"
        self.gateway.write_text(":80 {\n reverse_proxy /api/* api:8000\n reverse_proxy /internal/* api:8000\n"
                                " reverse_proxy /health* api:8000\n root * /srv/frontend\n file_server\n}\n")

    def redact(self, output):
        for password in (self.password, *self.role_passwords.values()):
            output = output.replace(password, "[synthetic]")
        return output

    def start(self, service, variant, env=(), mounts=(), entrypoint=None, command=()):
        name = self.name + "-" + service
        self.containers.append(name)
        args = ["run", "-d", "--pull=never", "--name", name, "--network", self.name, "--network-alias", service]
        for key, value in env:
            args.extend(("-e", f"{key}={value}"))
        for source, target in mounts:
            args.extend(("--mount", f"type=bind,source={source},target={target},readonly"))
        if entrypoint:
            args.extend(("--entrypoint", entrypoint))
        docker(*args, self.images[variant], *command)

    def db(self, sql, *, check=True):
        return docker("exec", "-i", self.name + "-db", "psql", "-XqAt", "-U", "postgres",
                      "-v", "ON_ERROR_STOP=1", stdin=sql, check=check)

    def driver(self, mode, variant="", *, check=True):
        return docker("run", "--rm", "--pull=never", "-i", "--network", self.name, "--entrypoint",
                      "python", self.images["api"], "-", mode, variant, stdin=DRIVER, check=check)

    def stop_app(self):
        for service in ("gateway", "api", "menu"):
            name = self.name + "-" + service
            if name in self.containers:
                docker("rm", "-fv", name)
                self.containers.remove(name)

    def app(self, variant):
        role = "candidate" if variant == "" else "legacy"
        env = (("DATABASE_URL", f"postgresql://{role}:{self.role_passwords[role]}@db/postgres"),
               ("SOCIALMEI_SHARED_DATA_ENABLED", "true"), ("SOCIALMEI_AUTH_ENABLED", "true"),
               ("SOCIALMEI_AUTH_ORIGIN", ORIGIN), ("SOCIALMEI_REGISTRATION_MODE", "open"))
        for service in ("api", "menu"):
            mounts = [(self.private / "booking", "/app/.socialmei-booking-signing.private")]
            if service == "api":
                mounts.append((self.private / "gows", "/app/.human-gows-key.private"))
            service_env = env
            command = ("-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000")
            if service == "api" and not variant:
                service_env += (
                    ("SOCIALMEI_WAHA_INGRESS_MODE", "isolated"),
                    ("SOCIALMEI_WAHA_LAB_ENVIRONMENT", "isolated"),
                    ("SOCIALMEI_WAHA_REGISTRY_FILE", "/tmp/socialmei-journey-registry.json"),
                    ("FIXTURE_REGISTRY", json.dumps({"version": 1, "bindings": self.bindings})),
                )
                command = ("-c", API_FIXTURES)
            self.start(service, variant+service, service_env, mounts, "python", command)
        self.start("gateway", variant+"gateway", mounts=((self.gateway, "/etc/caddy/Caddyfile"),
                   (self.private/"config.js", "/srv/frontend/config.js")))
        try:
            wait(lambda: self.driver("probe", role, check=False))
        except RuntimeError:
            for service in ("api", "menu", "gateway"):
                result = docker("logs", "--tail", "5", self.name + "-" + service, check=False)
                print(service, self.redact(result.stdout+result.stderr))
            raise

    def apply(self, files):
        for file in files:
            number = file.stem.split("_")[0]
            assert re.fullmatch(r"\d{3}", number)
            self.db("BEGIN;\n" + file.read_text(encoding="utf-8") +
                    f"\nINSERT INTO socialmei.schema_migrations(version) VALUES('{file.name}');\nCOMMIT;")

    def snapshot(self):
        tables = []
        for name in AFFECTED:
            tables.append("SELECT md5(coalesce(string_agg(row::text, E'\\n' ORDER BY row::text),'')) "
                          f"FROM socialmei.{name} row;")
        return self.db("\n".join(tables)).stdout

    def run(self):
        for name, tag in IMAGES.items():
            resolved = docker("image", "inspect", "--format", "{{.Id}}", tag).stdout.strip()
            if resolved != tag:
                raise RuntimeError(f"unexpected local image identity for {name}")
            self.images[name] = resolved
        docker("network", "create", "--internal", "--subnet", "10.223.214.0/24", self.name)
        self.start("db", "db", (("POSTGRES_PASSWORD", self.password),))
        wait(lambda: docker("exec", self.name+"-db", "pg_isready", "-h", "127.0.0.1", "-U", "postgres", check=False))
        self.db("CREATE SCHEMA socialmei; CREATE TABLE socialmei.schema_migrations "
                "(version text PRIMARY KEY, applied_at timestamptz DEFAULT now());")
        files = sorted((ROOT/"database/migrations").glob("*.sql"))[:60]
        assert len(files) == 60 and files[-1].name.startswith("060_")
        self.apply(files[:46])
        for role in ("legacy", "candidate"):
            self.db(f"CREATE ROLE {role} LOGIN PASSWORD '{self.role_passwords[role]}'; "
                    f"GRANT USAGE ON SCHEMA socialmei TO {role}; ALTER DEFAULT PRIVILEGES IN SCHEMA socialmei "
                    f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role}; ALTER DEFAULT PRIVILEGES IN SCHEMA socialmei "
                    f"GRANT USAGE, SELECT ON SEQUENCES TO {role}; GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA "
                    f"socialmei TO {role}; GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA socialmei TO {role};")
        for role in ("worker", "instagram", "edge"):
            self.start(role, role, entrypoint="python", command=("-c", "import time; time.sleep(600)"))

        self.app("legacy_")
        fixtures = json.loads(self.driver("seed").stdout)
        assert all(type(fixtures[name]) is int and fixtures[name] > 0 for name in ("services", "commerce"))
        self.stop_app()
        before_customers = self.db(
            "SELECT workspace_id,id,nome FROM socialmei.crm_clientes ORDER BY workspace_id,id"
        ).stdout
        for name, account in (("services", "111@c.us"), ("commerce", "333@c.us")):
            workspace = fixtures[name]
            channel = int(self.db(
                "INSERT INTO socialmei.crm_canais(workspace_id,instancia,sessao,identificador_conta,ingress_provisioned,ativo) "
                f"VALUES({workspace},'{name}','default','{account}',true,true) RETURNING id"
            ).stdout.strip())
            self.bindings.append(dict(
                workspace_id=workspace, channel_id=channel, instance=name, session="default",
                account_id=account, hmac_key=f"{FIXTURE_SIGNING_KEY}-{name}",
            ))
        self.apply(files[46:])
        assert self.db(
            "SELECT workspace_id,id,nome FROM socialmei.crm_clientes ORDER BY workspace_id,id"
        ).stdout == before_customers, "migration changed pre-existing customer identity"
        self.app("")
        before = self.snapshot()
        self.stop_app()
        self.app("legacy_")
        assert self.snapshot() == before, "promotion without writes changed business state"
        print("Pre-write rollback: API, gateway and menu healthy on schema 060")
        self.stop_app()
        self.app("")
        print(self.driver("write", FIXTURE_SIGNING_KEY).stdout.strip())
        proof = self.db("""
            SELECT (SELECT count(*) FROM socialmei.agenda_attendance_events)=1
            AND (SELECT count(*) FROM socialmei.agenda_appointments)=1
            AND (SELECT count(*) FROM socialmei.crm_opportunities WHERE outcome='won')=1
            AND (SELECT count(*) FROM socialmei.crm_financeiro_liquidacoes)=3
            AND (SELECT count(*) FROM socialmei.crm_financeiro_liquidacoes WHERE estornado_em IS NOT NULL)=1
            AND (SELECT count(*) FROM socialmei.crm_financeiro WHERE venda_id IS NOT NULL)=2
            AND count(*)=1 AND bool_and(f.liquidado_parcial=18 AND v.quantidade=3 AND p.estoque=2
                AND st.previous_stock=5 AND st.current_stock=2)
            FROM socialmei.crm_financeiro f
            JOIN socialmei.crm_vendas v ON (v.workspace_id,v.id)=(f.workspace_id,f.venda_id)
            JOIN socialmei.crm_produtos p ON (p.workspace_id,p.id)=(v.workspace_id,v.produto_id)
            JOIN socialmei.stock_movements st ON (st.workspace_id,st.sale_id)=(v.workspace_id,v.id);
        """)
        assert proof.stdout.strip()=="t", "booking, conversion, receivables, reversal or stock diverged"
        assert self.db("SELECT count(*) FROM socialmei.schema_migrations").stdout.strip()=="60"
        saved = self.snapshot()
        assert saved != before
        self.stop_app()
        self.db("ALTER ROLE legacy NOLOGIN; SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE usename='legacy' AND pid<>pg_backend_pid();")
        refusal = docker("exec", "-e", "PGPASSWORD="+self.role_passwords["legacy"], self.name+"-db", "psql", "-h",
                         "127.0.0.1", "-U", "legacy", "-d", "postgres", "-c", "SELECT 1", check=False)
        assert refusal.returncode != 0 and "not permitted to log in" in refusal.stderr
        self.gateway.write_text(":80 {\n respond 503\n}\n")
        self.start("gateway", "legacy_gateway", mounts=((self.gateway, "/etc/caddy/Caddyfile"),))
        wait(lambda: self.driver("fenced", check=False))
        assert self.snapshot() == saved, "maintenance changed protected state"
        self.stop_app()
        self.gateway.write_text(":80 {\n reverse_proxy /api/* api:8000\n reverse_proxy /internal/* api:8000\n reverse_proxy /health* api:8000\n"
                                " root * /srv/frontend\n file_server\n}\n")
        self.app("")
        assert self.snapshot() == saved, "compatible recovery changed protected state"
        print(self.driver("check").stdout.strip())
        print("Post-write rollback: legacy role denied; maintenance returned 503; compatible recovery preserved records and ledger")

    def close(self):
        for name in reversed(self.containers):
            docker("rm", "-fv", name, check=False)
        docker("network", "rm", self.name, check=False)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="socialmei80-") as directory:
        private = Path(directory)
        for name in ("gows", "booking"):
            (private/name).write_text(secrets.token_urlsafe(40))
        (private/"config.js").write_text("// isolated rollback fixture\n")
        lab = Lab(private)
        try:
            lab.run()
        except subprocess.CalledProcessError as error:
            raise SystemExit(lab.redact(error.stderr or "Docker step failed")) from None
        finally:
            lab.close()
