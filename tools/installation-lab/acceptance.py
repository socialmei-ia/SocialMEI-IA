"""Exercise only the runner's synthetic installation and a disposable restore."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
import hashlib
import importlib.util
import json
import os
import secrets
import ssl
import subprocess
import sys
from urllib.request import HTTPSHandler, ProxyHandler, build_opener
from zoneinfo import ZoneInfo


def install_module(root):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root / "tools"))
    spec = importlib.util.spec_from_file_location("lab_install", root / "tools/install.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.verify(root)
    module.local_docker()
    return module


def enable_synthetic_inbox(install):
    config = install.STATE / "inbox-test.yaml"
    secret = secrets.token_urlsafe(32)
    fd = os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write("services:\n  api:\n    environment:\n"
                     "      SOCIALMEI_MESSAGE_ENRICHMENT_MODE: stub\n"
                     f"      SOCIALMEI_MESSAGE_ENRICHMENT_TEST_KEY: {secret}\n")
    install.compose("-f", str(config), "up", "-d", "--no-deps", "--force-recreate",
                    "--wait", "--wait-timeout", "60", "api")


def operation():
    return {"operation_id": str(uuid4())}


def check_frontend(install, cert):
    ctx = ssl.create_default_context(cadata=cert)
    web = build_opener(ProxyHandler({}), HTTPSHandler(context=ctx))
    for route in ("/", "/config.js", "/frontend/scripts/v22-bootstrap.js",
                  "/telas/oportunidades.html", "/telas/divulgacao.html"):
        with web.open(install.ORIGIN + route, timeout=6) as r:
            assert r.status == 200 and len(r.read()) > 10
    print("PASS frontend and embedded pages over verified HTTPS")


def check_domains(install, cert, root):
    fixture = json.loads((root / "fixtures/base-sintetica.json").read_text(encoding="utf-8"))
    primary = install.Client(cert)
    password = secrets.token_urlsafe(24)
    email, tenant = primary.register("Synthetic source", password)

    def get(path, client=primary):
        return client.request("/api/v1" + path)

    def post(path, payload, status=201):
        return primary.request("/api/v1" + path, method="POST", status=status, data=payload)

    client = post("/clientes", fixture["client"])
    product, service = [post("/produtos", value) for value in fixture["products"]]
    assert get("/clientes")[0]["id"] == client["id"]
    assert set(row["id"] for row in get("/produtos")) == {product["id"], service["id"]}
    item = post("/message-enrichment/synthetic-messages", {
        "schema_version": 1, **operation(), "channel": "whatsapp",
        "account_ref": "synthetic:lab", "contact_ref": "synthetic:contact",
        "contact_name": "Synthetic Contact", "external_message_id": str(uuid4()), "text": "Fixture",
    }, status=200)
    inbox = get("/message-enrichment/conversations")
    assert [row["id"] for row in inbox["items"]] == [item["conversation_id"]]
    assert inbox["items"][0]["messages"][0]["text"] == "Fixture"
    resource = post("/agenda/resources", {"nome": "Synthetic resource", **operation()})
    time_slot = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=13, minute=0,
                                                                        second=0, microsecond=0)
    ap = post("/agenda/appointments", {
        "cliente_id": client["id"], "servico_id": service["id"], "resource_id": resource["id"],
        "scheduled_for": time_slot.isoformat(), **operation(),
    })
    assert get("/agenda/appointments")["items"][0]["id"] == ap["id"]
    today = datetime.now(ZoneInfo("America/Recife")).date().isoformat()
    sale = post("/vendas", {"cliente_id": client["id"], "produto_id": product["id"], "data": today,
                           "quantidade": 2, "preco": 19.5, **operation()})
    assert get("/vendas")[0]["id"] == sale["id"] and sale["estoque_aplicado"]
    assert get(f"/produtos/{product['id']}")["estoque"] == fixture["products"][0]["estoque"] - 2
    invoice = post(f"/financeiro/de-venda/{sale['id']}", {
        "expected_version": sale["versao"], "vencimento": today, **operation(),
    })
    assert invoice["venda_id"] == sale["id"] and get("/financeiro")[0]["id"] == invoice["id"]
    updated = post(f"/financeiro/{invoice['id']}/liquidacoes", {
        "expected_version": invoice["versao"], "valor": 15, "data": today, **operation(),
    }, status=200)
    assert float(updated["liquidado_parcial"]) == 15 and updated["status"] == "aberto"

    control = install.Client(cert)
    _, other = control.register("Synthetic isolation test", secrets.token_urlsafe(24))
    assert other != tenant
    for path in ("/clientes", "/produtos", "/vendas", "/financeiro"):
        assert get(path, control) == []
    assert not get("/agenda/appointments", control)["items"]
    assert get("/message-enrichment/conversations", control)["items"] == []

    primary.request("/api/v1/auth/logout", method="POST", status=204, data={})
    primary.request("/api/v1/clientes", status=401)
    install.Client(cert).request("/api/v1/auth/login", method="POST",
                                 data={"email": email, "senha": password})
    print("PASS authentication, tenant isolation, CRM, inbox without transport, agenda, inventory and finance")


def check_restore(install):
    prefix = ("exec", "-T", "database")
    tables = ["schema_migrations", "workspaces", "crm_clientes", "crm_produtos", "agenda_appointments",
              "crm_vendas", "crm_financeiro", "me_conversations"]
    db = "socialmei_preview"
    restore_db = "restore_check"

    def sql(database, statement):
        return install.compose(*prefix, "psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", "preview",
                               "-d", database, "-At", "-c", statement, capture=True)

    query = " UNION ALL ".join("SELECT count(*) FROM socialmei." + name for name in tables)
    expected = sql(db, query)
    assert expected.splitlines()[0] == b"60"
    dump = install.compose(*prefix, "pg_dump", "-U", "preview", "-d", db, "-Fc", capture=True)
    sql("postgres", "CREATE DATABASE restore_check")
    command = ["docker", "compose", "--project-name", install.PROJECT,
               "--env-file", str(install.SETTINGS), "-f", str(install.ROOT / "compose.yaml"),
               *prefix, "pg_restore", "-U", "preview", "-d", restore_db, "--exit-on-error"]
    subprocess.run(command, input=dump, check=True, cwd=install.ROOT, timeout=90)
    if sql(restore_db, query) != expected:
        raise RuntimeError("Restored dataset does not match synthetic source")
    print("PASS pg_dump and pg_restore", hashlib.sha256(dump).hexdigest())


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve()
    installer = install_module(target)
    certificate = installer.compose("exec", "-T", "web", "cat",
                                    "/data/caddy/pki/authorities/local/root.crt",
                                    capture=True).decode("ascii")
    check_frontend(installer, certificate)
    enable_synthetic_inbox(installer)
    check_domains(installer, certificate, target)
    check_restore(installer)
