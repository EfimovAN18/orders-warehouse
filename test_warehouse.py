import sqlite3
import tempfile
import unittest
from pathlib import Path

from warehouse import COLUMNS, load

ROOT = Path(__file__).parent
FIRST = ROOT / "batches/01_initial.csv"
SECOND = ROOT / "batches/02_updates.csv"


class WarehouseTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        self.assertEqual(load(self.db, FIRST), 3)

    def sales(self):
        return self.db.execute("SELECT * FROM daily_sales ORDER BY 1, 2").fetchall()

    def test_cancellation_and_replay(self):
        self.assertEqual(load(self.db, SECOND), 3)
        expected = [
            ("2026-11-01", "app", 2, 0, 16000),
            ("2026-11-01", "web", 0, 1, 0),
            ("2026-11-02", "web", 2, 0, 8890),
        ]
        self.assertEqual(self.sales(), expected)
        for batch in (FIRST, SECOND):
            self.assertEqual(load(self.db, batch), 0)
            self.assertEqual(self.sales(), expected)

    def test_failed_batch_rolls_back_even_after_valid_row(self):
        before = self.sales()
        for bad_row in (
            "101,2026-11-01,web,5901,paid,1",  # same revision, different amount
            "200,2026-11-31,app,300,paid,1",
            "201,2026-11-01,app,-100,paid,1",
        ):
            with self.subTest(row=bad_row), tempfile.TemporaryDirectory() as tmp:
                batch = Path(tmp) / "batch.csv"
                rows = [",".join(COLUMNS), "102,2026-11-01,app,12900,cancelled,2", bad_row]
                batch.write_text("\n".join(rows), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "batch.csv:3:"):
                    load(self.db, batch)
                self.assertEqual(self.sales(), before)
                self.assertFalse(self.db.in_transaction)
