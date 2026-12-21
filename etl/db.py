def delete_by_source_file(conn, table, source_file, dry_run=False):
    """
    Delete all rows in `table` where source_file matches.

    Args:
        conn: open sqlite3 connection
        table: table name
        source_file: value of source_file to match
        dry_run: if True, count matching rows but don't delete

    Returns:
        Number of rows that were (or would be) deleted.
    """
    count = conn.execute(
        f"SELECT COUNT(*) FROM {table} WHERE source_file = ?",
        (source_file,),
    ).fetchone()[0]

    if not dry_run and count > 0:
        conn.execute(
            f"DELETE FROM {table} WHERE source_file = ?",
            (source_file,),
        )
        conn.commit()

    return count