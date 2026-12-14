"""
Database connections.

Opening a connection to a cloud database (TiDB Cloud) costs an encrypted handshake, and
the app runs a query in many small steps. So finished connections are kept and reused
(a small pool) instead of being opened for every query:

- get_db_connection() gives an idle connection if one is alive, else opens a new one
  (retrying once, because a new connection to a cloud database can fail at the handshake);
- connection.close() ends any open transaction and returns it to the pool, or really
  closes it when the pool is full or the connection is broken.

Code that uses the database does not change: it still calls get_db_connection() and close().
Set DB_POOL_SIZE=0 to open a new connection every time (the old behaviour).
"""

import os
import queue
import threading
import time

import mysql.connector

from config import Config

POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
MAX_IDLE_SECONDS = 240        # cloud gateways drop connections that stay idle for long

_pools = {}
_pools_lock = threading.Lock()


class PooledConnection:
    """A real connection whose close() returns it to the pool."""

    def __init__(self, connection, pool):
        self._connection = connection
        self._pool = pool

    def __getattr__(self, name):
        if self._connection is None:
            raise mysql.connector.errors.OperationalError("This connection was already closed.")
        return getattr(self._connection, name)

    def close(self):

        connection, self._connection = self._connection, None

        if connection is None:
            return

        try:
            # A finished request must not leave a transaction (or an old read snapshot) behind
            connection.rollback()
        except mysql.connector.Error:
            _really_close(connection)
            return

        try:
            self._pool.put_nowait((connection, time.time()))
        except queue.Full:
            _really_close(connection)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _really_close(connection):
    try:
        connection.close()
    except mysql.connector.Error:
        pass


def _connect(args):
    """A new connection; one retry, because the first handshake to a cloud database can fail."""

    try:
        return mysql.connector.connect(**args)
    except mysql.connector.errors.OperationalError:
        time.sleep(0.3)
        return mysql.connector.connect(**args)
    except mysql.connector.errors.InterfaceError:
        time.sleep(0.3)
        return mysql.connector.connect(**args)


def _pool_for(args):

    key = tuple(sorted((name, str(value)) for name, value in args.items()))

    with _pools_lock:
        if key not in _pools:
            _pools[key] = queue.LifoQueue(maxsize=POOL_SIZE)
        return _pools[key]


def get_db_connection():

    args = Config.mysql_args()

    if POOL_SIZE <= 0:
        return _connect(args)

    pool = _pool_for(args)

    while True:
        try:
            connection, idle_since = pool.get_nowait()
        except queue.Empty:
            break

        if time.time() - idle_since > MAX_IDLE_SECONDS:
            _really_close(connection)
            continue

        try:
            if connection.is_connected():          # one quick round trip
                return PooledConnection(connection, pool)
        except mysql.connector.Error:
            pass

        _really_close(connection)

    return PooledConnection(_connect(args), pool)


def close_all():
    """Closes every idle connection (used by tests before dropping a database)."""

    with _pools_lock:
        pools = list(_pools.values())

    for pool in pools:
        while True:
            try:
                connection, _ = pool.get_nowait()
            except queue.Empty:
                break
            _really_close(connection)


def table_columns(cursor, table):
    """
    Column names of a table, or an empty set if the table
    does not exist yet (database upgrade not run).
    """

    try:
        cursor.execute(f"SHOW COLUMNS FROM `{table}`")
    except mysql.connector.Error:
        return set()

    return {row[0] if isinstance(row, tuple) else row["Field"] for row in cursor.fetchall()}
