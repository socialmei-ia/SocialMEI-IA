"""Read-only check of the active receivers, sender journals and backup receipts."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import time


BACKUP_DIRECTORY = Path("/var/lib/socialmei/postgres040-backups/backups")
EXPECTED_DATABASE = "socialmei_candidate040_20261114"
WA_WORKER = "socialmei-menu-worker-continuo"
IG_WORKER = "socialmei-instagram-menu-worker"
EDGE = "socialmei-waha-gows-edge"
RECOVERY_WORKER = "socialmei-team-team-recovery-worker-1"
RECEIPT_NAME = re.compile(r"destination-(\d{8}T\d{6}Z)(?:-[a-f0-9]{8})?\.json\Z")


def checked_file(path, *, private=True):
    item = path.lstat()
    if not stat.S_ISREG(item.st_mode) or (private and os.name == "posix" and item.st_mode & 0o077):
        raise ValueError("artifact_not_private_regular_file")
    return item


def read_private_json(path, *, private=True):
    if not 0 < checked_file(path, private=private).st_size <= 4 * 1024 * 1024:
        raise ValueError("unexpected_json_size")
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("unexpected_json_type")
    return result


def sha256_file(path):
    checked_file(path)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_backup(directory, now, max_age, *, schema=46):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("backup_directory_unavailable")
    receipts = [(RECEIPT_NAME.fullmatch(path.name), path) for path in directory.iterdir()]
    matches = sorted((path for match, path in receipts if match), reverse=True)
    if not matches:
        raise ValueError("backup_receipt_missing")
    path = matches[0]
    rec = read_private_json(path)
    created = rec.get("created_at_utc")
    if not isinstance(created, str) or path.name != f"destination-{created}.json":
        raise ValueError("backup_receipt_timestamp")
    stamp = datetime.strptime(created[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    age = now - stamp.timestamp()
    dump = path.with_suffix(".dump")
    manifest = path.with_suffix(".manifest.private.json")
    if (
        rec.get("current_production_backup") is not True
        or rec.get("metadata_verified_before_export") is not True
        or rec.get("archive_index_verified") is not True
        or rec.get("database") != EXPECTED_DATABASE
        or rec.get("schema") != schema
        or age < 0
        or checked_file(dump).st_size != rec.get("bytes")
        or sha256_file(dump) != rec.get("sha256")
        or sha256_file(manifest) != rec.get("manifest_sha256")
    ):
        raise ValueError("backup_verification_failed")
    proof_path = path.with_suffix(".restore.private.json")
    restore_verified = False
    if proof_path.exists():
        proof = read_private_json(proof_path)
        restore_verified = (
            proof.get("dump_sha256") == rec["sha256"]
            and proof.get("manifest_sha256") == rec["manifest_sha256"]
            and proof.get("profile") == f"{schema:03d}"
            and proof.get("verification_mode") == "full_comparison"
            and proof.get("restoration_verified") is True
            and proof.get("source_contents_compared") is True
            and proof.get("archive_integrity_verified") is True
            and proof.get("owned_cleanup_verified") is True
            and proof.get("production_mutation") is False
        )
    return {
        "healthy": age <= max_age,
        "age_seconds": int(age),
        "archive_and_manifest_hashes_verified": True,
        "latest_archive_restore_proven": restore_verified,
        "offsite_upload_receipt": rec.get("external_uploaded") is True
        and bool(rec.get("external_version_id")),
    }


def inspect(name):
    template = "{{json .State}}\n{{json .RestartCount}}\n{{json .Mounts}}"
    output = subprocess.run(
        ["docker", "inspect", "--format", template, name],
        capture_output=True,
        text=True,
        check=True,
        timeout=6,
    )
    return tuple(map(json.loads, output.stdout.splitlines()))


def mount(mounts, destination):
    candidates = [
        Path(item["Source"])
        for item in mounts
        if item.get("Type") in {"bind", "volume"} and item.get("Destination") == destination
    ]
    if len(candidates) != 1:
        raise ValueError("worker_mount_mismatch")
    folder = candidates[0]
    if not folder.is_absolute() or folder.is_symlink() or not folder.is_dir():
        raise ValueError("worker_mount_unavailable")
    return folder


def verify_container(state, restarts):
    health = state.get("Health", {}).get("Status", "unconfigured")
    running = state.get("Running") is True and state.get("Restarting") is not True
    return {
        "healthy": running and health not in {"starting", "unhealthy"},
        "running": running,
        "restart_count": restarts,
        "docker_healthcheck": health,
    }


def check_journal(path, now, flight_window=180):
    directory = path.parent.lstat()
    if not stat.S_ISDIR(directory.st_mode) or (os.name == "posix" and directory.st_mode & 0o077):
        raise ValueError("worker_state_directory_not_private")
    journal = read_private_json(path, private=False)
    age = now - checked_file(path, private=False).st_mtime
    if age < -10 or type(journal.get("in_flight")) is not bool:
        raise ValueError("worker_journal_invalid")
    in_flight = journal["in_flight"]
    running = journal.get("status") == "running"
    return {
        "healthy": running and (not in_flight or age <= flight_window),
        "journal_running": running,
        "in_flight": in_flight,
        "journal_age_seconds": int(max(0, age)),
    }


def check_queue(path, now, max_age, retention_age):
    file_size = checked_file(path).st_size
    # With an active WAL, opening a missing shared-memory sidecar can create it.
    wal = path.with_name(path.name + "-wal")
    shm = path.with_name(path.name + "-shm")
    if wal.exists():
        checked_file(wal)
        checked_file(shm)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
        conn.execute("PRAGMA query_only=ON")
        deadline = time.monotonic() + 2
        conn.set_progress_handler(lambda: time.monotonic() > deadline, 1000)
        rows = conn.execute(
            "SELECT state, count(*), min(created), "
            "sum(CASE WHEN state='delivered' AND created <= ? AND next_attempt <= ? "
            "THEN length(body) + length(signature) ELSE 0 END) FROM queue GROUP BY state",
            (now - retention_age, now - retention_age),
        ).fetchall()
    totals = {state: (count, oldest, bytes_) for state, count, oldest, bytes_ in rows}
    pending, oldest, _ = totals.get("pending", (0, None, 0))
    quarantined, _, _ = totals.get("quarantined", (0, None, 0))
    waiting = int(max(0, now - oldest)) if oldest is not None else 0
    return {
        "healthy": set(totals) <= {"pending", "delivered", "quarantined"}
        and waiting <= max_age,
        "pending": pending,
        "oldest_pending_seconds": waiting,
        "quarantined": quarantined,
        "spool_bytes": file_size + (checked_file(wal).st_size if wal.exists() else 0),
        "delivered_payload_bytes_eligible_for_review": totals.get("delivered", (0, None, 0))[2],
    }


def check_disk(path):
    free = shutil.disk_usage(path).free
    return {"healthy": free >= 2 * 1024**3, "free_bytes": free}


def check(name, run):
    try:
        return run()
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError):
        return {"healthy": False, "unavailable": name}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-directory", default=BACKUP_DIRECTORY, type=Path)
    parser.add_argument("--backup-schema", type=int, choices=(46, 60), default=46)
    parser.add_argument("--max-backup-age", default=3 * 3600, type=int)
    parser.add_argument("--max-queue-age", default=300, type=int)
    parser.add_argument("--retention-days", default=7, type=int)
    args = parser.parse_args()
    if min(args.max_backup_age, args.max_queue_age, args.retention_days) <= 0:
        parser.error("limits must be positive")
    now = time.time()

    def worker(name, destination=None):
        state, restarts, mounts = inspect(name)
        result = verify_container(state, restarts)
        if destination:
            journal = check_journal(mount(mounts, destination) / "state.json", now)
            result["healthy"] &= journal.pop("healthy")
            result.update(journal)
        return result

    def edge():
        state, restarts, mounts = inspect(EDGE)
        result = verify_container(state, restarts)
        folder = mount(mounts, "/var/lib/socialmei/wa-edge")
        # The active schema 046 handover uses one revision-2 workspace-60 spool.
        spools = list(folder.glob("workspace-60-channel-*-r2/ingress.sqlite3"))
        if len(spools) != 1 or spools[0].parent.is_symlink():
            raise ValueError("active_queue_not_unique")
        queue = check_queue(spools[0], now, args.max_queue_age, args.retention_days * 86400)
        result["healthy"] &= queue.pop("healthy")
        result.update(queue)
        return result

    result = {
        "whatsapp": check("whatsapp", lambda: worker(WA_WORKER, "/run/socialmei/continuous-state")),
        "instagram": check("instagram", lambda: worker(IG_WORKER, "/run/socialmei/instagram-menu-state")),
        "account_recovery": check("account_recovery", lambda: worker(RECOVERY_WORKER)),
        "whatsapp_edge": check("whatsapp_edge", edge),
        "backup": check(
            "backup", lambda: check_backup(args.backup_directory, now, args.max_backup_age, schema=args.backup_schema)
        ),
        "disk": check("disk", lambda: check_disk(args.backup_directory)),
    }
    print(json.dumps(result, sort_keys=True))
    return int(any(not item["healthy"] for item in result.values()))


if __name__ == "__main__":
    raise SystemExit(main())
