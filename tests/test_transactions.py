"""Tests for the Transaction class."""
import pytest
from sqlorm.transactions import Transaction


class TestTransaction:
    """Test suite for Transaction class."""

    def test_transaction_initialization(self, database_url):
        """Test that Transaction initializes correctly."""
        txn = Transaction(database_url)

        assert txn.engine is not None
        assert txn.engine.database_url == database_url
        assert txn.min_pool_size == 10
        assert txn.max_pool_size == 20

    def test_transaction_custom_pool_sizes(self, database_url):
        """Test Transaction with custom pool sizes."""
        txn = Transaction(database_url, min_pool_size=5, max_pool_size=15)

        assert txn.min_pool_size == 5
        assert txn.max_pool_size == 15

    @pytest.mark.asyncio
    async def test_execute_transaction_select(self, database_url):
        """Test execute_transaction with SELECT query."""
        txn = Transaction(database_url)

        result = await txn.execute_transaction("SELECT 1")

        assert result == 1

        if txn.engine.pool:
            await txn.engine.pool.close()

    @pytest.mark.asyncio
    async def test_execute_transaction_with_table(self, database_url, setup_database):
        """Test execute_transaction with actual table."""
        txn = Transaction(database_url)

        result = await txn.execute_transaction(
            "SELECT COUNT(*) FROM test_users"
        )

        assert result is not None
        assert isinstance(result, int)

        if txn.engine.pool:
            await txn.engine.pool.close()


class TestTransactionIssues:
    """Tests documenting issues with Transaction implementation."""

    @pytest.mark.asyncio
    async def test_no_parameterized_queries(self, database_url):
        """
        ISSUE: execute_transaction only accepts raw query string.
        Per ground rules: "Parameterized SQL only — no string concatenation anywhere."
        The method should accept parameters: execute_transaction(query, *args)
        """
        txn = Transaction(database_url)

        import inspect
        sig = inspect.signature(txn.execute_transaction)
        params = list(sig.parameters.keys())

        assert params == ["query"], "Only accepts query, no parameters for safe SQL"

        if txn.engine.pool:
            await txn.engine.pool.close()

    @pytest.mark.asyncio
    async def test_only_fetchval_supported(self, database_url):
        """
        ISSUE: execute_transaction only uses fetchval().
        Cannot fetch multiple rows or execute INSERT/UPDATE without return.
        """
        txn = Transaction(database_url)

        assert not hasattr(txn, "execute")
        assert not hasattr(txn, "fetch")
        assert not hasattr(txn, "fetchrow")

        if txn.engine.pool:
            await txn.engine.pool.close()

    @pytest.mark.asyncio
    async def test_connection_not_released_to_pool(self, database_url):
        """
        ISSUE: After execute_transaction, the acquired connection
        is not explicitly released back to the pool.
        """
        txn = Transaction(database_url)
        await txn.execute_transaction("SELECT 1")

        if txn.engine.pool:
            await txn.engine.pool.close()
