"""Instalação local do SocialMEI com identidade de pacote verificada."""
from argparse import ArgumentParser
from getpass import getpass
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import (
    HTTPCookieProcessor, HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener,
)
from uuid import uuid4
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
sys.dont_write_bytecode = True

from verify_package import verify

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://127.0.0.1:8443"
PROJECT = "socialmei-install-2883179"
STATE = ROOT / ".installation-state"
SETTINGS = STATE / ".env"
BLOCKED = {
    "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH",
    "DATABASE_URL", "INSTALL_POSTGRES_PASSWORD",
}


def run(*commands, capture=False):
    result = subprocess.run(
        commands, cwd=ROOT, stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None, check=False, timeout=420,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Falha em {commands[0]} {commands[1]}.")
    return result.stdout


def compose(*args, capture=False):
    return run(
        "docker", "compose", "--project-name", PROJECT, "--env-file", str(SETTINGS),
        "-f", str(ROOT / "compose.yaml"), *args, capture=capture,
    )


def local_docker():
    if any(value and (key in BLOCKED or key.startswith("COMPOSE_")) for key, value in os.environ.items()):
        raise RuntimeError("Limpe as variáveis de contexto Docker, Compose e banco antes de instalar.")
    endpoint = json.loads(run(
        "docker", "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}", capture=True,
    ))
    if not isinstance(endpoint, str) or not endpoint.startswith(("npipe:////./pipe/", "unix:///")):
        raise RuntimeError("Use somente Docker local.")
    if run("docker", "info", "--format", "{{.OSType}}", capture=True).strip() != b"linux":
        raise RuntimeError("A instalação usa contêineres Linux.")


def settings(command):
    if STATE.is_symlink() or SETTINGS.is_symlink():
        raise RuntimeError("A configuração local deve estar no diretório de instalação.")
    if not SETTINGS.exists():
        if command != "up":
            raise RuntimeError("Execute up primeiro para criar o ambiente.")
        STATE.mkdir(mode=0o700, exist_ok=True)
        fd = os.open(SETTINGS, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii", newline="\n") as stream:
            stream.write(f"INSTALL_POSTGRES_PASSWORD={secrets.token_hex(32)}\n")
    if not re.fullmatch(rb"INSTALL_POSTGRES_PASSWORD=[0-9a-f]{64}\n", SETTINGS.read_bytes()):
        raise RuntimeError("Configuração local inválida. Preserve o volume e a configuração originais.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, certificate):
        tls = ssl.create_default_context(cadata=certificate)
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=tls),
                                   HTTPCookieProcessor(CookieJar()))
        self.headers = {"Origin": ORIGIN, "X-SocialMEI-Client": "browser"}

    def request(self, path, *, method="GET", data=None, status=200):
        headers = self.headers.copy()
        if data is not None:
            headers["Content-Type"] = "application/json"
        body = None if data is None else json.dumps(data).encode("utf-8")
        request = Request(ORIGIN + path, data=body, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=6)
        except HTTPError as exc:
            response = exc
        with response:
            if response.status != status:
                raise RuntimeError(f"HTTP inesperado em {path}: {response.status}.")
            if status == 204:
                return None
            return json.load(response)

    def register(self, label, password):
        email = f"fixture-{uuid4().hex[:12]}@example.test"
        account = self.request(
            "/api/v1/auth/register", method="POST", status=201,
            data={"nome": label, "email": email, "senha": password},
        )
        user_id, workspace_id = account["usuario"]["id"], account["negocio"]["id"]
        self.headers["X-SocialMEI-Identity"] = f"{user_id}:{workspace_id}"
        self.headers["X-SocialMEI-CSRF"] = account["csrf_token"]
        return email, workspace_id


def smoke(certificate):
    client = Client(certificate)
    if client.request("/__preview") != {"environment": "private-installation", "transport": "none"}:
        raise RuntimeError("A identidade do ambiente local não confere.")
    client.request("/health/db")
    client.request("/api/v1/clientes", status=401)
    ledger = compose(
        "exec", "-T", "database", "psql", "-X", "-U", "preview", "-d", "socialmei_preview",
        "-At", "-c", "SELECT version FROM socialmei.schema_migrations ORDER BY version", capture=True,
    ).decode().splitlines()
    if ledger != sorted(p.name for p in (ROOT / "database/migrations").glob("*.sql")):
        raise RuntimeError("O ledger instalado não corresponde ao pacote.")
    print("HTTPS local, banco acessível, ledger 060 e rota autenticada verificados.")


def seed(certificate):
    smoke(certificate)
    fixture = json.loads((ROOT / "fixtures/base-sintetica.json").read_text(encoding="utf-8"))
    if fixture["schema"] != 1:
        raise RuntimeError("Fixture incompatível.")
    password = getpass("Escolha uma senha exclusiva para esta conta sintética: ")
    if not 8 <= len(password) <= 128:
        raise RuntimeError("Informe uma senha de 8 a 128 caracteres.")
    client = Client(certificate)
    email, workspace = client.register("Usuário Sintético", password)
    print(f"Conta local criada: {email}.", flush=True)
    try:
        client.request("/api/v1/auth/profile", method="PATCH", data={"nome_negocio": fixture["workspace"]})
        client.request("/api/v1/clientes", method="POST", status=201, data=fixture["client"])
        for product in fixture["products"]:
            client.request("/api/v1/produtos", method="POST", status=201, data=product)
        saved = client.request("/api/v1/produtos")
        if {row["nome"] for row in saved} != {row["nome"] for row in fixture["products"]}:
            raise RuntimeError("O catálogo semeado não foi confirmado.")
        second = Client(certificate)
        _, other_workspace = second.register("Usuário Sintético de Controle", secrets.token_urlsafe(24))
        if other_workspace == workspace or second.request("/api/v1/produtos") != []:
            raise RuntimeError("A verificação de isolamento não passou.")
        second.request("/api/v1/auth/logout", method="POST", status=204, data={})
    finally:
        client.request("/api/v1/auth/logout", method="POST", status=204, data={})
    print("Cliente, produto e serviço fictícios conferidos. O segundo negócio não recebeu esses registros.")


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("verify", "up", "status", "down", "smoke", "seed", "ca"))
    command = cli.parse_args().command
    verify(ROOT)
    if command == "verify":
        print("Integridade e inspeção de segredos do pacote verificadas.")
        return
    local_docker()
    settings(command)
    if command == "up":
        compose("up", "-d", "--build", "--wait", "--wait-timeout", "180")
        print(f"Abra {ORIGIN}. Execute smoke para verificar a base.")
    elif command in {"status", "down"}:
        compose("ps" if command == "status" else "down")
    else:
        certificate = compose(
            "exec", "-T", "web", "cat", "/data/caddy/pki/authorities/local/root.crt", capture=True,
        ).decode("ascii")
        if command == "ca":
            (STATE / "local-ca.crt").write_text(certificate, encoding="ascii")
            print("Certificado público exportado em .installation-state/local-ca.crt.")
        elif command == "smoke":
            smoke(certificate)
        else:
            seed(certificate)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from None

