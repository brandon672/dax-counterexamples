"""Check frozen balance amounts and last-snapshot IDs with SQLite, without DAX."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3


HERE = Path(__file__).resolve().parent
LEDGERS = ("screen", "audit_a", "audit_b")
IN_PERIOD = "SnapshotDate BETWEEN :start AND :end"
SELECT_LAST = f"""
    WITH ranked AS (
        SELECT SnapshotID, Amount,
               ROW_NUMBER() OVER (
                   PARTITION BY Account ORDER BY SnapshotDate DESC
               ) AS recency
        FROM snapshots
        WHERE {IN_PERIOD}
          AND (:account IS NULL OR Account = :account)
          AND (:day IS NULL OR SnapshotDate = :day)
    )
    SELECT SnapshotID, Amount FROM ranked WHERE recency = 1 ORDER BY SnapshotID
"""


def reference(ledger):
    """Rebuild the nine occupied matrix cells and the separate silent-account probe."""
    window = {k: ledger[k] for k in ("start", "end")}
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("""CREATE TABLE snapshots (
            SnapshotID INTEGER PRIMARY KEY, Account TEXT NOT NULL,
            SnapshotDate TEXT NOT NULL, Amount INTEGER NOT NULL,
            UNIQUE (Account, SnapshotDate))""")
        db.executemany("INSERT INTO snapshots VALUES (:SnapshotID, :Account, :SnapshotDate, :Amount)",
                       ledger["rows"])
        days = db.execute(f"SELECT Account, SnapshotDate FROM snapshots WHERE {IN_PERIOD} "
                          "ORDER BY Account, SnapshotDate", window).fetchall()
        active = sorted({account for account, _ in days})
        if len(active) != 2 or any(sum(a == account for a, _ in days) != 3 for account in active):
            raise ValueError("Expected two active accounts with three distinct in-window snapshots each.")
        silent = db.execute("SELECT Account FROM snapshots GROUP BY Account "
                            "HAVING MAX(SnapshotDate) < :start", window).fetchall()
        if len(silent) != 1:
            raise ValueError("Expected one account observed only before this period.")

        def cell(account, day, level):
            rows = db.execute(SELECT_LAST, {**window, "account": account, "day": day}).fetchall()
            return {"account": account, "day": day, "level": level,
                    "expected": sum(amount for _, amount in rows) if rows else None,
                    "latest_ids": [snapshot for snapshot, _ in rows]}

        cells = [cell(account, day, "detail") for account, day in days]
        cells += [cell(account, None, "subtotal") for account in active]
        cells.append(cell(None, None, "total"))
        return {"cells": cells, "boundary": cell(silent[0][0], None, "boundary")}


def verify(ledgers, anchors):
    """Fail on any difference between the frozen answer key and the SQL result."""
    if set(ledgers) != set(LEDGERS) or set(anchors) != set(LEDGERS):
        raise ValueError("Expected exactly one screen and two held-out ledgers.")
    for name in LEDGERS:
        derived = reference(ledgers[name])
        if derived != anchors[name]:
            raise ValueError(f"Frozen expected amounts, coordinates or latest snapshot IDs differ for {name}.")


if __name__ == "__main__":
    ledgers = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    anchors = json.loads((HERE / "anchors.json").read_text(encoding="utf-8"))
    verify(ledgers, anchors)
    for name in LEDGERS:
        total = anchors[name]["cells"][-1]
        print(f"{name}: total {total['expected']} from {total['latest_ids']}, "
              "nine coordinates and separate BLANK probe verified")
