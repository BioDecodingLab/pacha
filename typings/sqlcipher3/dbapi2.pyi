# The part of sqlcipher3 that PACHA uses, since the package ships no type information (D-1063).
# Its connection offers the methods of Python's sqlite3, so pacha.shared_kernel.own_lock hands it
# on under the type of sqlite3, and this stub names only what that module calls (D-880).

from collections.abc import Sequence
from pathlib import Path

SQLITE_NOTADB: int

class Error(Exception): ...

class DatabaseError(Error):
    # SQLite's own number of the error, such as SQLITE_NOTADB.
    sqlite_errorcode: int

class OperationalError(DatabaseError): ...
class IntegrityError(DatabaseError): ...
class ProgrammingError(DatabaseError): ...
class Cursor: ...

class Connection:
    def execute(self, sql: str, parameters: Sequence[object] = ..., /) -> Cursor: ...
    def close(self) -> None: ...

def connect(
    database: str | Path,
    timeout: float = 5.0,
    *,
    isolation_level: str | None = "",
    check_same_thread: bool = True,
    cached_statements: int = 100,
    uri: bool = False,
) -> Connection: ...
