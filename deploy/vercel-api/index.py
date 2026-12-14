"""The API on Vercel: Vercel's FastAPI support serves this ``app`` for
every path of the archscope-api project."""

from archscope_api.main import app

__all__ = ["app"]
