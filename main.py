# Entry point kept so `uvicorn main:app` keeps working; the app lives in app/main.py.
from app.main import app

__all__ = ["app"]
