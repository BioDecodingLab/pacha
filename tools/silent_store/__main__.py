"""Write the table of a silent store: python -m tools.silent_store --design PATH | --extract.

With --design, the command reads the contracts from the design folder and writes their failure
texts to tools/silent_store/failures.json. With --extract, it reads that committed file and no
design folder, as after a merge of two changes. Either way it then writes the table,
src/pacha/synchronisation/silent_store_acts.py, and names each operation whose text gives no kind.
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from tools.role_matrix import read_contracts
from tools.silent_store import (
    ACTS_FILE,
    EXTRACT,
    failures_of,
    kinds_of,
    read_extract,
    render,
)
from tools.skeletons.output import formatted


def main(arguments: Sequence[str] | None = None) -> int:
    """Write the table from the contracts or from their extract; --design writes the extract too.

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        The exit status, 0 once every file is written.

    Raises:
        SystemExit: With status 2 when the design folder holds no contract, so nothing is written.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.silent_store", description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--design",
        # The shell leaves the «~» of --design=~/folder as it is, so the command expands it.
        type=lambda folder: Path(folder).expanduser(),
        help="the design folder, which holds p4/design/contracts_*.json",
    )
    source.add_argument(
        "--extract", action="store_true", help=f"read {EXTRACT} and no design folder"
    )
    options = parser.parse_args(arguments)
    root = Path.cwd()
    if options.extract:
        failures = read_extract(root)
    else:
        contracts = read_contracts(options.design)
        if not contracts:
            # Without this refusal, a mistyped folder would empty the table, and no act would
            # refuse any more.
            parser.error(f"{options.design} holds no contract in p4/design/contracts_*.json")
        failures = failures_of(contracts)
        extract = json.dumps(failures, ensure_ascii=False, indent=2) + "\n"
        (root / EXTRACT).write_text(extract, encoding="utf-8")
    kinds = kinds_of(failures)
    (root / ACTS_FILE).write_text(formatted(str(ACTS_FILE), render(kinds)), encoding="utf-8")
    out = sys.stdout
    out.write(f"{ACTS_FILE}: {len(kinds)} operations\n")
    out.writelines(f"  {kind.value}: {count}\n" for kind, count in Counter(kinds.values()).items())
    without_kind = [operation for operation in failures if operation not in kinds]
    out.write(f"Operations whose failure names no single kind: {len(without_kind)}\n")
    out.writelines(f"  {operation}: {failures[operation]}\n" for operation in without_kind)
    return 0


if __name__ == "__main__":
    sys.exit(main())
