"""Preserve the effective rollback inputs on the private AWS host."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

HOST_DIRECTORY = Path("/var/lib/socialmei")
SERVICES = (
    "socialmei-team-team-api-1", "socialmei-team-team-gateway-1",
    "socialmei-menu-public-api-v3", "socialmei-team-team-recovery-worker-1",
    "socialmei-menu-worker-continuo", "socialmei-instagram-menu-worker",
    "socialmei-waha-gows-edge", "socialmei-waha-gows-piloto", "socialmei-n8n",
)


def inspect():
    raw = subprocess.check_output(["docker", "inspect", *SERVICES], timeout=20)
    containers = json.loads(raw)
    if [item["Name"].lstrip("/") for item in containers] != list(SERVICES):
        raise RuntimeError("inventory_changed")
    return raw, containers


def main():
    if os.geteuid() != 0 or not HOST_DIRECTORY.is_dir():
        raise RuntimeError("private_backup_host_required")
    os.umask(0o077)
    root = Path(tempfile.mkdtemp(prefix="release80-live-baseline.", dir=HOST_DIRECTORY))
    raw, containers = inspect()
    (root / "docker-inspect.private.json").write_bytes(raw)
    files = {}
    for item in containers:
        labels = item["Config"].get("Labels") or {}
        configs = labels.get("com.docker.compose.project.config_files", "")
        paths = [Path(name) for name in configs.split(",") if name]
        paths += [Path(mount["Source"]) for mount in item["Mounts"]
                  if mount["Type"] == "bind" and not mount["RW"] and Path(mount["Source"]).is_file()]
        for path in paths:
            source = path.resolve(strict=True)
            if str(path) in files:
                continue
            info = source.stat()
            if not path.is_absolute() or not stat.S_ISREG(info.st_mode) or info.st_size > 16 * 1024**2:
                raise RuntimeError("unexpected_configuration_artifact")
            content = source.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            frozen = root / (digest + ".private")
            frozen.write_bytes(content)
            files[str(path)] = {"sha256": digest, "mode": stat.S_IMODE(info.st_mode)}
    _, after = inspect()
    if [item["Id"] for item in after] != [item["Id"] for item in containers]:
        raise RuntimeError("containers_changed_during_capture")
    if any(hashlib.sha256(Path(path).read_bytes()).hexdigest() != meta["sha256"]
           for path, meta in files.items()):
        raise RuntimeError("configuration_changed_during_capture")
    manifest = root / "baseline.private.json"
    manifest.write_text(json.dumps({
        "profile": "046",
        "inspect_sha256": hashlib.sha256(raw).hexdigest(),
        "configuration_files": files,
        "volumes_copied": False,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"private_directory": str(root), "services": len(containers),
                      "configuration_files": len(files), "manifest_sha256":
                          hashlib.sha256(manifest.read_bytes()).hexdigest()}, sort_keys=True))


if __name__ == "__main__":
    main()
