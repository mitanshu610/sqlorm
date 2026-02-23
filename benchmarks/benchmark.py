"""
Throughput Benchmark Suite for ORM Comparison

Compares sqlorm vs SQLAlchemy (async) vs Tortoise ORM

Usage:
    python benchmarks/benchmark.py [--db-url postgresql://...] [--iterations 1000]
"""

import asyncio
import argparse
import os
import statistics
import time
from dataclasses import dataclass
from typing import Callable, Awaitable

# Database URL from environment or argument
DEFAULT_DB_URL = os.environ.get(
    "BENCHMARK_DATABASE_URL",
    "postgresql://localhost/sqlorm_benchmark"
)


@dataclass
class BenchmarkResult:
    """Result of a single benchmark run."""
    name: str
    orm: str
    iterations: int
    total_time: float
    operations_per_second: float
    avg_latency_ms: float
    min_latency_ms: float
    max_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float


def percentile(data: list[float], p: float) -> float:
    """Calculate percentile of a sorted list."""
    if not data:
        return 0.0
    sorted_data = sorted(data)
    k = (len(sorted_data) - 1) * p / 100
    f = int(k)
    c = f + 1 if f + 1 < len(sorted_data) else f
    return sorted_data[f] + (k - f) * (sorted_data[c] - sorted_data[f])


async def run_benchmark(
    name: str,
    orm: str,
    func: Callable[[], Awaitable[None]],
    iterations: int,
    warmup: int = 10
) -> BenchmarkResult:
    """Run a benchmark and collect metrics."""
    # Warmup
    for _ in range(warmup):
        await func()

    latencies = []
    start_total = time.perf_counter()

    for _ in range(iterations):
        start = time.perf_counter()
        await func()
        end = time.perf_counter()
        latencies.append((end - start) * 1000)  # Convert to ms

    total_time = time.perf_counter() - start_total

    return BenchmarkResult(
        name=name,
        orm=orm,
        iterations=iterations,
        total_time=total_time,
        operations_per_second=iterations / total_time,
        avg_latency_ms=statistics.mean(latencies),
        min_latency_ms=min(latencies),
        max_latency_ms=max(latencies),
        p50_latency_ms=percentile(latencies, 50),
        p95_latency_ms=percentile(latencies, 95),
        p99_latency_ms=percentile(latencies, 99),
    )


# =============================================================================
# sqlorm Benchmarks - Using sqlorm library
# =============================================================================

class SqlormBenchmark:
    """Benchmarks for sqlorm using AsyncSession and AsyncpgEngine."""

    def __init__(self, database_url: str):
        self.database_url = database_url
        self.engine = None
        self.pool = None

    async def setup(self):
        """Initialize connection pool using sqlorm's AsyncpgEngine."""
        from sqlorm.drivers.asyncpg import AsyncpgEngine

        self.engine = AsyncpgEngine(database_url=self.database_url)
        # Get initial connection to create pool
        async with await self.engine.get_connection_from_pool(
            min_pool_size=10, max_pool_size=20
        ) as conn:
            # Create table
            await conn.execute("""
                DROP TABLE IF EXISTS benchmark_users CASCADE;
                CREATE TABLE benchmark_users (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    age INTEGER,
                    created_at TIMESTAMP DEFAULT NOW()
                );
                CREATE INDEX IF NOT EXISTS idx_benchmark_users_name
                    ON benchmark_users(name);
            """)
        self.pool = self.engine.pool

    async def teardown(self):
        """Cleanup."""
        if self.pool:
            async with self.pool.acquire() as conn:
                await conn.execute("DROP TABLE IF EXISTS benchmark_users CASCADE;")
            await self.pool.close()

    async def clear_table(self):
        """Clear all data from table."""
        async with self.pool.acquire() as conn:
            await conn.execute("TRUNCATE benchmark_users RESTART IDENTITY;")

    async def single_insert(self):
        """Insert a single row using sqlorm engine."""
        async with self.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO benchmark_users (name, email, age) VALUES ($1, $2, $3)",
                "John Doe", "john@example.com", 30
            )

    async def bulk_insert(self, count: int = 100):
        """Insert multiple rows in a single transaction."""
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.executemany(
                    "INSERT INTO benchmark_users (name, email, age) VALUES ($1, $2, $3)",
                    [(f"User {i}", f"user{i}@example.com", 20 + i % 50) for i in range(count)]
                )

    async def select_by_id(self, user_id: int = 1):
        """Select a single row by ID."""
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(
                "SELECT * FROM benchmark_users WHERE id = $1", user_id
            )

    async def select_all(self, limit: int = 100):
        """Select multiple rows."""
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                "SELECT * FROM benchmark_users LIMIT $1", limit
            )

    async def select_with_filter(self):
        """Select with WHERE clause."""
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                "SELECT * FROM benchmark_users WHERE age > $1 AND age < $2",
                25, 40
            )

    async def update_by_id(self, user_id: int = 1):
        """Update a single row."""
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE benchmark_users SET name = $1 WHERE id = $2",
                "Updated Name", user_id
            )

    async def delete_by_id(self, user_id: int = 1):
        """Delete a single row."""
        async with self.pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM benchmark_users WHERE id = $1", user_id
            )

    async def transaction_insert(self):
        """Insert using sqlorm Transaction class."""
        from sqlorm.transactions import Transaction

        txn = Transaction(
            self.database_url,
            min_pool_size=10,
            max_pool_size=20
        )
        result = await txn.execute_transaction(
            "INSERT INTO benchmark_users (name, email, age) VALUES ('TxnUser', 'txn@example.com', 25) RETURNING id"
        )
        if txn.engine.pool:
            await txn.engine.pool.close()
        return result

    async def async_session_select(self):
        """Select using sqlorm AsyncSession."""
        from sqlorm.main import AsyncSession

        session = AsyncSession(
            self.database_url,
            min_pool_size=1,
            max_pool_size=5
        )
        async with await session.get_async_session() as conn:
            result = await conn.fetchval("SELECT COUNT(*) FROM benchmark_users")
        return result


# =============================================================================
# SQLAlchemy Benchmarks
# =============================================================================

class SqlalchemyBenchmark:
    """Benchmarks for SQLAlchemy async."""

    def __init__(self, database_url: str):
        # Convert postgresql:// to postgresql+asyncpg://
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        self.database_url = database_url
        self.engine = None
        self.async_session = None

    async def setup(self):
        """Initialize SQLAlchemy engine and create tables."""
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker, declarative_base
        from sqlalchemy import Column, Integer, String, DateTime, text
        from sqlalchemy.sql import func

        self.engine = create_async_engine(
            self.database_url,
            pool_size=10,
            max_overflow=10,
            echo=False
        )

        Base = declarative_base()

        class User(Base):
            __tablename__ = "benchmark_users_sa"
            id = Column(Integer, primary_key=True)
            name = Column(String, nullable=False)
            email = Column(String, nullable=False)
            age = Column(Integer)
            created_at = Column(DateTime, server_default=func.now())

        self.User = User
        self.Base = Base

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        self.async_session = sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

    async def teardown(self):
        """Cleanup."""
        if self.engine:
            async with self.engine.begin() as conn:
                await conn.run_sync(self.Base.metadata.drop_all)
            await self.engine.dispose()

    async def clear_table(self):
        """Clear all data from table."""
        from sqlalchemy import text
        async with self.async_session() as session:
            await session.execute(text("TRUNCATE benchmark_users_sa RESTART IDENTITY;"))
            await session.commit()

    async def single_insert(self):
        """Insert a single row."""
        async with self.async_session() as session:
            user = self.User(name="John Doe", email="john@example.com", age=30)
            session.add(user)
            await session.commit()

    async def bulk_insert(self, count: int = 100):
        """Insert multiple rows."""
        async with self.async_session() as session:
            users = [
                self.User(name=f"User {i}", email=f"user{i}@example.com", age=20 + i % 50)
                for i in range(count)
            ]
            session.add_all(users)
            await session.commit()

    async def select_by_id(self, user_id: int = 1):
        """Select a single row by ID."""
        from sqlalchemy import select
        async with self.async_session() as session:
            result = await session.execute(
                select(self.User).where(self.User.id == user_id)
            )
            return result.scalar_one_or_none()

    async def select_all(self, limit: int = 100):
        """Select multiple rows."""
        from sqlalchemy import select
        async with self.async_session() as session:
            result = await session.execute(
                select(self.User).limit(limit)
            )
            return result.scalars().all()

    async def select_with_filter(self):
        """Select with WHERE clause."""
        from sqlalchemy import select, and_
        async with self.async_session() as session:
            result = await session.execute(
                select(self.User).where(
                    and_(self.User.age > 25, self.User.age < 40)
                )
            )
            return result.scalars().all()

    async def update_by_id(self, user_id: int = 1):
        """Update a single row."""
        from sqlalchemy import update
        async with self.async_session() as session:
            await session.execute(
                update(self.User).where(self.User.id == user_id).values(name="Updated Name")
            )
            await session.commit()

    async def delete_by_id(self, user_id: int = 1):
        """Delete a single row."""
        from sqlalchemy import delete
        async with self.async_session() as session:
            await session.execute(
                delete(self.User).where(self.User.id == user_id)
            )
            await session.commit()


# =============================================================================
# Tortoise ORM Benchmarks
# =============================================================================

class TortoiseBenchmark:
    """Benchmarks for Tortoise ORM."""

    def __init__(self, database_url: str):
        self.database_url = database_url

    async def setup(self):
        """Initialize Tortoise ORM."""
        from tortoise import Tortoise, fields
        from tortoise.models import Model

        class User(Model):
            id = fields.IntField(pk=True)
            name = fields.CharField(max_length=255)
            email = fields.CharField(max_length=255)
            age = fields.IntField(null=True)
            created_at = fields.DatetimeField(auto_now_add=True)

            class Meta:
                table = "benchmark_users_tortoise"

        self.User = User

        await Tortoise.init(
            db_url=self.database_url,
            modules={"models": [__name__]},
        )
        # Register the model manually since it's defined dynamically
        Tortoise.apps["models"]["User"] = User

        await Tortoise.generate_schemas(safe=True)

    async def teardown(self):
        """Cleanup."""
        from tortoise import Tortoise
        conn = Tortoise.get_connection("default")
        await conn.execute_query("DROP TABLE IF EXISTS benchmark_users_tortoise CASCADE;")
        await Tortoise.close_connections()

    async def clear_table(self):
        """Clear all data from table."""
        await self.User.all().delete()

    async def single_insert(self):
        """Insert a single row."""
        await self.User.create(name="John Doe", email="john@example.com", age=30)

    async def bulk_insert(self, count: int = 100):
        """Insert multiple rows."""
        users = [
            self.User(name=f"User {i}", email=f"user{i}@example.com", age=20 + i % 50)
            for i in range(count)
        ]
        await self.User.bulk_create(users)

    async def select_by_id(self, user_id: int = 1):
        """Select a single row by ID."""
        return await self.User.filter(id=user_id).first()

    async def select_all(self, limit: int = 100):
        """Select multiple rows."""
        return await self.User.all().limit(limit)

    async def select_with_filter(self):
        """Select with WHERE clause."""
        return await self.User.filter(age__gt=25, age__lt=40)

    async def update_by_id(self, user_id: int = 1):
        """Update a single row."""
        await self.User.filter(id=user_id).update(name="Updated Name")

    async def delete_by_id(self, user_id: int = 1):
        """Delete a single row."""
        await self.User.filter(id=user_id).delete()


# =============================================================================
# Benchmark Runner
# =============================================================================

def print_result(result: BenchmarkResult):
    """Pretty print a benchmark result."""
    print(f"  {result.name}:")
    print(f"    Throughput:    {result.operations_per_second:,.2f} ops/sec")
    print(f"    Avg Latency:   {result.avg_latency_ms:.3f} ms")
    print(f"    P50 Latency:   {result.p50_latency_ms:.3f} ms")
    print(f"    P95 Latency:   {result.p95_latency_ms:.3f} ms")
    print(f"    P99 Latency:   {result.p99_latency_ms:.3f} ms")
    print(f"    Min/Max:       {result.min_latency_ms:.3f} / {result.max_latency_ms:.3f} ms")


def print_comparison(results: dict[str, list[BenchmarkResult]]):
    """Print comparison table."""
    print("\n" + "=" * 80)
    print("COMPARISON SUMMARY")
    print("=" * 80)

    # Group by benchmark name
    benchmarks = {}
    for orm, orm_results in results.items():
        for r in orm_results:
            if r.name not in benchmarks:
                benchmarks[r.name] = {}
            benchmarks[r.name][orm] = r

    # Print comparison for each benchmark
    for bench_name, orm_results in benchmarks.items():
        print(f"\n{bench_name}:")
        print("-" * 60)
        print(f"  {'ORM':<20} {'ops/sec':>12} {'avg ms':>10} {'p95 ms':>10}")
        print("-" * 60)

        # Sort by throughput (highest first)
        sorted_results = sorted(
            orm_results.items(),
            key=lambda x: x[1].operations_per_second,
            reverse=True
        )

        best_throughput = sorted_results[0][1].operations_per_second if sorted_results else 1

        for orm, r in sorted_results:
            relative = r.operations_per_second / best_throughput * 100
            marker = " *" if relative == 100 else ""
            print(f"  {orm:<20} {r.operations_per_second:>12,.0f} {r.avg_latency_ms:>10.3f} {r.p95_latency_ms:>10.3f}{marker}")


async def run_all_benchmarks(
    database_url: str,
    iterations: int = 1000,
    bulk_size: int = 100,
    skip_sqlalchemy: bool = False,
    skip_tortoise: bool = False,
):
    """Run all benchmarks for all ORMs."""
    results = {}

    # sqlorm benchmarks
    print("\n" + "=" * 80)
    print("SQLORM BENCHMARKS (using sqlorm.AsyncpgEngine)")
    print("=" * 80)

    sqlorm = SqlormBenchmark(database_url)
    await sqlorm.setup()

    try:
        sqlorm_results = []

        # Single insert
        await sqlorm.clear_table()
        result = await run_benchmark(
            "single_insert", "sqlorm", sqlorm.single_insert, iterations
        )
        print_result(result)
        sqlorm_results.append(result)

        # Bulk insert
        await sqlorm.clear_table()
        result = await run_benchmark(
            f"bulk_insert_{bulk_size}", "sqlorm",
            lambda: sqlorm.bulk_insert(bulk_size),
            iterations // 10  # Fewer iterations for bulk
        )
        print_result(result)
        sqlorm_results.append(result)

        # Seed data for read benchmarks
        await sqlorm.clear_table()
        await sqlorm.bulk_insert(1000)

        # Select by ID
        result = await run_benchmark(
            "select_by_id", "sqlorm",
            lambda: sqlorm.select_by_id(1),
            iterations
        )
        print_result(result)
        sqlorm_results.append(result)

        # Select all (limited)
        result = await run_benchmark(
            "select_all_100", "sqlorm",
            lambda: sqlorm.select_all(100),
            iterations
        )
        print_result(result)
        sqlorm_results.append(result)

        # Select with filter
        result = await run_benchmark(
            "select_filtered", "sqlorm",
            sqlorm.select_with_filter,
            iterations
        )
        print_result(result)
        sqlorm_results.append(result)

        # Update
        result = await run_benchmark(
            "update_by_id", "sqlorm",
            lambda: sqlorm.update_by_id(1),
            iterations
        )
        print_result(result)
        sqlorm_results.append(result)

        results["sqlorm"] = sqlorm_results

    finally:
        await sqlorm.teardown()

    # SQLAlchemy benchmarks
    if not skip_sqlalchemy:
        print("\n" + "=" * 80)
        print("SQLALCHEMY BENCHMARKS (async)")
        print("=" * 80)

        try:
            sa = SqlalchemyBenchmark(database_url)
            await sa.setup()

            try:
                sa_results = []

                # Single insert
                await sa.clear_table()
                result = await run_benchmark(
                    "single_insert", "sqlalchemy", sa.single_insert, iterations
                )
                print_result(result)
                sa_results.append(result)

                # Bulk insert
                await sa.clear_table()
                result = await run_benchmark(
                    f"bulk_insert_{bulk_size}", "sqlalchemy",
                    lambda: sa.bulk_insert(bulk_size),
                    iterations // 10
                )
                print_result(result)
                sa_results.append(result)

                # Seed data
                await sa.clear_table()
                await sa.bulk_insert(1000)

                # Select by ID
                result = await run_benchmark(
                    "select_by_id", "sqlalchemy",
                    lambda: sa.select_by_id(1),
                    iterations
                )
                print_result(result)
                sa_results.append(result)

                # Select all
                result = await run_benchmark(
                    "select_all_100", "sqlalchemy",
                    lambda: sa.select_all(100),
                    iterations
                )
                print_result(result)
                sa_results.append(result)

                # Select filtered
                result = await run_benchmark(
                    "select_filtered", "sqlalchemy",
                    sa.select_with_filter,
                    iterations
                )
                print_result(result)
                sa_results.append(result)

                # Update
                result = await run_benchmark(
                    "update_by_id", "sqlalchemy",
                    lambda: sa.update_by_id(1),
                    iterations
                )
                print_result(result)
                sa_results.append(result)

                results["sqlalchemy"] = sa_results

            finally:
                await sa.teardown()

        except ImportError:
            print("  SQLAlchemy not installed. Run: pip install sqlalchemy[asyncio] asyncpg")

    # Tortoise ORM benchmarks
    if not skip_tortoise:
        print("\n" + "=" * 80)
        print("TORTOISE ORM BENCHMARKS")
        print("=" * 80)

        try:
            tortoise = TortoiseBenchmark(database_url)
            await tortoise.setup()

            try:
                tortoise_results = []

                # Single insert
                await tortoise.clear_table()
                result = await run_benchmark(
                    "single_insert", "tortoise", tortoise.single_insert, iterations
                )
                print_result(result)
                tortoise_results.append(result)

                # Bulk insert
                await tortoise.clear_table()
                result = await run_benchmark(
                    f"bulk_insert_{bulk_size}", "tortoise",
                    lambda: tortoise.bulk_insert(bulk_size),
                    iterations // 10
                )
                print_result(result)
                tortoise_results.append(result)

                # Seed data
                await tortoise.clear_table()
                await tortoise.bulk_insert(1000)

                # Select by ID
                result = await run_benchmark(
                    "select_by_id", "tortoise",
                    lambda: tortoise.select_by_id(1),
                    iterations
                )
                print_result(result)
                tortoise_results.append(result)

                # Select all
                result = await run_benchmark(
                    "select_all_100", "tortoise",
                    lambda: tortoise.select_all(100),
                    iterations
                )
                print_result(result)
                tortoise_results.append(result)

                # Select filtered
                result = await run_benchmark(
                    "select_filtered", "tortoise",
                    tortoise.select_with_filter,
                    iterations
                )
                print_result(result)
                tortoise_results.append(result)

                # Update
                result = await run_benchmark(
                    "update_by_id", "tortoise",
                    lambda: tortoise.update_by_id(1),
                    iterations
                )
                print_result(result)
                tortoise_results.append(result)

                results["tortoise"] = tortoise_results

            finally:
                await tortoise.teardown()

        except ImportError:
            print("  Tortoise ORM not installed. Run: pip install tortoise-orm")

    # Print comparison
    if len(results) > 1:
        print_comparison(results)

    return results


def export_results_json(results: dict[str, list[BenchmarkResult]], filepath: str):
    """Export results to JSON file."""
    import json
    from dataclasses import asdict

    data = {
        orm: [asdict(r) for r in orm_results]
        for orm, orm_results in results.items()
    }

    with open(filepath, "w") as f:
        json.dump(data, f, indent=2)
    print(f"\nResults exported to: {filepath}")


def main():
    parser = argparse.ArgumentParser(
        description="ORM Throughput Benchmark Suite"
    )
    parser.add_argument(
        "--db-url",
        default=DEFAULT_DB_URL,
        help="PostgreSQL database URL"
    )
    parser.add_argument(
        "--iterations", "-n",
        type=int,
        default=1000,
        help="Number of iterations per benchmark"
    )
    parser.add_argument(
        "--bulk-size",
        type=int,
        default=100,
        help="Number of rows for bulk operations"
    )
    parser.add_argument(
        "--skip-sqlalchemy",
        action="store_true",
        help="Skip SQLAlchemy benchmarks"
    )
    parser.add_argument(
        "--skip-tortoise",
        action="store_true",
        help="Skip Tortoise ORM benchmarks"
    )
    parser.add_argument(
        "--export-json",
        type=str,
        help="Export results to JSON file"
    )

    args = parser.parse_args()

    print("=" * 80)
    print("ORM THROUGHPUT BENCHMARK")
    print("=" * 80)
    print(f"Database: {args.db_url}")
    print(f"Iterations: {args.iterations}")
    print(f"Bulk size: {args.bulk_size}")

    results = asyncio.run(
        run_all_benchmarks(
            database_url=args.db_url,
            iterations=args.iterations,
            bulk_size=args.bulk_size,
            skip_sqlalchemy=args.skip_sqlalchemy,
            skip_tortoise=args.skip_tortoise,
        )
    )

    if args.export_json:
        export_results_json(results, args.export_json)


if __name__ == "__main__":
    main()
