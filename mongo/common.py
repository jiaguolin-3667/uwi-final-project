"""MongoDB connection from .env (never printed)."""
import os

from pymongo import MongoClient


def load_env(path: str = ".env") -> None:
    if os.path.exists(path):
        for line in open(path):
            k, _, v = line.strip().partition("=")
            if k and v and not k.startswith("#"):
                os.environ.setdefault(k, v)


def get_db():
    load_env()
    uri = os.environ.get("MONGODB_URI", "")
    if not uri or "<db_password>" in uri:
        raise SystemExit("MONGODB_URI is not set in .env (or still contains <db_password>)")
    return MongoClient(uri, serverSelectionTimeoutMS=15000)[os.environ.get("MONGODB_DB", "uwi")]
