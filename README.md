# sqlorm

A minimal, async-first ORM for PostgreSQL built on top of `asyncpg`. Built from scratch as a learning exercise to understand ORM internals: identity map, unit of work, session lifecycle, and query building.

---

## Target API

```python
async with Session(engine) as s:
    u = await s.get(User, 1)
    u.name = "Mitanshu"
    s.add(Post(user_id=u.id, title="hi"))
    await s.commit()

users = await s.query(User).where(User.age > 18).order_by(User.id).limit(10).all()
```

---

## Ground Rules

- **Postgres + `asyncpg` only** — one DB, one driver, no abstraction hell.
- **Async only** — no sync support.
- **Parameterized SQL only** — no string concatenation anywhere.
- **Session is the single owner** of connection + transaction scope.
- **Everything is tested** — no ghost debugging.

---

## Architecture

```
sqlorm/
├── __init__.py           # public exports
├── engine.py             # Engine: pool + acquire + execute + fetch + transaction()
├── base.py               # declarative_base() → returns Model class w/ ModelMeta
├── mapper.py             # ModelMeta metaclass: collects Columns, sets __table__
├── schema.py             # Table, MetaData, Column
├── session.py            # Session: identity map + unit of work + flush/commit
├── query.py              # Query builder + expression classes
├── relationships.py      # relationship() descriptor + lazy loader
├── types.py              # Type objects: Int, Text, Bool, Timestamp
├── drivers/
│   ├── __init__.py
│   └── asyncpg.py        # AsyncpgDriver: wraps asyncpg.create_pool
└── pools/
    └── queue.py          # (future) custom pool lifecycle

tests/
├── conftest.py           # DB setup/teardown
├── test_engine.py
├── test_mapper.py
├── test_session.py
├── test_query.py
└── test_relationships.py
```

---

## Layer Design

### Engine — Connection Factory

The Engine owns the **connection pool**. It knows nothing about models or transactions — just how to hand out connections and run raw SQL.

```python
engine = Engine("postgresql://user:pass@localhost/db")

# raw execution
await engine.execute("INSERT INTO users(name) VALUES($1)", "Mitanshu")
rows = await engine.fetch("SELECT * FROM users")

# transaction context manager
async with engine.transaction() as conn:
    await conn.execute(...)
    await conn.execute(...)
    # commits on exit, rolls back on exception
```

### Session — Unit of Work

The Session acquires **one connection** when it opens, begins a transaction, and holds all pending changes in memory until `commit()` is called.

```
Session opens  → acquire connection → begin transaction
  user: s.add()  → object goes into session.new   (in memory only)
  user: obj.x=1  → object goes into session.dirty (in memory only)
  user: s.delete()→ object goes into session.deleted
  user: commit() → flush() → INSERT/UPDATE/DELETE all at once → COMMIT
                           or → ROLLBACK on any failure
Session closes → release connection back to pool
```

Consistency (the C in ACID) is controlled at the **program level** — the user decides when to commit. The session guarantees atomicity within that commit boundary.

### Identity Map

The session keeps a dict `{(ModelClass, pk): instance}`. When you call `session.get(User, 1)` twice, you get back the exact same Python object — no duplicate DB queries, no stale shadow copies.

```python
u1 = await s.get(User, 1)
u2 = await s.get(User, 1)
assert u1 is u2  # True — same object, one query
```

### Dirty Tracking

Models override `__setattr__` to notify the session when an attribute changes. The session marks the instance as dirty. On `flush()`, only dirty instances are UPDATEd.

---

## 6-Week Build Plan (1–2 hrs/day, 5 days/week)

### Week 1 — Engine Layer

**Goal:** solid async engine + transactions + test harness you trust.

| Day | Task |
|-----|------|
| 1 | Fix `AsyncpgDriver`: `await asyncpg.create_pool(dsn=..., min_size=..., max_size=...)`. Wire `Engine` with `acquire()`, `execute()`, `fetch()`, `fetchrow()`. Test: `SELECT 1`. |
| 2 | Add `engine.transaction()` async context manager. COMMIT on success, ROLLBACK on exception. Test: rollback actually rolls back. |
| 3 | Add `Result` helper wrapping `asyncpg.Record` — don't leak driver internals into the rest of the ORM. |
| 4 | Add `before_execute` / `after_execute` hooks on `Engine` for logging/timing. |
| 5 | Set up `tests/conftest.py` with local Postgres + table create/drop per suite. Make tests deterministic. |

**Deliverable:** a clean engine layer with working pool, transactions, and tests.

---

### Week 2 — Mapping (Models → Tables)

**Goal:** define models declaratively and map them to tables.

| Day | Task |
|-----|------|
| 6 | Create `schema.py`: `Column(name, type, primary_key, nullable, default)`, `Table(name, columns)`, `MetaData` registry. Fix `Column` in `types.py` (`primary_key: bool`, add `name` field). |
| 7 | Write `ModelMeta` metaclass in `mapper.py`: inspect class body, collect `Column`s, attach `__table__`. Fix `base.py`: `declarative_base()` returns a class with `ModelMeta`. |
| 8 | Add proper type objects (`Int`, `Text`, `Bool`, `Timestamp`) in `types.py` to replace raw `pg_type: str`. |
| 9 | Implement `insert(engine, instance)` → `INSERT INTO ... RETURNING id`. Implement `Model.from_row(cls, row)`. |
| 10 | Implement `engine.select_one(model_class, pk)` + stub `Session.get()`. Test: insert + fetch by PK. |

**Deliverable:** you can define models and round-trip objects through the DB.

---

### Week 3 — Session + Identity Map

**Goal:** the Session returns the *same Python object* for the same DB row.

| Day | Task |
|-----|------|
| 11 | Create `session.py`: `Session(engine)` with `identity_map`, `new`, `dirty`, `deleted`. |
| 12 | `Session.get(Model, pk)` → hits identity_map first, queries DB on miss, stores result. Test: same object returned twice. |
| 13 | Dirty tracking: `Model.__setattr__` notifies session. Session marks instance dirty. Test: attribute set → appears in `session.dirty`. |
| 14 | `session.add(instance)` → `new`. `session.delete(instance)` → `deleted`. Test: bookkeeping. |
| 15 | Make `Session` an async context manager. Rollback on exception, release connection on exit. |

**Deliverable:** session semantics — not just raw connections.

---

### Week 4 — Unit of Work (flush/commit) + Query Builder

**Goal:** `commit()` persists new/dirty/deleted atomically. Basic filtering works.

| Day | Task |
|-----|------|
| 16 | `flush()` for inserts: generate INSERT per `new` item, set returned PK on instance, add to identity_map. |
| 17 | `flush()` for updates: generate `UPDATE ... SET col=$1 WHERE id=$N` for each `dirty` instance. |
| 18 | `flush()` for deletes: `DELETE WHERE id=$1`, remove from identity_map. |
| 19 | `commit()` = wrap `flush()` in a transaction. `rollback()` = clear pending state. Test atomicity. |
| 20 | `Query(Model, session)` with `.where(expr)`, `.limit(n)`, `.offset(n)`, `.order_by(col)`, `.all()`. Expression classes: `ColumnRef`, `BinaryExpr`. `User.age > 18` via `__gt__` on Column descriptor. |

**Deliverable:** full CRUD + query filtering. Core ORM done.

---

### Week 5 — Relationships

**Goal:** basic one-to-many lazy loading via the session.

| Day | Task |
|-----|------|
| 21 | `relationship(target_model, foreign_key)` descriptor in `relationships.py`. |
| 22 | Lazy loader: `__get__` on descriptor issues `SELECT * FROM posts WHERE user_id=$1`. Materializes into identity map. |
| 23 | Backref support: `post.user` resolves via FK to already-loaded or fetched User. |
| 24 | (Optional) Eager loading: `selectinload` style — load all related in one `WHERE user_id = ANY($1)`. |
| 25 | Relationship persistence: appending to `user.posts` sets `post.user_id = user.id`. |

**Deliverable:** basic relationships without N+1 foot-guns.

---

### Week 6 — Polish

**Goal:** usable, less fragile, documented.

| Day | Task |
|-----|------|
| 26 | `MetaData.create_all(engine)` — emit `CREATE TABLE IF NOT EXISTS` from model definitions. |
| 27 | Unique/index constraints in Column metadata → included in generated DDL. |
| 28 | Per-field dirty tracking: record original values at load time — only UPDATE changed columns. |
| 29 | Connection hygiene: assert no leaks, test cancellation safety (simulate task cancel mid-query). |
| 30 | Write 3 example scripts: basic CRUD, relationships, query filters. Update this README. |

**Deliverable:** a mini ORM you can demo and explain.

---

## Current State

> As of the start of the project.

| File | Status | Notes |
|------|--------|-------|
| `drivers/asyncpg.py` | ⚠️ Buggy | `create_pool` called with wrong args and not `await`ed |
| `main.py` | ⚠️ Broken | Calls `get_connector_object()` which doesn't exist |
| `types.py` | 🟡 Partial | `Column` missing `name` field; `primary_key` typed as `str` not `bool` |
| `base.py` | ❌ Broken | Returns undefined `Base` |
| `session.py` | ❌ Missing | |
| `mapper.py` | ❌ Missing | |
| `schema.py` | ❌ Missing | |
| `query.py` | ❌ Missing | |
| `tests/` | ❌ Missing | |

Fix Week 1 completely before moving to Week 2. A shaky engine means every layer above it is unreliable.

---

## Concepts to Study Alongside (10–20 min/day)

- **Unit of Work pattern** — Fowler's PoEAA
- **Identity Map pattern** — Fowler's PoEAA  
- **Data Mapper vs Active Record** — you're building Data Mapper
- SQLAlchemy docs on: session lifecycle, identity map, unit of work (read for ideas, not code)
