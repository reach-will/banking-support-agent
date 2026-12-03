# 0003: SQLite with one JSON record per row

- Status: accepted
- Date: 2026-12-02

## Context

The bank's tools ([0001](0001-foundation-and-data.md)) read and change records as nested dictionaries, e.g. `db.accounts.data[account_id]["balance"] = ...`. Grading compares the final data with the expected states exactly, including types. The source data stores values as written: field order, integers vs floats, strings such as `"$0.00"`, and records that lack fields other records have.

## Decision

- **One SQLite table per bank table** (23 tables): `seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE, record TEXT CHECK (json_valid(record))`. `seq` keeps insertion order, which some tools' "first match" logic depends on.
- **A unit of work per tool call** (`Bank.session()` in `src/bankagent/store.py`). Tools get a dictionary-shaped view; a table is loaded on first access, and when the call ends its inserts, updates and deletes are written in one transaction. Changes made before a tool fails are kept, matching the source environment.
- **In memory by default**, or a file.

## Consequences

- Exact by construction: JSON round-trips integers, floats, booleans, strings and nulls unchanged. The conformance test confirms it for all 97 scenarios.
- Field filters run in Python over a table's records, not in SQL. Fine at a few hundred records per table; SQLite's `json_extract` is available if a query needs SQL.
- No column types or foreign keys guard the data; the tools' own validation is what protects it, as in the source environment.

## Alternatives considered

- **Typed columns plus a JSON column for irregular fields:** a richer schema, but every irregular value the tools write needs special handling, and each mismatch breaks the exact comparison.
- **Plain dictionaries in memory:** simplest, but no transactions and nothing that carries over to a real database.
