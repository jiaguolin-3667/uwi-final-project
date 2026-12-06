"""Ping MongoDB Atlas using MONGODB_URI from .env. Prints only success or the error type, never the URI."""
from common import get_db

try:
    db = get_db()
    db.command("ping")
    stats = db.command("dbstats")
    print(f"MongoDB OK - database '{db.name}', {stats.get('collections', 0)} collections, "
          f"{stats.get('dataSize', 0) / 1e6:.1f} MB data")
except SystemExit:
    raise
except Exception as e:
    print(f"MongoDB connection FAILED: {type(e).__name__}")
