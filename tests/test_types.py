"""Tests for types module."""
import pytest
from sqlorm.types import Column, Drivers, DRIVERS_MAP
from sqlorm.drivers.asyncpg import AsyncpgEngine


class TestColumn:
    """Test suite for Column dataclass."""

    def test_column_basic_creation(self):
        """Test creating a basic column."""
        col = Column(pg_type="TEXT")

        assert col.pg_type == "TEXT"
        assert col.primary_key == False
        assert col.nullable == True
        assert col.unique == False
        assert col.default_value is None

    def test_column_with_all_options(self):
        """Test creating a column with all options."""
        default_fn = lambda: "default"
        col = Column(
            pg_type="INTEGER",
            primary_key=True,
            nullable=False,
            unique=True,
            default_value=default_fn
        )

        assert col.pg_type == "INTEGER"
        assert col.primary_key == True
        assert col.nullable == False
        assert col.unique == True
        assert col.default_value is default_fn

    def test_column_is_frozen(self):
        """Test that Column is immutable (frozen dataclass)."""
        col = Column(pg_type="TEXT")

        with pytest.raises(AttributeError):
            col.pg_type = "INTEGER"


class TestColumnIssues:
    """Tests documenting issues with Column."""

    def test_primary_key_type_annotation_wrong(self):
        """
        ISSUE: primary_key is annotated as `str` but defaults to `False` (bool).
        Should be `primary_key: bool = False`
        """
        col = Column(pg_type="INTEGER", primary_key=True)

        assert isinstance(col.primary_key, bool)

    def test_column_missing_name_field(self):
        """
        ISSUE: Column is missing `name` field.
        Per Day 6 requirements: Column(name, type, primary_key, nullable, default)
        """
        assert not hasattr(Column, "name") or "name" not in Column.__dataclass_fields__


class TestDrivers:
    """Test suite for Drivers enum."""

    def test_asyncpg_driver_exists(self):
        """Test that ASYNCPG driver is defined."""
        assert Drivers.ASYNCPG.value == "asyncpg"

    def test_drivers_map_contains_asyncpg(self):
        """Test that DRIVERS_MAP maps asyncpg to AsyncpgEngine."""
        assert "asyncpg" in DRIVERS_MAP
        assert DRIVERS_MAP["asyncpg"] is AsyncpgEngine
