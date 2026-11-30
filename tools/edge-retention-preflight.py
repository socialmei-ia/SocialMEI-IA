"""Capture a read-only, sanitized activation plan for the production edge."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import stat
import subprocess
import time


EDGE = "socialmei-waha-gows-edge"
WAHA = "socialmei-waha-gows-piloto"
BASE = "sha256:7024fa59aaae91e73df24989d3a1f29b7a2bf9e75ec48494e1a6ba1a788f5172"
CANDIDATE = "sha256:182669c37a583de7368b39ea65fa369c29112dd8f7c54f96e885a7b70da33f1d"
BASE_FILES = {
    "/app/waha_durable_receiver.py": "f5ad1bc4f669e1c04e1b508f5e2e14d0dc6bcd5e914f226bdc472dbe6a95aea5",
    "/app/waha_durable_service.py": "30bfa2fee4844460e4936a60a48a6ba2773ac62ba2cc15afbb20dc4cf4fd26cc",
}
PATCH_FILES = {
    "/app/waha_durable_receiver.py": "762322778a84919a0712338116ec1dc2f291304166b117789ac1e190c2d54c9d",
    "/app/waha_durable_service.py": "02609c1614076233fd394f768c6e8d30924593d71ac7f459cf10ef321079e3d2",
}
REGISTRY = "/run/socialmei/private"
SPOOL = "/var/lib/socialmei/wa-edge"
RETENTION = "WAHA_DELIVERED_BODY_RETENTION_HOURS"


def check(value, reason):
    if not value:
        raise ValueError(reason)


def docker(*args):
    result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=10)
    check(result.returncode == 0, "docker_check_failed")
    return result.stdout.strip()


def digest_json(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def assessed_wiring(edge):
    check(edge["Image"] == BASE and edge["State"]["Running"], "wrong_edge_baseline")
    host = edge["HostConfig"]
    check(not host["PortBindings"], "unexpected_published_ports")
    mounts = {item["Destination"]: item for item in edge["Mounts"]}
    expected = {**dict.fromkeys(BASE_FILES, False), REGISTRY: False, SPOOL: True}
    check(len(mounts) == len(edge["Mounts"]) and set(mounts) == set(expected), "unexpected_mounts")
    check(all(mounts[path]["Type"] == "bind" and mounts[path]["RW"] is rw
              for path, rw in expected.items()), "unsafe_mounts")
    check(not any(entry.startswith(RETENTION + "=") for entry in edge["Config"]["Env"]),
          "retention_override_exists")
    networks = edge["NetworkSettings"]["Networks"]
    check(len(networks) == 2, "network_topology_changed")
    wiring = {
        "config": edge["Config"], "host": host,
        "networks": {key: {k: item.get(k) for k in ("NetworkID", "Aliases", "IPAMConfig")}
                     for key, item in networks.items()},
        "mounts": edge["Mounts"],
    }
    return wiring, Path(mounts[SPOOL]["Source"])


def verified_backup(source, destination):
    """Create a consistent private clone through SQLite, including active WAL."""
    mode = source.lstat().st_mode
    check(stat.S_ISREG(mode) and not mode & 0o077 and not source.parent.is_symlink(),
          "source_not_private")
    folder = destination.parent
    check(not folder.is_symlink() and folder.is_dir() and not folder.stat().st_mode & 0o077,
          "destination_folder_not_private")
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        with (closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as original,
              closing(sqlite3.connect(destination)) as copy):
            original.execute("PRAGMA query_only=ON")
            deadline = time.monotonic() + 30

            def bound(*_):
                check(time.monotonic() < deadline, "snapshot_timeout")

            original.backup(copy, pages=128, progress=bound, sleep=0.05)
            check(copy.execute("PRAGMA quick_check").fetchall() == [("ok",)], "invalid_backup")
            check(copy.execute("SELECT count(*) FROM metadata WHERE key='binding'").fetchone() == (1,),
                  "missing_backup_binding")
            counts = dict(copy.execute("SELECT state,count(*) FROM queue GROUP BY state"))
        with destination.open("rb") as handle:
            os.fsync(handle.fileno())
            sha = hashlib.file_digest(handle, "sha256").hexdigest()
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        return {"sha256": sha, "bytes": destination.stat().st_size, "counts": counts}
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def assess(monitor, hours):
    edge, waha = json.loads(docker("inspect", EDGE, WAHA))
    check(waha["State"]["Running"], "waha_unhealthy")
    wiring, spool = assessed_wiring(edge)
    for file, expected in BASE_FILES.items():
        check(docker("exec", EDGE, "sha256sum", file).split()[0] == expected, "module_drift")
    # Run only the private registry reader and a local GET in the existing edge.
    code = (
        "import hashlib,json; from urllib.request import urlopen; "
        "from waha_durable_service import load_binding; b=load_binding(); "
        "assert b['workspace_id']==60 and b['revision']==2 and b['engine']=='GOWS'; "
        "assert urlopen('http://127.0.0.1:8097/health',timeout=3).status==204; "
        "print(b['channel_id'], hashlib.sha256(json.dumps(b,sort_keys=True).encode()).hexdigest())"
    )
    channel, binding_sha = docker("exec", "-w", "/app", EDGE, "python", "-c", code).split()
    folder = spool / f"workspace-60-channel-{int(channel)}-r2"
    check(not spool.is_symlink() and not folder.is_symlink() and folder.is_dir(), "unsafe_spool")
    db = folder / "ingress.sqlite3"
    queue = monitor["check_queue"](db, time.time(), 300, hours * 3600)
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
        check(conn.execute("SELECT value FROM metadata WHERE key='binding'").fetchone() == (binding_sha,),
              "registry_does_not_match_spool")
    check(queue["healthy"] and not queue["pending"] and not queue["quarantined"], "spool_must_be_drained")
    check(shutil.disk_usage(folder).free >= max(2 * 1024**3, queue["spool_bytes"] * 3),
          "insufficient_backup_space")
    worker = monitor["inspect"](monitor["WA_WORKER"])
    journal = monitor["check_journal"](
        monitor["mount"](worker[2], "/run/socialmei/continuous-state") / "state.json", time.time())
    check(worker[0]["Running"] and journal["healthy"] and not journal["in_flight"], "sender_busy")
    plan = {
        "edge_id": edge["Id"], "waha_id": waha["Id"], "waha_restarts": waha["RestartCount"],
        "edge_baseline_image": BASE, "isolated_candidate_image": CANDIDATE,
        "wiring_sha256": digest_json(wiring), "binding_sha256": binding_sha,
        "old_modules": BASE_FILES, "new_modules": PATCH_FILES, "retention_hours": hours,
    }
    return {
        "status": "checked_read_only", "plan_sha256": digest_json(plan), "plan": plan,
        "queue": queue, "sender_idle": True, "edge_health": 204,
        "publication_requirements": ["authorization", "private_consistent_spool_backup",
                                     "isolated_candidate_test", "verified_replacement_module_binds"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=int, default=168)
    parser.add_argument("--expected-plan", help="Reject wiring drift relative to a previously captured plan")
    parser.add_argument("--monitor", type=Path,
                        default=Path("/usr/local/lib/socialmei/team-reliability-check.py"))
    args = parser.parse_args()
    if not 1 <= args.hours <= 2160:
        parser.error("hours must be between 1 and 2160")
    try:
        result = assess(runpy.run_path(str(args.monitor)), args.hours)
        check(args.expected_plan is None or args.expected_plan == result["plan_sha256"], "plan_changed")
    except (ValueError, OSError, sqlite3.Error, KeyError, subprocess.SubprocessError) as error:
        # Never print Docker diagnostics, registry values or private filenames.
        print(json.dumps({"status": "blocked", "reason": type(error).__name__}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
