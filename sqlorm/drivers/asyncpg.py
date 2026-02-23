import asyncpg


class AsyncpgEngine:

    def __init__(self, database_url: str, **kwargs):
        # asyncpg only accepts 'postgres://' scheme, not 'postgresql://'
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace("postgresql://", "postgres://", 1)
        self.database_url = database_url
        self.params = kwargs
        self.pool = None

    async def get_connection_from_pool(self, min_pool_size: int = 10, max_pool_size: int = 20):
        self.pool = await asyncpg.create_pool(
            dsn=self.database_url, min_size=min_pool_size, max_size=max_pool_size
        )
        return self.pool.acquire()
