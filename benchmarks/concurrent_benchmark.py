"""
Concurrent Throughput Benchmark

Tests ORM performance under concurrent load using asyncio.gather.
This simulates real-world scenarios with multiple simultaneous connections.

Usage:
    python benchmarks/concurrent_benchmark.py [--db-url postgresql://...] [--concurrency 50]
"""

import asyncio
import argparse
import os
import statistics
import time
from dataclasses import dataclass
from typing import Callable, Awaitable

DEFAULT_DB_URL = os.environ.get(
    "BENCHMARK_DATABASE_URL",
    "postgresql://localhost/sqlorm_benchmark"
)


@dataclass
class ConcurrentBenchmarkResult:
    """Result of a concurrent benchmark run."""
    name: str
    orm: str
    concurrency: int
    total_operations: int
    total_time: float
    throughput: float  # ops/sec
    avg_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    errors: int = 0


def percentile(data: list[float], p: float) -> float:
    """Calculate percentile."""
    if not data:
        return 0.0
    sorted_data = sorted(data)
    k = (len(sorted_data) - 1) * p / 100
    f = int(k)
    c = f + 1 if f + 1 < len(sorted_data) else f
    return sorted_data[f] + (k - f) * (sorted_data[c] - sorted_data[f])


async def run_concurrent_benchmark(
    name: str,
    orm: str,
    func: Callable[[], Awaitable[None]],
    concurrency: int,
    duration_seconds: float = 10.0,
) -> ConcurrentBenchmarkResult:
    """
    Run concurrent benchmark for a fixed duration.

    Spawns `concurrency` number of workers that continuously execute
    the given function for `duration_seconds`.
    """
    latencies = []
    errors = 0
    stop_event = asyncio.Event()
    lock = asyncio.Lock()

    async def worker():
        nonlocal errors
        local_latencies = []
        while not stop_event.is_set():
            start = time.perf_counter()
            try:
                await func()
                end = time.perf_counter()
                local_latencies.append((end - start) * 1000)
            except Exception as e:
                async with lock:
                    errors += 1

        async with lock:
            latencies.extend(local_latencies)

    # Warmup
    warmup_tasks = [asyncio.create_task(func()) for _ in range(min(10, concurrency))]
    await asyncio.gather(*warmup_tasks, return_exceptions=True)

    # Start workers
    workers = [asyncio.create_task(worker()) for _ in range(concurrency)]

    start_time = time.perf_counter()
    await asyncio.sleep(duration_seconds)
    stop_event.set()

    await asyncio.gather(*workers, return_exceptions=True)
    total_time = time.perf_counter() - start_time

    total_ops = len(latencies)

    return ConcurrentBenchmarkResult(
        name=name,
        orm=orm,
        concurrency=concurrency,
        total_operations=total_ops,
        total_time=total_time,
        throughput=total_ops / total_time if total_time > 0 else 0,
        avg_latency_ms=statistics.mean(latencies) if latencies else 0,
        p50_latency_ms=percentile(latencies, 50),
        p95_latency_ms=percentile(latencies, 95),
        p99_latency_ms=percentile(latencies, 99),
        errors=errors,
    )


# =============================================================================
# sqlorm Concurrent Benchmarks - Using sqlorm library
# =============================================================================

class SqlormConcurrentBenchmark:
    """Concurrent benchmarks using sqlorm's AsyncpgEngine."""

    def __init__(self, database_url: str, pool_size: int = 50):
        self.database_url = database_url
        self.pool_size = pool_size
        self.engine = None
        self.pool = None
        self.counter = 0

    async def setup(self):
        """Initialize connection pool using sqlorm's AsyncpgEngine."""
        from sqlorm.drivers.asyncpg import AsyncpgEngine

        self.engine = AsyncpgEngine(database_url=self.database_url)
        # Get initial connection to create pool
        async with await self.engine.get_connection_from_pool(
            min_pool_size=self.pool_size, max_pool_size=self.pool_size
        ) as conn:
            await conn.execute("""
                DROP TABLE IF EXISTS benchmark_concurrent CASCADE;
                CREATE TABLE benchmark_concurrent (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    value INTEGER,
                    created_at TIMESTAMP DEFAULT NOW()
                );
            """)
            # Seed with initial data
            await conn.executemany(
                "INSERT INTO benchmark_concurrent (name, value) VALUES ($1, $2)",
                [(f"item_{i}", i) for i in range(10000)]
            )
        self.pool = self.engine.pool

    async def teardown(self):
        """Cleanup."""
        if self.pool:
            async with self.pool.acquire() as conn:
                await conn.execute("DROP TABLE IF EXISTS benchmark_concurrent CASCADE;")
            await self.pool.close()

    async def read_operation(self):
        """Simple read operation using sqlorm engine pool."""
        import random
        item_id = random.randint(1, 10000)
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(
                "SELECT * FROM benchmark_concurrent WHERE id = $1", item_id
            )

    async def write_operation(self):
        """Simple write operation using sqlorm engine pool."""
        self.counter += 1
        async with self.pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO benchmark_concurrent (name, value) VALUES ($1, $2)",
                f"new_item_{self.counter}", self.counter
            )

    async def read_write_mixed(self):
        """Mixed read/write workload (80% read, 20% write)."""
        import random
        if random.random() < 0.8:
            await self.read_operation()
        else:
            await self.write_operation()

    async def transaction_operation(self):
        """Transaction with multiple operations using sqlorm engine pool."""
        import random
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                item_id = random.randint(1, 10000)
                row = await conn.fetchrow(
                    "SELECT * FROM benchmark_concurrent WHERE id = $1", item_id
                )
                if row:
                    await conn.execute(
                        "UPDATE benchmark_concurrent SET value = value + 1 WHERE id = $1",
                        item_id
                    )


# =============================================================================
# SQLAlchemy Concurrent Benchmarks
# =============================================================================

class SqlalchemyConcurrentBenchmark:
    """Concurrent benchmarks for SQLAlchemy."""

    def __init__(self, database_url: str, pool_size: int = 50):
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        self.database_url = database_url
        self.pool_size = pool_size
        self.engine = None
        self.counter = 0

    async def setup(self):
        """Initialize SQLAlchemy."""
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker, declarative_base
        from sqlalchemy import Column, Integer, String, DateTime
        from sqlalchemy.sql import func

        self.engine = create_async_engine(
            self.database_url,
            pool_size=self.pool_size,
            max_overflow=0,
            echo=False
        )

        Base = declarative_base()

        class Item(Base):
            __tablename__ = "benchmark_concurrent_sa"
            id = Column(Integer, primary_key=True)
            name = Column(String, nullable=False)
            value = Column(Integer)
            created_at = Column(DateTime, server_default=func.now())

        self.Item = Item
        self.Base = Base

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        self.async_session = sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

        # Seed data
        async with self.async_session() as session:
            items = [self.Item(name=f"item_{i}", value=i) for i in range(10000)]
            session.add_all(items)
            await session.commit()

    async def teardown(self):
        """Cleanup."""
        if self.engine:
            async with self.engine.begin() as conn:
                await conn.run_sync(self.Base.metadata.drop_all)
            await self.engine.dispose()

    async def read_operation(self):
        """Simple read operation."""
        import random
        from sqlalchemy import select
        item_id = random.randint(1, 10000)
        async with self.async_session() as session:
            result = await session.execute(
                select(self.Item).where(self.Item.id == item_id)
            )
            return result.scalar_one_or_none()

    async def write_operation(self):
        """Simple write operation."""
        self.counter += 1
        async with self.async_session() as session:
            item = self.Item(name=f"new_item_{self.counter}", value=self.counter)
            session.add(item)
            await session.commit()

    async def read_write_mixed(self):
        """Mixed workload."""
        import random
        if random.random() < 0.8:
            await self.read_operation()
        else:
            await self.write_operation()

    async def transaction_operation(self):
        """Transaction with multiple operations."""
        import random
        from sqlalchemy import select, update
        item_id = random.randint(1, 10000)
        async with self.async_session() as session:
            async with session.begin():
                result = await session.execute(
                    select(self.Item).where(self.Item.id == item_id)
                )
                row = result.scalar_one_or_none()
                if row:
                    await session.execute(
                        update(self.Item)
                        .where(self.Item.id == item_id)
                        .values(value=self.Item.value + 1)
                    )


# =============================================================================
# Tortoise Concurrent Benchmarks
# =============================================================================

class TortoiseConcurrentBenchmark:
    """Concurrent benchmarks for Tortoise ORM."""

    def __init__(self, database_url: str, pool_size: int = 50):
        self.database_url = database_url
        self.pool_size = pool_size
        self.counter = 0

    async def setup(self):
        """Initialize Tortoise ORM."""
        from tortoise import Tortoise, fields
        from tortoise.models import Model

        class Item(Model):
            id = fields.IntField(pk=True)
            name = fields.CharField(max_length=255)
            value = fields.IntField(null=True)
            created_at = fields.DatetimeField(auto_now_add=True)

            class Meta:
                table = "benchmark_concurrent_tortoise"

        self.Item = Item

        await Tortoise.init(
            db_url=self.database_url,
            modules={"models": [__name__]},
        )
        Tortoise.apps["models"]["Item"] = Item

        await Tortoise.generate_schemas(safe=True)

        # Seed data
        items = [Item(name=f"item_{i}", value=i) for i in range(10000)]
        await Item.bulk_create(items)

    async def teardown(self):
        """Cleanup."""
        from tortoise import Tortoise
        conn = Tortoise.get_connection("default")
        await conn.execute_query("DROP TABLE IF EXISTS benchmark_concurrent_tortoise CASCADE;")
        await Tortoise.close_connections()

    async def read_operation(self):
        """Simple read operation."""
        import random
        item_id = random.randint(1, 10000)
        return await self.Item.filter(id=item_id).first()

    async def write_operation(self):
        """Simple write operation."""
        self.counter += 1
        await self.Item.create(name=f"new_item_{self.counter}", value=self.counter)

    async def read_write_mixed(self):
        """Mixed workload."""
        import random
        if random.random() < 0.8:
            await self.read_operation()
        else:
            await self.write_operation()

    async def transaction_operation(self):
        """Transaction with multiple operations."""
        import random
        from tortoise.transactions import in_transaction
        item_id = random.randint(1, 10000)
        async with in_transaction():
            item = await self.Item.filter(id=item_id).first()
            if item:
                item.value = (item.value or 0) + 1
                await item.save()


# =============================================================================
# Runner
# =============================================================================

def print_result(result: ConcurrentBenchmarkResult):
    """Print benchmark result."""
    print(f"  {result.name} (concurrency={result.concurrency}):")
    print(f"    Total ops:     {result.total_operations:,}")
    print(f"    Throughput:    {result.throughput:,.2f} ops/sec")
    print(f"    Avg Latency:   {result.avg_latency_ms:.3f} ms")
    print(f"    P50/P95/P99:   {result.p50_latency_ms:.3f} / {result.p95_latency_ms:.3f} / {result.p99_latency_ms:.3f} ms")
    if result.errors > 0:
        print(f"    Errors:        {result.errors}")


def print_comparison(results: dict[str, list[ConcurrentBenchmarkResult]]):
    """Print comparison."""
    print("\n" + "=" * 90)
    print("CONCURRENT BENCHMARK COMPARISON")
    print("=" * 90)

    benchmarks = {}
    for orm, orm_results in results.items():
        for r in orm_results:
            key = f"{r.name} (c={r.concurrency})"
            if key not in benchmarks:
                benchmarks[key] = {}
            benchmarks[key][orm] = r

    for bench_name, orm_results in benchmarks.items():
        print(f"\n{bench_name}:")
        print("-" * 70)
        print(f"  {'ORM':<15} {'ops/sec':>12} {'total ops':>12} {'p95 ms':>10} {'errors':>8}")
        print("-" * 70)

        sorted_results = sorted(
            orm_results.items(),
            key=lambda x: x[1].throughput,
            reverse=True
        )

        for orm, r in sorted_results:
            print(f"  {orm:<15} {r.throughput:>12,.0f} {r.total_operations:>12,} {r.p95_latency_ms:>10.3f} {r.errors:>8}")


async def run_concurrent_benchmarks(
    database_url: str,
    concurrency: int = 50,
    duration: float = 10.0,
    skip_sqlalchemy: bool = False,
    skip_tortoise: bool = False,
):
    """Run all concurrent benchmarks."""
    results = {}

    # sqlorm
    print("\n" + "=" * 80)
    print("SQLORM CONCURRENT BENCHMARKS (using sqlorm.AsyncpgEngine)")
    print("=" * 80)

    sqlorm = SqlormConcurrentBenchmark(database_url, pool_size=concurrency)
    await sqlorm.setup()

    try:
        sqlorm_results = []

        for bench_name, func in [
            ("read", sqlorm.read_operation),
            ("write", sqlorm.write_operation),
            ("mixed_80_20", sqlorm.read_write_mixed),
            ("transaction", sqlorm.transaction_operation),
        ]:
            result = await run_concurrent_benchmark(
                bench_name, "sqlorm", func, concurrency, duration
            )
            print_result(result)
            sqlorm_results.append(result)

        results["sqlorm"] = sqlorm_results
    finally:
        await sqlorm.teardown()

    # SQLAlchemy
    if not skip_sqlalchemy:
        print("\n" + "=" * 80)
        print("SQLALCHEMY CONCURRENT BENCHMARKS")
        print("=" * 80)

        try:
            sa = SqlalchemyConcurrentBenchmark(database_url, pool_size=concurrency)
            await sa.setup()

            try:
                sa_results = []

                for bench_name, func in [
                    ("read", sa.read_operation),
                    ("write", sa.write_operation),
                    ("mixed_80_20", sa.read_write_mixed),
                    ("transaction", sa.transaction_operation),
                ]:
                    result = await run_concurrent_benchmark(
                        bench_name, "sqlalchemy", func, concurrency, duration
                    )
                    print_result(result)
                    sa_results.append(result)

                results["sqlalchemy"] = sa_results
            finally:
                await sa.teardown()

        except ImportError:
            print("  SQLAlchemy not installed.")

    # Tortoise
    if not skip_tortoise:
        print("\n" + "=" * 80)
        print("TORTOISE CONCURRENT BENCHMARKS")
        print("=" * 80)

        try:
            tortoise = TortoiseConcurrentBenchmark(database_url, pool_size=concurrency)
            await tortoise.setup()

            try:
                tortoise_results = []

                for bench_name, func in [
                    ("read", tortoise.read_operation),
                    ("write", tortoise.write_operation),
                    ("mixed_80_20", tortoise.read_write_mixed),
                    ("transaction", tortoise.transaction_operation),
                ]:
                    result = await run_concurrent_benchmark(
                        bench_name, "tortoise", func, concurrency, duration
                    )
                    print_result(result)
                    tortoise_results.append(result)

                results["tortoise"] = tortoise_results
            finally:
                await tortoise.teardown()

        except ImportError:
            print("  Tortoise ORM not installed.")

    if len(results) > 1:
        print_comparison(results)

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Concurrent ORM Throughput Benchmark"
    )
    parser.add_argument(
        "--db-url",
        default=DEFAULT_DB_URL,
        help="PostgreSQL database URL"
    )
    parser.add_argument(
        "--concurrency", "-c",
        type=int,
        default=50,
        help="Number of concurrent workers"
    )
    parser.add_argument(
        "--duration", "-d",
        type=float,
        default=10.0,
        help="Duration of each benchmark in seconds"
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

    args = parser.parse_args()

    print("=" * 80)
    print("CONCURRENT ORM THROUGHPUT BENCHMARK")
    print("=" * 80)
    print(f"Database: {args.db_url}")
    print(f"Concurrency: {args.concurrency}")
    print(f"Duration per test: {args.duration}s")

    asyncio.run(
        run_concurrent_benchmarks(
            database_url=args.db_url,
            concurrency=args.concurrency,
            duration=args.duration,
            skip_sqlalchemy=args.skip_sqlalchemy,
            skip_tortoise=args.skip_tortoise,
        )
    )


if __name__ == "__main__":
    main()
