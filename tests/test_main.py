"""Tests for main module (AsyncSession)."""
import pytest
from sqlorm.main import AsyncSession
from sqlorm.types import Drivers
from sqlorm.drivers.asyncpg import AsyncpgEngine


class TestAsyncSession:
    """Test suite for AsyncSession."""

    def test_async_session_initialization(self, database_url):
        """Test that AsyncSession initializes correctly."""
        session = AsyncSession(database_url)

        assert session.database_url == database_url
        assert session.connector == AsyncpgEngine
        assert session.min_pool_size == 10
        assert session.max_pool_size == 20

    def test_async_session_custom_pool_sizes(self, database_url):
        """Test AsyncSession with custom pool sizes."""
        session = AsyncSession(
            database_url,
            min_pool_size=5,
            max_pool_size=15
        )

        assert session.min_pool_size == 5
        assert session.max_pool_size == 15

    def test_async_session_invalid_connector_raises(self, database_url):
        """Test that invalid connector raises ValueError."""
        with pytest.raises(ValueError) as exc_info:
            AsyncSession(database_url, connector="invalid_driver")

        assert "connector must be defined" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_get_async_session_returns_connection(self, database_url):
        """Test that get_async_session returns a context manager for acquiring connections."""
        session = AsyncSession(database_url, min_pool_size=1, max_pool_size=2)

        async with await session.get_async_session() as connection:
            assert connection is not None

            result = await connection.fetchval("SELECT 1")
            assert result == 1


class TestAsyncSessionIssues:
    """Tests documenting issues with AsyncSession."""

    def test_not_async_context_manager(self, database_url):
        """
        ISSUE: AsyncSession is not an async context manager.
        Per target API: `async with Session(engine) as s:`
        """
        session = AsyncSession(database_url)

        assert not hasattr(session, "__aenter__")
        assert not hasattr(session, "__aexit__")

    def test_no_add_method(self, database_url):
        """
        ISSUE: AsyncSession has no add() method for new objects.
        Per target API: `s.add(Post(...))`
        """
        session = AsyncSession(database_url)

        assert not hasattr(session, "add")

    def test_no_get_method(self, database_url):
        """
        ISSUE: AsyncSession has no get() method to fetch by PK.
        Per target API: `u = await s.get(User, 1)`
        """
        session = AsyncSession(database_url)

        assert not hasattr(session, "get")

    def test_no_commit_method(self, database_url):
        """
        ISSUE: AsyncSession has no commit() method.
        Per target API: `await s.commit()`
        """
        session = AsyncSession(database_url)

        assert not hasattr(session, "commit")

    def test_no_query_method(self, database_url):
        """
        ISSUE: AsyncSession has no query() method.
        Per target API: `s.query(User).where(...).all()`
        """
        session = AsyncSession(database_url)

        assert not hasattr(session, "query")

    def test_no_identity_map(self, database_url):
        """
        ISSUE: AsyncSession has no identity_map.
        Per architecture: Session should maintain identity map.
        """
        session = AsyncSession(database_url)

        assert not hasattr(session, "identity_map")

    def test_no_dirty_tracking(self, database_url):
        """
        ISSUE: AsyncSession has no dirty/new/deleted tracking.
        Per architecture: Session should track new, dirty, deleted objects.
        """
        session = AsyncSession(database_url)

        assert not hasattr(session, "new")
        assert not hasattr(session, "dirty")
        assert not hasattr(session, "deleted")
