"""Build a versioned Premium frontend without a bundled runtime config."""

import argparse
import hashlib
import json
from contextlib import nullcontext
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "deploy/premium-v7911"
ARCHIVE_SHA256 = "463daca04427c86ffa90c02eb7905d8a268de8d29d8c53e6fd369f75ad840929"
ARCHIVE_FRONTEND = "SocialMEI-IA-Premium-v7.9.11-Evolucao-Criativa/frontend/"
TEXT_SUFFIXES = {".html", ".css", ".js", ".json", ".txt", ".svg", ".webmanifest"}
# These files bridge the ZIP's UI to real contracts. Every other packaged ZIP
# file must match the original, including the entrypoint and CSS cascade.
ZIP_ADAPTERS = {
    "entrada.html",
    "scripts/auth-store.js",
    "scripts/entrada.js",
    "scripts/agenda-hours.js",
    "scripts/lia.js",
    "scripts/v22-agenda.js",
    "scripts/v22-appointments.js",
    "scripts/v22-backend.js",
    "scripts/v22-bootstrap.js",
    "scripts/v22-business-start.js",
    "scripts/v22-finance-reporting.js",
    "scripts/v22-frame.js",
    "scripts/v22-inbox-customer.js",
    "scripts/v22-instagram-publisher.js",
    "scripts/v22-native.js",
    "scripts/v22-product-reporting.js",
    "scripts/v70-conectada.js",
    "scripts/v74-automacoes.js",
    "scripts/v76-negocios.js",
    "scripts/v76-experiencia.js",
    "scripts/v782-inicio.js",
    "scripts/v791-inicio.js",
    "scripts/v797-evolucao.js",
    "scripts/v79-central.js",
    "telas/divulgacao.html",
    "telas/oportunidades.html",
}
CANDIDATE_ZIP_ADAPTERS = {
    "scripts/connections-hub.js",
    "scripts/v64-caixa.js",
    "scripts/v22-instagram-direct.js",
    "scripts/v22-whatsapp-replies.js",
    "scripts/v22-instagram.js",
    "scripts/v22-whatsapp-bot.js",
    "scripts/v76-relatorio-professor.js",
}
CANDIDATE_FILES = (
    "ativar.html",
    "scripts/identity-entry.js",
    "scripts/inbox-notification-sound.js",
    "scripts/v22-inbox-layout.js",
    "scripts/v22-whatsapp-management.js",
    "styles/v22-inbox-layout.css",
)


def baseline():
    return json.loads((RELEASE / "source-manifest.json").read_text(encoding="utf-8"))


def adapters_for(profile):
    return ZIP_ADAPTERS | CANDIDATE_ZIP_ADAPTERS if profile == "candidate" else ZIP_ADAPTERS


def source_bytes(path, content):
    return content.replace(b"\r\n", b"\n") if path.suffix in TEXT_SUFFIXES else content


def source_digest(path, content):
    return hashlib.sha256(source_bytes(path, content)).hexdigest()


def release_files(profile):
    original = baseline()
    names = set(json.loads((RELEASE / "files.json").read_text(encoding="utf-8")))
    missing = set(original) - names - {"config.js"}
    if missing:
        raise ValueError(f"ZIP files missing from release: {sorted(missing)}")
    if profile == "candidate":
        names.update(CANDIDATE_FILES)
    for name in sorted(names):
        relative = PurePosixPath(name)
        if relative.is_absolute() or ".." in relative.parts or name == "config.js":
            raise ValueError(f"Invalid release path: {name}")
        override = RELEASE / "schema046" / relative
        source = override if profile == "schema046" and override.is_file() else ROOT / "frontend" / relative
        if name in original and name not in adapters_for(profile):
            if source_digest(relative, source.read_bytes()) != original[name]:
                raise ValueError(f"Unexpected ZIP source drift: {name}")
        yield relative, source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--profile", choices=("schema046", "candidate"), required=True)
    parser.add_argument("--source-archive", type=Path)
    args = parser.parse_args()
    files = list(release_files(args.profile))
    if args.source_archive and hashlib.sha256(args.source_archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Source ZIP SHA-256 mismatch")
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "version": "7.9.11",
        "profile": args.profile,
        "source_archive_sha256": ARCHIVE_SHA256,
        "files": {},
    }
    original = baseline()
    archive_context = ZipFile(args.source_archive) if args.source_archive else nullcontext()
    with archive_context as archive:
        for relative, source in files:
            name = relative.as_posix()
            target = args.output / "frontend" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if archive and name in original and name not in adapters_for(args.profile):
                content = archive.read(ARCHIVE_FRONTEND + name)
                if source_digest(relative, content) != original[name]:
                    raise ValueError(f"Source ZIP manifest mismatch: {name}")
            else:
                content = source.read_bytes()
            content = source_bytes(relative, content)
            target.write_bytes(content)
            manifest["files"][name] = hashlib.sha256(content).hexdigest()
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"Premium 7.9.11 ({args.profile}): {len(manifest['files'])} files")


if __name__ == "__main__":
    main()
