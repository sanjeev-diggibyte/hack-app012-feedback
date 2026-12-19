"""Small SQL layer: every statement goes to the SQL warehouse with named parameters (:name)."""
import os
import threading
from functools import lru_cache

from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config

SCHEMA = os.getenv("APP_SCHEMA", "sanjeev_sahoo.feedback_app")
WAREHOUSE_NAME = os.getenv("WAREHOUSE_NAME", "sanjeev_sahoo")

_lock = threading.Lock()
_connection = None


@lru_cache(maxsize=1)
def workspace() -> WorkspaceClient:
    return WorkspaceClient()


@lru_cache(maxsize=1)
def warehouse_id() -> str:
    if os.getenv("DATABRICKS_WAREHOUSE_ID"):
        return os.environ["DATABRICKS_WAREHOUSE_ID"]
    for w in workspace().warehouses.list():
        if w.name == WAREHOUSE_NAME:
            return w.id
    raise RuntimeError(f"SQL warehouse '{WAREHOUSE_NAME}' was not found, or you have no access to it.")


def _connect():
    cfg = Config()
    return sql.connect(server_hostname=cfg.host.replace("https://", "").rstrip("/"),
                       http_path=f"/sql/1.0/warehouses/{warehouse_id()}",
                       credentials_provider=lambda: cfg.authenticate)


def _run(statement, params):
    global _connection
    with _lock:
        try:
            if _connection is None:
                _connection = _connect()
            with _connection.cursor() as cur:
                cur.execute(statement, params or {})
                return [row.asDict() for row in cur.fetchall()] if cur.description else []
        except Exception:
            _connection = None      # reconnect on the next call
            raise


def query(statement, params=None) -> list[dict]:
    """Run a SELECT. Retried once, because an idle session may have expired."""
    try:
        return _run(statement, params)
    except Exception:
        return _run(statement, params)


def execute(statement, params=None) -> int:
    """Run an INSERT or UPDATE once (never retried). Returns the number of affected rows."""
    rows = _run(statement, params)
    return int(rows[0].get("num_affected_rows", 0)) if rows else 0


def insert(table, rows: list[dict]) -> None:
    """Insert dictionaries. Table and column names come from our code; all values are parameters."""
    columns = list(rows[0])
    values = ", ".join("(" + ", ".join(f":{c}_{i}" for c in columns) + ")" for i in range(len(rows)))
    params = {f"{c}_{i}": row[c] for i, row in enumerate(rows) for c in columns}
    names = ", ".join(f"`{c}`" for c in columns)
    execute(f"INSERT INTO {SCHEMA}.{table} ({names}) VALUES {values}", params)
