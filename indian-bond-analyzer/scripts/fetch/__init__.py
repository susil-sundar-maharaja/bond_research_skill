"""Polite cached fetching. Use: Fetcher().get(source_name, url) -> Result."""

from .fetcher import Fetcher, Result

__all__ = ["Fetcher", "Result"]
