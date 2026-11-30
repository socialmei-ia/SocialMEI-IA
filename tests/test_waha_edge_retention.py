"""Exercise retention against the captured edge with its opt-in overlay applied."""

from contextlib import ExitStack
import hashlib
import hmac
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "deploy/production-overlay/20261127/edge/app"
RETENTION_PATCH = ROOT / "deploy/production-candidates/edge-delivered-retention.patch"
SECRET = "unit-test-key-not-a-production-credential"
BINDING = {
    "workspace_id": 1,
    "account_id": "105976@c.us",
    "instance": "edge-fixture",
    "session": "default",
    "hmac_key": SECRET,
}


def load_module(name, directory):
    spec = importlib.util.spec_from_file_location(name, directory / "app" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EdgeDeliveredRetentionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack()
        cls.addClassCleanup(cls.resources.close)
        patched = Path(cls.resources.enter_context(TemporaryDirectory()))
        shutil.copytree(SOURCE, patched / "app")
        subprocess.run(["git", "apply", "--no-index", str(RETENTION_PATCH)], cwd=patched, check=True)
        receiver = load_module("waha_durable_receiver", patched)
        cls.resources.enter_context(patch.dict(sys.modules, {"waha_durable_receiver": receiver}))
        cls.service = load_module("waha_durable_service", patched)

    def setUp(self):
        context = ExitStack()
        self.addCleanup(context.close)
        self.directory = Path(context.enter_context(TemporaryDirectory())) / "spool"
        context.enter_context(patch.dict("os.environ", {"WAHA_INGRESS_AFTER": "100"}))

    def receiver(self, *, retain=0, max_bytes=8 * 1024 * 1024):
        return self.service.CapacityGuardedReceiver(
            self.directory, BINDING, max_bytes=max_bytes, min_free_bytes=1, retain_seconds=retain,
        )

    @staticmethod
    def delivery(name):
        data = json.dumps({
            "event": "message", "session": BINDING["session"], "engine": "WEBJS",
            "me": {"id": BINDING["account_id"]},
            "payload": {"id": name, "timestamp": 120, "fixture": "x" * 32000},
        }).encode()
        signature = hmac.new(SECRET.encode(), data, hashlib.sha512).hexdigest()
        return data, signature, "sha512"

    @staticmethod
    def rows(receiver):
        with receiver.db() as connection:
            return {
                row[0]: row[1:] for row in connection.execute(
                    "SELECT key,body,signature,state,attempts FROM queue"
                )
            }

    @staticmethod
    def ok(*_):
        return 200, {"processed": 1, "ignored": 0, "duplicates": 0}

    def test_default_keeps_delivered_payload_and_opt_in_keeps_dedup_receipt(self):
        receiver = self.receiver()
        delivery = self.delivery("delivered")
        # The direct call exercises the signed spool. Admission disk is tested separately.
        key = self.service.DurableReceiver.accept(receiver, *delivery)
        self.assertTrue(receiver.deliver_one(self.ok, now=1000))
        self.assertEqual(receiver.maintain(5000), 0)
        self.assertEqual(self.rows(receiver)[key], (*delivery[:2], "delivered", 1))
        receiver = self.receiver(retain=3600)
        self.assertEqual(receiver.maintain(4600), 0)
        self.assertEqual(receiver.maintain(4601), 1)
        reopened = self.receiver()
        self.assertEqual(self.service.DurableReceiver.accept(reopened, *delivery), key)
        self.assertEqual(self.rows(reopened)[key], (b"", "", "delivered", 1))
        self.assertFalse(reopened.deliver_one(self.fail, now=10000))

    def test_pending_and_quarantine_keep_original_bytes_after_redaction(self):
        receiver = self.receiver(retain=3600)
        inputs = [self.delivery(name) for name in ("delivered", "quarantine", "uncertain")]
        for index, item in enumerate(inputs):
            self.service.DurableReceiver.accept(receiver, *item)
            key = hashlib.sha256(item[0]).hexdigest()
            with receiver.db() as connection:
                connection.execute("UPDATE queue SET created=? WHERE key=?", (900 + index, key))
        self.assertTrue(receiver.deliver_one(self.ok, now=1000))
        self.assertTrue(receiver.deliver_one(lambda *_: (422, {}), now=1000))
        self.assertTrue(receiver.deliver_one(lambda *_: (503, {}), now=1000))
        self.assertEqual(receiver.maintain(5000), 1)
        rows = self.rows(receiver)
        self.assertEqual(rows[hashlib.sha256(inputs[1][0]).hexdigest()], (*inputs[1][:2], "quarantined", 1))
        self.assertEqual(rows[hashlib.sha256(inputs[2][0]).hexdigest()], (*inputs[2][:2], "pending", 1))
        self.assertEqual(receiver.queue_statistics(5000)["pending"], (1, 4098))

        def recovered(*parts):
            self.assertEqual(parts, inputs[2])
            return self.ok()

        self.assertTrue(receiver.deliver_one(recovered, now=5000))

    def test_bounded_batch_releases_pages_without_removing_receipt_rows(self):
        receiver = self.receiver(retain=3600)
        for number in range(70):
            key = self.service.DurableReceiver.accept(receiver, *self.delivery(str(number)))
            with receiver.db() as connection:
                connection.execute(
                    "UPDATE queue SET state='delivered', next_attempt=1000 WHERE key=?", (key,),
                )
        self.assertEqual(receiver.maintain(5000), 64)
        self.assertEqual(receiver.maintain(5000), 6)
        self.assertEqual(receiver.maintain(5000), 0)
        self.assertEqual(receiver.counts(), {"delivered": 70})
        receiver.max_bytes = receiver.path.stat().st_size
        with patch.object(self.service.os, "statvfs", create=True,
                          return_value=SimpleNamespace(f_bavail=1024, f_frsize=4096)):
            self.assertTrue(receiver.capacity_ok())
        with patch.object(self.service.os, "statvfs", create=True,
                          return_value=SimpleNamespace(f_bavail=0, f_frsize=4096)):
            self.assertFalse(receiver.capacity_ok())


if __name__ == "__main__":
    unittest.main()
