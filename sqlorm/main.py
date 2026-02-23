from sqlorm.types import DRIVERS_MAP, Drivers


class AsyncSession:

    def __init__(
        self,
        database_url: str,
        connector: str = Drivers.ASYNCPG.value,
        min_pool_size: int = 10,
        max_pool_size: int = 20,
        **kwargs
    ):
        self.database_url = database_url
        self.connector = DRIVERS_MAP.get(connector, "")
        self.driver_kwargs = kwargs
        self.min_pool_size = min_pool_size
        self.max_pool_size = max_pool_size


        if not self.connector:
            raise ValueError(
                "A connector must be defined in order to connect to postgres i.e. psycopg or asyncpg"
            )

    async def get_async_session(self):
        return await self.connector(database_url=self.database_url).get_connection_from_pool(self.min_pool_size, self.max_pool_size)