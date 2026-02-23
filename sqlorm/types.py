import enum
from dataclasses import dataclass
from typing import Callable

from sqlorm.drivers.asyncpg import AsyncpgEngine


@dataclass(frozen=True)
class Column:
    pg_type: str
    primary_key: str = False
    nullable: bool = True
    unique: bool = False
    default_value: Callable = None


class Drivers(enum.Enum):
    ASYNCPG = "asyncpg"

DRIVERS_MAP = {
    Drivers.ASYNCPG.value : AsyncpgEngine
}