from contextlib import closing
import os
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest


TOOL = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/edge-retention-preflight.py"))


class EdgeRetentionPreflightTests(unittest.TestCase):
    def wiring(self):
        destinations = {**dict.fromkeys(TOOL["BASE_FILES"], False),
                        TOOL["REGISTRY"]: False, TOOL["SPOOL"]: True}
        return {
            "Image": TOOL["BASE"], "State": {"Running": True},
            "HostConfig": {"PortBindings": {}}, "Config": {"Env": []},
            "NetworkSettings": {"Networks": {"first": {}, "second": {}}},
            "Mounts": [{"Destination": name, "Type": "bind", "RW": writable, "Source": "/private"}
                       for name, writable in destinations.items()],
        }

    def test_preflight_rejects_mount_or_flag_drift(self):
        check = TOOL["assessed_wiring"]
        edge = self.wiring()
        self.assertEqual(check(edge)[1], Path("/private"))
        edge["Config"]["Env"].append(TOOL["RETENTION"] + "=168")
        with self.assertRaisesRegex(ValueError, "retention_override_exists"):
            check(edge)
        edge["Config"]["Env"].clear()
        edge["Mounts"][0]["RW"] = True
        with self.assertRaisesRegex(ValueError, "unsafe_mounts"):
            check(edge)

    def test_preflight_rejects_port_publication(self):
        edge = self.wiring()
        edge["HostConfig"]["PortBindings"] = {"8097/tcp": [{}]}
        with self.assertRaisesRegex(ValueError, "unexpected_published_ports"):
            TOOL["assessed_wiring"](edge)

    @unittest.skipUnless(os.name == "posix", "Linux file privacy checks")
    def test_backup_includes_wal_and_leaves_source_and_existing_backup_intact(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "active.sqlite3"
            target = Path(root) / "private.sqlite3"
            with closing(sqlite3.connect(source)) as writer:
                source.chmod(0o600)
                writer.executescript(
                    "PRAGMA journal_mode=WAL; PRAGMA wal_autocheckpoint=0;"
                    "CREATE TABLE metadata(key,value); INSERT INTO metadata VALUES('binding','test');"
                    "CREATE TABLE queue(state,body,signature);"
                    "INSERT INTO queue VALUES('pending',x'10','fake');"
                )
                self.assertTrue(source.with_name(source.name + "-wal").exists())
                result = TOOL["verified_backup"](source, target)
                self.assertEqual(result["counts"], {"pending": 1})
                with closing(sqlite3.connect(target)) as copied:
                    self.assertEqual(copied.execute("SELECT body,signature FROM queue").fetchall(),
                                     [(b"\x10", "fake")])
                self.assertEqual(writer.execute("SELECT count(*) FROM queue").fetchone(), (1,))
                with self.assertRaises(FileExistsError):
                    TOOL["verified_backup"](source, target)
                self.assertTrue(target.exists())
