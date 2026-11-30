"""Restore the latest automatic 046 backup using the frozen isolated restore driver."""

import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time

BACKUP_ROOT = Path("/var/lib/socialmei/postgres040-backups")
DRIVER = Path("/var/lib/socialmei/production-consolidation-m07/preflight-bfvgu3zz")
UNIT = "socialmei-postgres040-backup.service"
CHECK = runpy.run_path(str(Path(__file__).with_name("team-reliability-check.py")))


def current_receipt(root, now):
    folder = root / "backups"
    pattern = CHECK["RECEIPT_NAME"]
    path = max((p for p in folder.iterdir() if pattern.fullmatch(p.name)), default=None)
    if path is None:
        raise ValueError("current_receipt_missing")
    result = CHECK["check_backup"](folder, now, 3 * 3600)
    if not result["healthy"]:
        raise ValueError("current_receipt_stale")
    receipt = CHECK["read_private_json"](path)
    for key, suffix in (("dump_path", ".dump"), ("manifest_path", ".manifest.private.json")):
        if Path(receipt[key]) != path.with_suffix(suffix):
            raise ValueError("receipt_path_mismatch")
    return path, receipt


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    os.umask(0o077)
    if os.geteuid() != 0 or not BACKUP_ROOT.is_dir():
        raise RuntimeError("expected_private_backup_host")
    cfg = CHECK["read_private_json"](BACKUP_ROOT / "destination.private.json")
    if cfg.get("schema") != "046" or cfg.get("backup_target_approved") is not True:
        raise RuntimeError("backup_target_mismatch")
    active = subprocess.run(["systemctl", "is-active", UNIT], capture_output=True, text=True,
                            timeout=5).stdout.strip()
    if active != "inactive":
        raise RuntimeError("wait_for_active_backup_to_finish")
    path, receipt = current_receipt(BACKUP_ROOT, time.time())
    [support] = DRIVER.rglob("repair-m07-automatic-backup.py")
    restore = runpy.run_path(str(support))["restore"]
    result = Path(tempfile.mkdtemp(prefix="restore-046-current.", dir=BACKUP_ROOT))
    proof_path, proof = restore(receipt, result, "046", cfg["export_helper_image_id"])
    if proof.get("manifest_sha256") != receipt["manifest_sha256"]:
        raise RuntimeError("restore_manifest_mismatch")
    sidecar = path.with_suffix(".restore.private.json")
    try:
        sidecar.hardlink_to(proof_path)
    except FileExistsError:
        # Keep earlier evidence. Each invocation writes its own private proof.
        pass
    print(json.dumps({"profile": proof["profile"], "tables": proof["tables_verified"],
                      "sequences": proof["sequences_verified"], "receipt": path.name,
                      "restored": proof["restoration_verified"],
                      "isolated_cleanup": proof["owned_cleanup_verified"]}, sort_keys=True))


if __name__ == "__main__":
    main()
