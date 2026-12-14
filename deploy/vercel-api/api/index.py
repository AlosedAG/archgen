"""The API as a Vercel Python function: every path is rewritten here
(vercel.json) and served by the FastAPI app, which Vercel runs as ASGI."""

from archscope_api.main import app

__all__ = ["app"]
