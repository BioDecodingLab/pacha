"""Write the tables of every module's file: python -m tools.module_tables --design PATH.

The command reads the class diagrams from the design folder, or from the folder that
PACHA_DESIGN names, and writes their extract to tools/module_tables/design.json. It then writes
each module's tables.py and raises a module's version only when its statements change, keeping
each version in tools/module_tables/versions.json (S2 of D-1061).
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from tools.module_tables.design import EXTRACT, read_design, to_json
from tools.module_tables.render import (
    generated_files,
    next_version,
    read_versions,
    write_versions,
)
from tools.module_tables.rules import plan, statements


def main(arguments: Sequence[str] | None = None) -> int:
    """Read the class diagrams and write the extract, the versions and the tables.

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        The exit status, 0 once every file is written.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.module_tables", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository's root")
    parser.add_argument(
        "--design",
        type=Path,
        default=os.environ.get("PACHA_DESIGN"),
        help="the design folder, which holds p4/design/dcd_*.json; PACHA_DESIGN by default",
    )
    options = parser.parse_args(arguments)
    if options.design is None:
        parser.error("name the design folder with --design or PACHA_DESIGN")
    designs = read_design(options.design)
    earlier = read_versions()
    versions = {
        design.module: next_version(earlier.get(design.module), statements(plan(design)))
        for design in designs
    }
    # Every file is written before any is saved, so a design that fails a rule changes nothing.
    files = generated_files(designs, versions)
    EXTRACT.write_text(to_json(designs), encoding="utf-8")
    write_versions(versions)
    for design, (path, text) in zip(designs, files, strict=True):
        (options.root / path).write_text(text, encoding="utf-8")
        sys.stdout.write(f"{path}: version {versions[design.module].number}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
