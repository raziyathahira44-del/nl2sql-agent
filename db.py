"""Database access as the read-only user: schema description + safe query execution."""
import pymysql

import config


def connect():
    return pymysql.connect(
        host=config.DB_HOST, port=config.DB_PORT, user=config.DB_USER,
        password=config.DB_PASSWORD, database=config.DB_NAME, connect_timeout=5,
    )


def run_query(sql: str) -> tuple[list[str], list[tuple]]:
    """Execute one read query with a server-side time limit. Returns (columns, rows)."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(f"SET SESSION MAX_EXECUTION_TIME={config.QUERY_TIMEOUT_MS}")
            cur.execute(sql)   # no params passed -> pymysql does no '%' interpolation
            columns = [d[0] for d in cur.description] if cur.description else []
            return columns, list(cur.fetchall())
    finally:
        conn.close()


def describe_schema() -> str:
    """Compact schema text for the prompt: tables, columns, types, comments, foreign keys."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, COLUMN_COMMENT "
                "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s "
                "ORDER BY TABLE_NAME, ORDINAL_POSITION", (config.DB_NAME,))
            columns = cur.fetchall()
            cur.execute(
                "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME "
                "FROM information_schema.KEY_COLUMN_USAGE "
                "WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL", (config.DB_NAME,))
            fks = cur.fetchall()
            cur.execute(
                "SELECT TABLE_NAME, TABLE_COMMENT FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = %s", (config.DB_NAME,))
            table_comments = dict(cur.fetchall())
    finally:
        conn.close()

    tables: dict[str, list[str]] = {}
    for table, col, ctype, comment in columns:
        tables.setdefault(table, []).append(f"  {col} {ctype}" + (f"  -- {comment}" if comment else ""))
    parts = []
    for table, cols in tables.items():
        header = f"TABLE {table}" + (f"  -- {table_comments[table]}" if table_comments.get(table) else "")
        parts.append(header + "\n" + "\n".join(cols))
    if fks:
        parts.append("FOREIGN KEYS\n" + "\n".join(f"  {t}.{c} -> {rt}.{rc}" for t, c, rt, rc in fks))
    return "\n\n".join(parts)


def reference_date() -> str:
    _, rows = run_query(config.REFERENCE_DATE_SQL)
    return str(rows[0][0])
