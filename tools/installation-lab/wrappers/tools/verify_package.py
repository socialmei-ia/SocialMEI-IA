"""Verifique arquivos, identidade e sinais de segredo do pacote privado."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import re

REVISION = "2883179ac087d88d3664c2a9733d496e084d1e6d"
SIGNATURES = {
    "private-key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "aws-access-key": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "github-token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{32,}|github_pat_[A-Za-z0-9_]{40,})\b",
    "provider-token": rb"(?:xox[baprs]-[A-Za-z0-9-]{15,}|sk_(?:test|live)_[A-Za-z0-9]{15,}|gsk_[A-Za-z0-9]{32,}|xkeysib-[A-Za-z0-9-]{24,}|EAAB[A-Za-z0-9]{30,})",
    "jwt": rb"\beyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\b",
    "postgres-dsn-with-credentials": rb"""postgres(?:ql)?://[^$\s/:"']+:[^$\s/@"']+@[^\s/"']+""",
}
FORBIDDEN_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".dump", ".bak", ".sqlite", ".db", ".zip", ".gz"}
FORBIDDEN_COMPONENTS = {".git", ".env", ".ssh", "secrets", "private", "credentials", "backups"}


def check_path(path):
    parts = PurePosixPath(path)
    if (parts.is_absolute() or parts.as_posix() != path or ".." in parts.parts or "\\" in path
            or any(p.lower() in FORBIDDEN_COMPONENTS for p in parts.parts)
            or parts.suffix.lower() in FORBIDDEN_SUFFIXES or ".private." in path.lower()):
        raise RuntimeError(f"Arquivo proibido: {path}.")


def scan(path, contents):
    for label, pattern in SIGNATURES.items():
        if re.search(pattern, contents):
            raise RuntimeError(f"Sinal de segredo ({label}) em {path}.")


def verify(root):
    manifest = json.loads((root / "MANIFESTO.json").read_text(encoding="utf-8"))
    if manifest.get("commit") != REVISION or manifest.get("schema") != 60:
        raise RuntimeError("Identidade do pacote divergente.")
    files = manifest["files"]
    actual = set()
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if relative.parts[0] == ".installation-state":
            continue
        if path.is_symlink():
            raise RuntimeError(f"Link inesperado: {relative}.")
        if path.is_file():
            actual.add(relative.as_posix())
    if actual != set(files) | {"MANIFESTO.json"}:
        raise RuntimeError("A lista de arquivos extraídos não corresponde ao manifesto.")
    for name, expected in files.items():
        check_path(name)
        data = (root / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError(f"SHA-256 divergente: {name}.")
        scan(name, data)
    return len(files)


if __name__ == "__main__":
    print(f"{verify(Path(__file__).resolve().parents[1])} arquivos verificados.")

