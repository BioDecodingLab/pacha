"""Install DuckDB's sqlite extension into a folder: python -m tools.duckdb_extensions FOLDER.

Publication and analysis reads the modules' SQLite files with DuckDB, through DuckDB's sqlite
extension (D-1050). PACHA loads that extension only from a folder of its own and never downloads
it while it runs, since PACHA loads no outside code at run time (C17 of D-1066). scripts/check.sh
fills build/duckdb-extensions once, before the tests start, so no test reaches the network
(D-1119). scripts/installer.sh fills the folder that each installer carries for its own system.
The command installs nothing when the folder already holds the extension of the locked DuckDB.
"""

import sys
from collections.abc import Sequence
from pathlib import Path

import duckdb


def extension_file(folder: Path) -> Path | None:
    """Find the sqlite extension of the installed DuckDB in a folder.

    Args:
        folder: The folder of DuckDB's extensions.

    Returns:
        The extension's file, or None when the folder lacks it.
    """
    return next(folder.glob(f"v{duckdb.__version__}/*/sqlite_scanner.duckdb_extension"), None)


def install(folder: Path) -> Path:
    """Install the sqlite extension of the installed DuckDB into a folder, once.

    Args:
        folder: The folder of DuckDB's extensions, which the command creates if needed.

    Returns:
        The extension's file.

    Raises:
        RuntimeError: When DuckDB reports success but the folder still lacks the file.
    """
    found = extension_file(folder)
    if found is not None:
        return found
    folder.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(config={"extension_directory": str(folder)})
    try:
        connection.execute("INSTALL sqlite")
    finally:
        connection.close()
    found = extension_file(folder)
    if found is None:
        message = f"DuckDB installed no sqlite extension into {folder}"
        raise RuntimeError(message)
    return found


def main(arguments: Sequence[str] | None = None) -> int:
    """Install the extension into the folder that the command names.

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        The exit status: 2 without exactly one folder, 0 once the extension is there.
    """
    given = list(sys.argv[1:] if arguments is None else arguments)
    if len(given) != 1:
        sys.stderr.write("usage: python -m tools.duckdb_extensions FOLDER\n")
        return 2
    sys.stdout.write(f"{install(Path(given[0]))}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
