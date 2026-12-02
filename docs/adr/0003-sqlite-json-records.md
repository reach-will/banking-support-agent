# ADR 0003: SQLite storage with one JSON record per row

- Status: accepted
- Date: 2026-12-02

## Context

The ported tools (ADR 0001 amendment) read and change the bank's data as nested dicts: `db.accounts.data[account_id]["balance"] = ...`. Grading compares the final data with tau2's expected states, type-exact. tau2 stores values as written: field order, ints vs floats, strings such as `"$0.00"`, records that lack fields other records have.

## Decision

- **One SQLite table per tau2 table** (23 tables, tau2's `TransactionalDB` fields): `seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE, record TEXT CHECK (json_valid(record))`. `seq` keeps insertion order, which tau2's dicts have and which "first match" logic in some tools depends on.
- **Unit of work per tool call** (`Bank.session()` in `src/bankagent/store.py`): the tools get a view shaped like tau2's database. A table is loaded on first access; when the call ends, inserts, changed records and deletes are written in one transaction. As in tau2, changes made before a tool raises are kept.
- **In memory by default** (`:memory:`); a file path works too.
- **Typed columns deferred** to the Postgres step, if ever: the project's showcase is the agent and its evaluation, not the bank's schema.

## Consequences

- Exact by construction: JSON round-trips Python's ints, floats, booleans, strings and nulls unchanged. The conformance test confirms it for all 97 tasks, including tau2's own database hash.
- Queries over fields go through the ported Python filters (`db_query.py`), not SQL. Fine for a few hundred records per table; SQLite's `json_extract` is there if a query ever needs SQL.
- No foreign keys or column types protect the data; the tools' own checks are all tau2 has too.

## Alternatives considered

- **Typed columns plus a JSON `extra` column** (as in `banking-support-agent`): shows data modelling, but every format quirk tau2 writes must be handled; that project needed several commits for it.
- **Plain Python dicts in memory** (as tau2): simplest, but no transactions and nothing to carry over to a real database later.
