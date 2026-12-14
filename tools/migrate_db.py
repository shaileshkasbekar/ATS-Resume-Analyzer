"""
Copy all data from one MySQL database to another (for example Railway MySQL -> TiDB Cloud).

Put both addresses in your local .env (never commit it):

    SOURCE_MYSQL_URL=mysql://user:password@host:port/database      (the database to copy FROM)
    TARGET_MYSQL_URL=mysql://user:password@host:port/database      (the database to copy TO)

Then:

    venv\\Scripts\\python.exe -m tools.migrate_db           check both, show row counts (changes nothing)
    venv\\Scripts\\python.exe -m tools.migrate_db --copy    create the tables in the target and copy every row

What --copy does:
1. Creates or upgrades the target tables with database/setup.py (TiDB gets AUTO_ID_CACHE=1).
2. Refuses to continue if the target already has users (use --replace to overwrite on purpose).
3. For every table: empties it in the target, then copies all rows with their ids,
   so links between tables stay correct.
4. Compares the row counts of every table and reports any difference.
Passwords are never printed.
"""

import os
import sys

import mysql.connector
from dotenv import load_dotenv

from config import Config, mysql_connect_args, mysql_url_parts

BATCH = 300
SKIP = {"schema_files"}          # each database keeps its own record of applied upgrades


def _settings(name):

    url = (os.getenv(name) or "").strip()

    if not url.startswith("mysql"):
        sys.exit(f"{name} is missing in .env (it must look like mysql://user:password@host:port/database).")

    settings = mysql_url_parts(url)

    if not settings.get("MYSQL_DATABASE"):
        sys.exit(f"{name} must end with a database name, e.g. .../ats_resume_analyzer")

    return settings


def _describe(settings):
    return f"{settings['MYSQL_HOST']}:{settings['MYSQL_PORT']} / {settings['MYSQL_DATABASE']} (user {settings['MYSQL_USER']})"


def _tables(cursor):
    cursor.execute("SHOW TABLES")
    return sorted(row[0] for row in cursor.fetchall())


def _count(cursor, table):
    cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
    return cursor.fetchone()[0]


def _columns(cursor, table):
    """{column: type} in table order."""
    cursor.execute(f"SHOW COLUMNS FROM `{table}`")
    return {row[0]: str(row[1]).lower() for row in cursor.fetchall()}


def _value(value, column_type):
    # Text and JSON can come back as bytes; send them as text (blobs stay bytes)
    if isinstance(value, (bytes, bytearray)) and "blob" not in column_type and "binary" not in column_type:
        return bytes(value).decode("utf-8")
    return value


def _setup_target(target):
    """Create or upgrade the target tables with the normal app setup."""

    from database import setup

    saved = {name: getattr(Config, name) for name in target}
    try:
        for name, value in target.items():
            setattr(Config, name, value if name != "MYSQL_PORT" else int(value))
        setup.run()
    finally:
        for name, value in saved.items():
            setattr(Config, name, value)


def main():

    load_dotenv()

    copy = "--copy" in sys.argv
    replace = "--replace" in sys.argv

    source, target = _settings("SOURCE_MYSQL_URL"), _settings("TARGET_MYSQL_URL")

    if (source["MYSQL_HOST"], source["MYSQL_PORT"], source["MYSQL_DATABASE"]) == \
            (target["MYSQL_HOST"], target["MYSQL_PORT"], target["MYSQL_DATABASE"]):
        sys.exit("Source and target are the same database.")

    print("From:", _describe(source))
    print("To:  ", _describe(target))

    connections = []
    try:
        _run(source, target, copy, replace, connections)
    finally:
        # Always close, also when stopping early: an open connection keeps locks on the tables
        for connection in connections:
            try:
                connection.close()
            except mysql.connector.Error:
                pass


def _run(source, target, copy, replace, connections):

    src = mysql.connector.connect(**mysql_connect_args(source))
    connections.append(src)
    src_cursor = src.cursor()
    src_tables = [t for t in _tables(src_cursor) if t not in SKIP]
    print(f"\nSource: {len(src_tables)} tables, "
          f"{sum(_count(src_cursor, t) for t in src_tables)} rows in total.")

    if not copy:
        for table in src_tables:
            print(f"  {table:28} {_count(src_cursor, table):>7} rows")
        print("\nNothing was changed. Run again with --copy to copy the data.")
        return

    print("\nPreparing the target tables...")
    _setup_target(target)

    dst = mysql.connector.connect(**mysql_connect_args(target))
    connections.append(dst)
    dst_cursor = dst.cursor()
    dst_tables = set(_tables(dst_cursor))

    if "users" in dst_tables and _count(dst_cursor, "users") and not replace:
        sys.exit("The target already has users. Nothing was copied. "
                 "Run with --copy --replace only if you want to overwrite the target with the source data.")

    dst_cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
    problems = []

    try:
        for table in src_tables:

            if table not in dst_tables:
                problems.append(f"{table}: not in the target (skipped)")
                continue

            src_cols, dst_cols = _columns(src_cursor, table), _columns(dst_cursor, table)
            cols = [c for c in src_cols if c in dst_cols]
            missing = [c for c in src_cols if c not in dst_cols]
            if missing:
                problems.append(f"{table}: columns not in the target, not copied: {', '.join(missing)}")

            dst_cursor.execute(f"DELETE FROM `{table}`")

            names = ", ".join(f"`{c}`" for c in cols)
            insert = f"INSERT INTO `{table}` ({names}) VALUES ({', '.join(['%s'] * len(cols))})"
            src_cursor.execute(f"SELECT {names} FROM `{table}`")

            copied = 0
            while True:
                rows = src_cursor.fetchmany(BATCH)
                if not rows:
                    break
                dst_cursor.executemany(insert, [tuple(_value(v, dst_cols[c]) for v, c in zip(row, cols)) for row in rows])
                copied += len(rows)

            dst.commit()
            print(f"  {table:28} {copied:>7} rows copied")

    finally:
        dst_cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

    print("\nChecking...")
    for table in src_tables:
        if table in dst_tables:
            a, b = _count(src_cursor, table), _count(dst_cursor, table)
            if a != b:
                problems.append(f"{table}: {a} rows in the source but {b} in the target")

    if problems:
        print("\nPROBLEMS:")
        for p in problems:
            print("  -", p)
        sys.exit(1)

    print("All tables copied; every row count matches.")


if __name__ == "__main__":
    main()
