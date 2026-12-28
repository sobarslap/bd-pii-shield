"""One place that opens a SQLite file, so the vault and the wallet behave the same.

A connection is opened per operation and closed straight after. That is slower
than keeping one open, and fast enough here, and it means no half-finished write
is ever left behind.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def connect(path: str) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(path)
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()
