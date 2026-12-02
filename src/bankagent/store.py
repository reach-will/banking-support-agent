"""SQLite storage for the bank's data, with a per-call unit of work.

Layout: one SQLite table per tau2 table, each row one record stored as JSON
(ADR 0003). JSON keeps exactly what tau2 stores: field order, ints vs floats,
missing fields, strings such as "$0.00".

The tools (ported from tau2) read and mutate plain dicts: ``db.accounts.data[id]``.
``Bank.session()`` hands them a view with that shape. A table is loaded from
SQLite on first access; when the session ends, every inserted, changed or
deleted record is written back in one transaction. Like tau2's in-memory
database, changes made before a tool raises are kept.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterator, MutableMapping
from contextlib import contextmanager
from typing import Any

Record = dict[str, Any]
State = dict[str, dict[str, Record]]  # table -> record id -> record

# tau2's TransactionalDB fields, in its order.
TABLES = (
    "users",
    "accounts",
    "debit_cards",
    "referrals",
    "credit_card_applications",
    "user_discoverable_tools",
    "user_discoverable_tool_calls",
    "verification_history",
    "credit_card_transaction_history",
    "cash_back_disputes",
    "bank_account_transaction_history",
    "credit_card_accounts",
    "agent_discoverable_tools",
    "task_config",
    "human_transfer_requests",
    "transaction_disputes",
    "credit_card_orders",
    "debit_card_orders",
    "credit_card_closure_reasons",
    "credit_card_account_flags",
    "credit_limit_increase_requests",
    "payment_history",
    "debit_card_disputes",
)


def _dumps(record: Record) -> str:
    return json.dumps(record, ensure_ascii=False)


class TrackedTable(MutableMapping):
    """A table's records as an ordered dict, loaded lazily, with change tracking."""

    def __init__(self, conn: sqlite3.Connection, name: str) -> None:
        self._conn = conn
        self._name = name
        self._records: dict[str, Record] | None = None
        self._original: dict[str, str] = {}

    def _load(self) -> dict[str, Record]:
        if self._records is None:
            rows = self._conn.execute(
                f'SELECT id, record FROM "{self._name}" ORDER BY seq'
            ).fetchall()
            self._records = {rid: json.loads(raw) for rid, raw in rows}
            self._original = dict(rows)
        return self._records

    def __getitem__(self, key: str) -> Record:
        return self._load()[key]

    def __setitem__(self, key: str, value: Record) -> None:
        self._load()[key] = value

    def __delitem__(self, key: str) -> None:
        del self._load()[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._load())

    def __len__(self) -> int:
        return len(self._load())

    def flush(self) -> None:
        """Write inserts, updates and deletes back to SQLite (caller commits)."""
        if self._records is None:
            return
        for rid in self._original.keys() - self._records.keys():
            self._conn.execute(f'DELETE FROM "{self._name}" WHERE id = ?', (rid,))
        for rid, record in self._records.items():
            raw = _dumps(record)
            if rid not in self._original:
                self._conn.execute(
                    f'INSERT INTO "{self._name}" (id, record) VALUES (?, ?)', (rid, raw)
                )
            elif raw != self._original[rid]:
                self._conn.execute(
                    f'UPDATE "{self._name}" SET record = ? WHERE id = ?', (raw, rid)
                )


class TableView:
    """What a tool sees as ``db.<table>``: ``.data`` and ``.notes``."""

    def __init__(self, data: TrackedTable, notes: str) -> None:
        self.data = data
        self.notes = notes


class TransactionalDB:
    """Session view with one attribute per table, shaped like tau2's TransactionalDB."""

    def __init__(self, conn: sqlite3.Connection, notes: dict[str, str]) -> None:
        self._tables = {name: TrackedTable(conn, name) for name in TABLES}
        for name in TABLES:
            setattr(self, name, TableView(self._tables[name], notes.get(name, "")))

    def flush(self) -> None:
        for table in self._tables.values():
            table.flush()


class Bank:
    """The bank's database in SQLite (in memory by default)."""

    def __init__(self, path: str = ":memory:") -> None:
        self.conn = sqlite3.connect(path, isolation_level=None)
        self.notes: dict[str, str] = {}
        for name in TABLES:
            self.conn.execute(
                f'CREATE TABLE IF NOT EXISTS "{name}" ('
                "seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                "id TEXT NOT NULL UNIQUE, "
                "record TEXT NOT NULL CHECK (json_valid(record)))"
            )

    @classmethod
    def from_state(cls, state: State, notes: dict[str, str] | None = None) -> Bank:
        bank = cls()
        bank.notes = dict(notes or {})
        with bank.conn:
            for name in TABLES:
                bank.conn.executemany(
                    f'INSERT INTO "{name}" (id, record) VALUES (?, ?)',
                    [(rid, _dumps(rec)) for rid, rec in state.get(name, {}).items()],
                )
        return bank

    def dump(self) -> State:
        """Every table's records, in insertion order."""
        return {
            name: {
                rid: json.loads(raw)
                for rid, raw in self.conn.execute(
                    f'SELECT id, record FROM "{name}" ORDER BY seq'
                )
            }
            for name in TABLES
        }

    def tau2_hash(self) -> str:
        """tau2's database hash (``get_dict_hash(TransactionalDB.model_dump())``):
        sha256 of the sorted-key JSON of every table's data and notes."""
        dump = self.dump()
        model = {name: {"data": dump[name], "notes": self.notes.get(name, "")} for name in TABLES}
        return hashlib.sha256(json.dumps(model, sort_keys=True, default=str).encode()).hexdigest()

    @contextmanager
    def session(self) -> Iterator[TransactionalDB]:
        """A view for one tool call; its changes are saved in one transaction,
        also when the call raises (tau2 keeps partial changes too)."""
        view = TransactionalDB(self.conn, self.notes)
        try:
            yield view
        finally:
            self.conn.execute("BEGIN")
            try:
                view.flush()
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            self.conn.execute("COMMIT")
