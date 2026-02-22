import asyncpg


class AsyncpgDriver:

    def __init__(self, database_url: str, **kwargs):
        self.database_url = database_url
        self.params = kwargs
        self.pool = None

    async def get_async_session(
        self, min_pool_size: int = 10, max_pool_size: int = 20, **kwargs
    ):
        connection = await asyncpg.connect(self.database_url)
        if min_pool_size:
            self.pool = asyncpg.create_pool(
                connect=connection, min_size=min_pool_size, max_size=max_pool_size
            )
            return self.pool.acquire()
        return connection