"""Write the tables of every module's file: python -m tools.module_tables --design PATH | --extract.

With --design, the command reads the class diagrams from the design folder, or from the folder
that PACHA_DESIGN names, and writes their extract to tools/module_tables/design.json. With
--extract, it reads that committed extract and no design folder. Either way it then writes each
module's tables.py. The version of a module's tables follows its statements, so a change of the
statements changes the version, and the update rebuilds the module's file (S2 of D-1061).
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from tools.module_tables.design import EXTRACT, from_json, read_design, to_json
from tools.module_tables.render import generated_files


def main(arguments: Sequence[str] | None = None) -> int:
    """Write the tables from the class diagrams or their extract; --design writes the extract too.

    A change of the class diagrams runs --design. A change of the additions alone, and the merge
    of two changes, run --extract, because the shared design folder can hold classes that no
    merged pull request carries (the arbiter's ruling of 16 December 2026 under D-1114).

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        The exit status, 0 once every file is written.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.module_tables", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository's root")
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--design",
        type=Path,
        default=os.environ.get("PACHA_DESIGN"),
        help="the design folder, which holds p4/design/dcd_*.json; PACHA_DESIGN by default",
    )
    source.add_argument(
        "--extract",
        action="store_true",
        help="read the committed extract, tools/module_tables/design.json, and no design folder",
    )
    options = parser.parse_args(arguments)
    if not options.extract and options.design is None:
        parser.error("name the design folder with --design or PACHA_DESIGN, or give --extract")
    if options.extract:
        designs = from_json(EXTRACT.read_text(encoding="utf-8"))
    else:
        designs = read_design(options.design)
    # Every file is written before any is saved, so a design that fails a rule changes nothing.
    files = generated_files(designs)
    if not options.extract:
        EXTRACT.write_text(to_json(designs), encoding="utf-8")
    for path, text in files:
        (options.root / path).write_text(text, encoding="utf-8")
        sys.stdout.write(f"{path}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
