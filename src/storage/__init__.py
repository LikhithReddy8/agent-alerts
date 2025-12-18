"""Storage module - abstracts data persistence."""

from .base import BaseStorage
from .memory import InMemoryStorage

__all__ = ["BaseStorage", "InMemoryStorage", "get_storage"]

_storage_instance = None


def get_storage() -> BaseStorage:
    """Get the configured storage instance."""
    global _storage_instance
    if _storage_instance is None:
        # For MVP, always use in-memory. DB support can be added later.
        _storage_instance = InMemoryStorage()
    return _storage_instance

