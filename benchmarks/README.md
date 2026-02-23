# ORM Throughput Benchmarks

Benchmark suite comparing **sqlorm** (using `AsyncpgEngine`) against SQLAlchemy and Tortoise ORM.

The benchmarks use sqlorm's `AsyncpgEngine` class to manage connection pools and execute queries.

## Setup

1. Install dependencies:
```bash
pip install -r benchmarks/requirements.txt
```

2. Create a PostgreSQL database:
```bash
createdb sqlorm_benchmark
```

3. Set environment variable (optional):
```bash
export BENCHMARK_DATABASE_URL="postgresql://user:pass@localhost/sqlorm_benchmark"
```

## Running Benchmarks

### Sequential Benchmark

Tests individual operations with warmup and detailed latency percentiles:

```bash
# Full benchmark
python benchmarks/benchmark.py

# With custom settings
python benchmarks/benchmark.py --db-url postgresql://localhost/mydb --iterations 5000

# Only sqlorm (skip others)
python benchmarks/benchmark.py --skip-sqlalchemy --skip-tortoise

# Export results
python benchmarks/benchmark.py --export-json results.json
```

**Options:**
- `--db-url`: Database connection URL
- `--iterations, -n`: Operations per benchmark (default: 1000)
- `--bulk-size`: Rows per bulk operation (default: 100)
- `--skip-sqlalchemy`: Skip SQLAlchemy tests
- `--skip-tortoise`: Skip Tortoise tests
- `--export-json`: Export results to JSON file

### Concurrent Benchmark

Tests performance under concurrent load:

```bash
# Run with 50 concurrent workers
python benchmarks/concurrent_benchmark.py

# High concurrency test
python benchmarks/concurrent_benchmark.py --concurrency 100 --duration 30

# Quick test
python benchmarks/concurrent_benchmark.py -c 20 -d 5
```

**Options:**
- `--db-url`: Database connection URL
- `--concurrency, -c`: Number of concurrent workers (default: 50)
- `--duration, -d`: Seconds per benchmark (default: 10)
- `--skip-sqlalchemy`: Skip SQLAlchemy tests
- `--skip-tortoise`: Skip Tortoise tests

## Benchmarks Performed

### Sequential (`benchmark.py`)
- `single_insert`: Insert one row per operation
- `bulk_insert_N`: Insert N rows in a transaction
- `select_by_id`: Fetch single row by primary key
- `select_all_100`: Fetch 100 rows
- `select_filtered`: Fetch rows with WHERE clause
- `update_by_id`: Update single row

### Concurrent (`concurrent_benchmark.py`)
- `read`: Random primary key lookups
- `write`: Insert new rows
- `mixed_80_20`: 80% reads, 20% writes
- `transaction`: Read-modify-write in transaction

## Metrics

- **Throughput**: Operations per second
- **Latency**: Average, P50, P95, P99, min/max in milliseconds
- **Errors**: Failed operations (concurrent only)

## Example Output

```
================================================================================
COMPARISON SUMMARY
================================================================================

single_insert:
------------------------------------------------------------
  ORM                     ops/sec     avg ms     p95 ms
------------------------------------------------------------
  sqlorm                   12,450      0.078      0.095 *
  tortoise                  8,320      0.118      0.145
  sqlalchemy                7,890      0.124      0.156
```

`*` indicates the fastest ORM for that benchmark.
