import hashlib
import json
import os
from contextlib import closing
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest


CHECK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/team-reliability-check.py"))


class ReliabilityChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.root.chmod(0o700)

    def private_file(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        path.chmod(0o600)
        return path

    def test_hashes_without_restore_and_stale_backup(self):
        stamp = "20261129T131735Z-8c0d99b4"
        base = "destination-" + stamp
        dump = self.private_file(base + ".dump", b"archive")
        manifest = self.private_file(base + ".manifest.private.json", b"{}")
        receipt = {
            "created_at_utc": stamp,
            "current_production_backup": True,
            "metadata_verified_before_export": True,
            "archive_index_verified": True,
            "database": CHECK["EXPECTED_DATABASE"],
            "schema": 46,
            "sha256": hashlib.sha256(dump.read_bytes()).hexdigest(),
            "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            "bytes": dump.stat().st_size,
        }
        self.private_file(base + ".json", json.dumps(receipt).encode())
        now = 1795958700
        result = CHECK["check_backup"](self.root, now, 3600)
        self.assertTrue(result["archive_and_manifest_hashes_verified"])
        self.assertFalse(result["latest_archive_restore_proven"])
        self.assertFalse(result["offsite_upload_receipt"])
        proof = {"dump_sha256": receipt["sha256"], "manifest_sha256": "a" * 64,
                 "profile": "046", "verification_mode": "full_comparison",
                 "restoration_verified": True, "source_contents_compared": True,
                 "archive_integrity_verified": True, "owned_cleanup_verified": True,
                 "production_mutation": False}
        proof_path = self.private_file(base + ".restore.private.json", json.dumps(proof).encode())
        self.assertFalse(CHECK["check_backup"](self.root, now, 3600)["latest_archive_restore_proven"])
        proof["manifest_sha256"] = receipt["manifest_sha256"]
        proof_path.write_text(json.dumps(proof), encoding="utf-8")
        self.assertTrue(CHECK["check_backup"](self.root, now, 3600)["latest_archive_restore_proven"])
        self.assertFalse(CHECK["check_backup"](self.root, now + 10800, 3600)["healthy"])
        dump.write_bytes(b"deleted")
        with self.assertRaisesRegex(ValueError, "backup_verification_failed"):
            CHECK["check_backup"](self.root, now, 3600)

    def test_journal_distinguishes_pause_from_processing(self):
        file = self.private_file("state.json", b'{"status":"running","in_flight":true}')
        os.utime(file, (100, 100))
        self.assertTrue(CHECK["check_journal"](file, 101)["healthy"])
        self.assertFalse(CHECK["check_journal"](file, 301)["healthy"])
        file.write_bytes(b'{"status":"paused","in_flight":false}')
        os.utime(file, (400, 400))
        self.assertFalse(CHECK["check_journal"](file, 401)["healthy"])

    def test_retention_review_has_no_side_effects_and_never_counts_pending_or_quarantine(self):
        path = self.private_file("ingress.sqlite3", b"")
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute("CREATE TABLE queue(state, created, next_attempt, body, signature)")
                db.executemany("INSERT INTO queue VALUES(?,?,?,?,?)", [
                    ("delivered", 1, 2, b"abc", "sig"),
                    ("delivered", 1, 99, b"abc", "sig"),
                    ("pending", 20, 21, b"abc", "sig"),
                    ("quarantined", 1, 2, b"abc", "sig"),
                ])
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        result = CHECK["check_queue"](path, 100, 30, 7)
        self.assertFalse(result["healthy"])
        self.assertEqual(result["oldest_pending_seconds"], 80)
        self.assertEqual(result["quarantined"], 1)
        self.assertEqual(result["delivered_payload_bytes_eligible_for_review"], 6)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)


if __name__ == "__main__":
    unittest.main()
