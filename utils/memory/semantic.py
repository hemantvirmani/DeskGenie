"""Semantic memory — read and write the persistent user-facts file."""

from utils.data_dir import get_memory_dir


_FILENAME = "semantic_memory.md"


def read_semantic_memory() -> str:
    """Return the contents of semantic_memory.md, or empty string if not found."""
    path = get_memory_dir() / _FILENAME
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def clear_semantic_memory() -> bool:
    """Delete semantic_memory.md if it exists.

    Returns:
        True if the file was deleted, False if it didn't exist.
    """
    path = get_memory_dir() / _FILENAME
    if not path.exists():
        return False
    try:
        path.unlink()
        return True
    except Exception:
        return False


def write_semantic_memory(content: str) -> None:
    """Overwrite semantic_memory.md with *content*.

    Args:
        content: Full markdown text to write (distiller output).
    """
    path = get_memory_dir() / _FILENAME
    path.write_text(content.strip() + "\n", encoding="utf-8")
