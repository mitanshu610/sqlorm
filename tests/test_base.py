"""Tests for base module."""
import pytest
from sqlorm.base import declarative_base


class TestDeclarativeBase:
    """Test suite for declarative_base function."""

    def test_declarative_base_raises_name_error(self):
        """
        ISSUE: declarative_base() returns undefined `Base`.
        This will raise NameError when called.
        """
        with pytest.raises(NameError) as exc_info:
            declarative_base()

        assert "Base" in str(exc_info.value)
