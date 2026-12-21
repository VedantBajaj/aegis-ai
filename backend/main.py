
"""Compatibility entry point: uvicorn main:app."""
from app.api import create_app

# Uvicorn imports this object as main:app. Creating it once shares the model
# adapter and its concurrency lock across requests in this process.
app = create_app()
