import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from core import Repository


class Memory:
    def load(self):
        return {}

    def save(self, state):
        pass


class JSON:
    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def save(self, state):
        with NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                json.dump(state, stream, ensure_ascii=False)
                stream.close()
                temporary.replace(self.path)
            finally:
                temporary.unlink(missing_ok=True)


class SQLite:
    def __init__(self, path):
        self.path = path

    def connection(self):
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE IF NOT EXISTS bank (id INTEGER PRIMARY KEY, state TEXT)")
        return db

    def load(self):
        with closing(self.connection()) as db:
            row = db.execute("SELECT state FROM bank WHERE id=1").fetchone()
            return json.loads(row[0]) if row else {}

    def save(self, state):
        with closing(self.connection()) as db, db:
            db.execute("INSERT OR REPLACE INTO bank VALUES (1, ?)", (json.dumps(state),))


class Plugin:
    def initialize(self, ctx):
        config = ctx.config["storage"]
        backend = {"memory": Memory, "json": JSON, "sqlite": SQLite}[config["backend"]]
        repository = backend() if backend is Memory else backend(config["path"])
        ctx.registry[Repository] = repository
        ctx.state = repository.load()
