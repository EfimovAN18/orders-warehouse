"""Load versioned order snapshots into a local SQLite warehouse."""
import argparse
import csv
import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

COLUMNS = ("order_id", "ordered_on", "channel", "amount_cents", "status", "revision")
UPSERT = """
INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT(order_id) DO UPDATE SET
    ordered_on = excluded.ordered_on,
    channel = excluded.channel,
    amount_cents = excluded.amount_cents,
    status = excluded.status,
    revision = excluded.revision
WHERE excluded.revision > orders.revision
"""


def load(db, source):
    changed = 0
    with source.open(newline="", encoding="utf-8") as input_file, db:
        reader = csv.DictReader(input_file)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{source}: unexpected CSV header")
        db.execute("BEGIN IMMEDIATE")
        for row in reader:
            try:
                order_id = int(row["order_id"])
                ordered_on = date.fromisoformat(row["ordered_on"]).isoformat()
                amount = int(row["amount_cents"])
                revision = int(row["revision"])
                values = (order_id, ordered_on, row["channel"], amount, row["status"], revision)
                if None in row or min(order_id, amount, revision) <= 0:
                    raise ValueError("invalid row width, identifier, amount or revision")
                if row["channel"] not in ("web", "app") or row["status"] not in ("paid", "cancelled"):
                    raise ValueError("invalid channel or status")
                previous = db.execute(
                    "SELECT * FROM orders WHERE order_id = ?", (order_id,)
                ).fetchone()
                if previous and revision == previous[-1] and previous != values:
                    raise ValueError("conflicting payload for the same order revision")
                changed += db.execute(UPSERT, values).rowcount
            except (TypeError, ValueError, OverflowError, sqlite3.IntegrityError) as error:
                raise ValueError(f"{source}:{reader.line_num}: {error}") from error
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("warehouse.db"))
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("load")
    ingest.add_argument("batches", nargs="+", type=Path)
    commands.add_parser("report")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db, timeout=15)) as db:
        db.executescript(Path(__file__).with_name("schema.sql").read_text())
        if args.command == "load":
            for batch in args.batches:
                try:
                    print(f"{batch}: {load(db, batch)} rows changed")
                except ValueError as error:
                    parser.exit(1, f"{error}\n")
        else:
            result = db.execute("SELECT * FROM daily_sales ORDER BY ordered_on, channel")
            writer = csv.writer(sys.stdout, lineterminator="\n")
            writer.writerow(column[0] for column in result.description)
            writer.writerows(result)


if __name__ == "__main__":
    main()
