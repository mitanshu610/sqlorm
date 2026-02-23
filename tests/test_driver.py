"""Tests for the AsyncpgEngine driver."""
import pytest
from sqlorm.drivers.asyncpg import AsyncpgEngine


class TestAsyncpgEngine:
    """Test suite for AsyncpgEngine."""

    def test_engine_initialization(self, database_url):
        """Test that engine initializes with correct attributes."""
        engine = AsyncpgEngine(database_url)

        assert engine.database_url == database_url
        assert engine.pool is None
        assert engine.params == {}

    def test_engine_initialization_with_kwargs(self, database_url):
        """Test that engine accepts additional kwargs."""
        engine = AsyncpgEngine(database_url, timeout=30, command_timeout=10)

        assert engine.params == {"timeout": 30, "command_timeout": 10}

    @pytest.mark.asyncio
    async def test_get_connection_creates_pool(self, database_url):
        """Test that get_connection_from_pool creates a pool."""
        engine = AsyncpgEngine(database_url)

        async with await engine.get_connection_from_pool(
            min_pool_size=1, max_pool_size=2
        ) as connection:
            assert engine.pool is not None
            assert connection is not None

        await engine.pool.close()

    @pytest.mark.asyncio
    async def test_select_one_query(self, database_url):
        """Test basic SELECT 1 query - Day 1 requirement."""
        engine = AsyncpgEngine(database_url)

        async with await engine.get_connection_from_pool(
            min_pool_size=1, max_pool_size=2
        ) as connection:
            result = await connection.fetchval("SELECT 1")
            assert result == 1

        await engine.pool.close()

    @pytest.mark.asyncio
    async def test_connection_can_execute_query(self, database_url, setup_database):
        """Test that connection can execute queries."""
        engine = AsyncpgEngine(database_url)

        async with await engine.get_connection_from_pool(
            min_pool_size=1, max_pool_size=2
        ) as connection:
            await connection.execute(
                "INSERT INTO test_users(name, age) VALUES($1, $2)",
                "Alice", 30
            )

            row = await connection.fetchrow(
                "SELECT * FROM test_users WHERE name = $1", "Alice"
            )

            assert row["name"] == "Alice"
            assert row["age"] == 30

            await connection.execute("DELETE FROM test_users WHERE name = $1", "Alice")

        await engine.pool.close()

    @pytest.mark.asyncio
    async def test_connection_fetch_multiple_rows(self, database_url, setup_database):
        """Test fetching multiple rows."""
        engine = AsyncpgEngine(database_url)

        async with await engine.get_connection_from_pool(
            min_pool_size=1, max_pool_size=2
        ) as connection:
            await connection.execute(
                "INSERT INTO test_users(name, age) VALUES($1, $2)", "Bob", 25
            )
            await connection.execute(
                "INSERT INTO test_users(name, age) VALUES($1, $2)", "Charlie", 35
            )

            rows = await connection.fetch("SELECT * FROM test_users ORDER BY name")

            assert len(rows) >= 2
            names = [row["name"] for row in rows]
            assert "Bob" in names
            assert "Charlie" in names

            await connection.execute("DELETE FROM test_users")

        await engine.pool.close()


class TestAsyncpgEngineIssues:
    """Tests that document current issues with the implementation."""

    @pytest.mark.asyncio
    async def test_connection_context_manager(self, database_url):
        """Test that get_connection_from_pool returns a context manager for acquiring connections."""
        engine = AsyncpgEngine(database_url)

        async with await engine.get_connection_from_pool(
            min_pool_size=1, max_pool_size=2
        ) as connection:
            assert connection is not None

        await engine.pool.close()

    @pytest.mark.asyncio
    async def test_no_execute_method_on_engine(self, database_url):
        """
        ISSUE: Engine has no execute() method.
        Per Day 1 requirements, Engine should have execute(), fetch(), fetchrow().
        Currently you must manually acquire a connection.
        """
        engine = AsyncpgEngine(database_url)

        assert not hasattr(engine, "execute")
        assert not hasattr(engine, "fetch")
        assert not hasattr(engine, "fetchrow")

    def test_no_acquire_method_on_engine(self, database_url):
        """
        ISSUE: Engine has no acquire() method.
        Per Day 1 requirements, Engine should have acquire().
        """
        engine = AsyncpgEngine(database_url)

        assert not hasattr(engine, "acquire")

    def test_no_transaction_context_manager(self, database_url):
        """
        ISSUE: Engine has no transaction() context manager.
        Per Day 1 requirements, Engine should have transaction().
        """
        engine = AsyncpgEngine(database_url)

        assert not hasattr(engine, "transaction")
