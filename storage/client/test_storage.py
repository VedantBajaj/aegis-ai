"""Run in the client image without contacting the storage services."""
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg

import storage


class StorageTests(unittest.TestCase):
    # Repeating the bootstrap must skip old SQL and execute new changes in order.
    def test_pending_suffix(self):
        files = [("001.sql", "aa", "one"), ("002.sql", "bb", "two")]
        self.assertEqual(storage.pending(files, []), files)
        self.assertEqual(storage.pending(files, [("001.sql", "aa")]), files[1:])
        self.assertEqual(storage.pending(files, [("001.sql", "aa"), ("002.sql", "bb")]), [])

    # Never let a changed, removed or reordered migration pass as already applied.
    def test_history_mismatch(self):
        for old in [[("001.sql", "changed")], [("002.sql", "bb")],
                    [("001.sql", "aa"), ("002.sql", "bb")]]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                storage.pending([("001.sql", "aa", "one")], old)
        with self.assertRaises(ValueError):
            storage.pending([], [])

    # Require the caller to identify an existing run, even after a fresh container starts.
    def test_persistence_check_never_reseeds(self):
        run = str(uuid4())
        with patch.object(storage, "write") as write, patch.object(storage, "read") as read:
            storage.main(["read", run])
            read.assert_called_once_with(run)
            write.assert_not_called()
            with self.assertRaises(ValueError):
                storage.main(["write", "not-a-uuid"])
            write.assert_not_called()

    # A refused connection cannot stand in for authentication enforcement.
    def test_outage_is_not_rejection(self):
        with patch.object(storage, "connect", side_effect=psycopg.OperationalError("offline")):
            with self.assertRaisesRegex(RuntimeError, "inconclusive"):
                storage.denied()

    # This comparison guards against a stale object being returned for a different ID.
    def test_receipt_is_specific_to_run(self):
        first, second = str(uuid4()), str(uuid4())
        self.assertNotEqual(storage.receipt(first), storage.receipt(second))
        self.assertIn(first.encode(), storage.receipt(first))
