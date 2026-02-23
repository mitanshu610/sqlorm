import os
import pytest
import asyncpg

DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://localhost/sqlorm_test"
)


@pytest.fixture(scope="session")
def database_url():
    """Return the test database URL."""
    return DATABASE_URL


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for the test session."""
    import asyncio
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def setup_database(database_url):
    """Create test database and tables before tests, drop after."""
    conn = await asyncpg.connect(database_url)

    await conn.execute("""
        DROP TABLE IF EXISTS test_users CASCADE;
        CREATE TABLE test_users (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            age INTEGER
        );
    """)

    yield conn

    await conn.execute("DROP TABLE IF EXISTS test_users CASCADE;")
    await conn.close()


@pytest.fixture
async def db_connection(database_url):
    """Provide a fresh connection for each test."""
    conn = await asyncpg.connect(database_url)
    yield conn
    await conn.close()


@pytest.fixture
async def clean_test_table(db_connection):
    """Clean the test_users table before each test."""
    await db_connection.execute("TRUNCATE test_users RESTART IDENTITY;")
    yield
