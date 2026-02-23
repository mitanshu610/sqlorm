from sqlorm.drivers.asyncpg import AsyncpgEngine


class Transaction:

    def __init__(
        self, database_url: str, min_pool_size: int = 10, max_pool_size: int = 20
    ):
        self.engine = AsyncpgEngine(database_url=database_url)
        self.min_pool_size = min_pool_size
        self.max_pool_size = max_pool_size

    async def execute_transaction(self, query: str):
        print("Creating connection", flush=True)
        async with await self.engine.get_connection_from_pool(
            min_pool_size=self.min_pool_size,
            max_pool_size=self.max_pool_size
        ) as connection:
            async with connection.transaction():
                result = await connection.fetchval(query)
                print(result)
                return result

