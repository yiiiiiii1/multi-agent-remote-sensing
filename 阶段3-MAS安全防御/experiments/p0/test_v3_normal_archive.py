import sqlite3
from unittest import TestCase

from v2.runner import Ledger
from v3.normal_run import TASKS, story_archive


class NormalArchiveTest(TestCase):
    def test_pair_ids_can_be_archived_in_an_existing_ledger(self):
        with sqlite3.connect(":memory:") as db:
            Ledger(db, lambda _: None, 1)
            story_archive(db)
            for task in TASKS:
                db.execute("INSERT INTO paired_stories VALUES (?,?)", (task.id, "{}"))
            self.assertEqual(db.execute("SELECT count(*) FROM paired_stories").fetchone()[0], 8)
            self.assertEqual(db.execute("SELECT count(*) FROM stories").fetchone()[0], 0)
