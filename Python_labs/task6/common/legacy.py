"""Read-only import of files left by the former SQLite edition."""
from contextlib import closing
from pathlib import Path


def legacy_rows(path: Path, table: str, *, order_by_id: bool = True) -> list[dict]:
    database = path.with_suffix(".db")
    if not database.is_file():
        return []

    import sqlite3

    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        if connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
        ).fetchone() is None:
            return []
        query = f"SELECT * FROM {table}"
        if order_by_id:
            query += " ORDER BY id"
        return [dict(row) for row in connection.execute(query)]
