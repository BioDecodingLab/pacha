"""Run the generator: python -m tools.skeletons --design PATH [--dry-run].

The command prints one line per kind of outcome, the files it kept because someone changed
them, the method signatures of shared classes that two class diagrams give differently, the
enumeration values that the model or a contract adds, and the mandatory parameters that a
message of the sequence diagrams leaves out. The command exits 1, and writes nothing, in the
following cases:

- The design files contradict each other.
- A sentence too long for a summary line has no summary in tools/skeletons/summaries.json.
- A goal that repeats part of its summary has no text in tools/skeletons/goals.json.
- A class that the design describes only by a designer's note has no text in
  tools/skeletons/classes.json.
- A generated line still holds a term of the design files, such as «design item».
"""

import argparse
import os
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path

from tools.skeletons.classes import TABLE as CLASSES
from tools.skeletons.design import Design, check, load, read_glossary
from tools.skeletons.goals import TABLE as GOALS
from tools.skeletons.kernel import KernelWriter
from tools.skeletons.modules import ModuleWriter
from tools.skeletons.output import OPERATIONS, Outcome, operations_list, write_files
from tools.skeletons.placement import Placement
from tools.skeletons.prose import TABLE, design_terms_in


def _files(placement: Placement) -> Iterator[tuple[str, str]]:
    for path, text in KernelWriter(placement).files():
        yield f"src/pacha/shared_kernel/{path}", text
    for module in placement.design.modules:
        for path, text in ModuleWriter(placement, module).files():
            yield f"src/pacha/{module.package}/{path}", text


def _say(line: str) -> None:
    sys.stdout.write(f"{line}\n")


def _gaps(files: Sequence[tuple[str, str]]) -> list[str]:
    """Name each text that a person must still write, and each term of the design files left."""
    gaps = [
        f"no summary of at most {width} characters for: {text}"
        for text, width in sorted(TABLE.missing.items())
    ]
    gaps += [f"no text in goals.json for the goal: {goal}" for goal in sorted(GOALS.missing)]
    gaps += [
        f"no text in classes.json for the class described only by a note: {name}"
        for name in sorted(CLASSES.missing)
    ]
    gaps += [f"a term of the design files: {line}" for line in design_terms_in(files)]
    return gaps


def main(arguments: Sequence[str] | None = None) -> int:
    """Read the design files and write the skeletons.

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        The exit status: 1 in each case that the module's docstring lists, 0 otherwise.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.skeletons", description=__doc__)
    parser.add_argument(
        "--design",
        type=Path,
        default=os.environ.get("PACHA_DESIGN"),
        help="the folder of the design files; PACHA_DESIGN gives it by default",
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository's root")
    parser.add_argument("--dry-run", action="store_true", help="report without writing")
    options = parser.parse_args(arguments)
    if options.design is None:
        parser.error("give the design folder with --design or PACHA_DESIGN")
    glossary = read_glossary(options.root / "docs" / "glossary.md")
    design = load(Path(options.design).expanduser(), glossary)
    problems = check(design)
    for problem in problems:
        _say(f"design: {problem}")
    if problems:
        return 1
    placement = Placement(design)
    # Every file is made before any is written, so a failure leaves the tree and the ledger
    # as they were.
    files = list(_files(placement))
    gaps = _gaps(files)
    for gap in gaps:
        _say(gap)
    if gaps:
        return 1
    outcome = write_files(options.root, files, dry_run=options.dry_run)
    if not options.dry_run:
        OPERATIONS.write_text(operations_list(placement), encoding="utf-8")
    _report(design, outcome)
    return 0


def _report(design: Design, outcome: Outcome) -> None:
    """Print what the run did and what the design leaves for a person to decide."""
    _say(f"written: {len(outcome.written)}, unchanged: {len(outcome.unchanged)}")
    for path in outcome.written:
        _say(f"written: {path}")
    for path in outcome.kept:
        _say(f"kept, changed since the last run: {path}")
    for conflict in design.conflicts:
        _say(
            f"two signatures of {conflict.owner}.{conflict.method}: kept {conflict.kept}; "
            f"left out {conflict.dropped}"
        )
    for addition in design.additions:
        _say(f"value added: {addition}")
    for omission in design.omissions:
        _say(f"a message leaves out a mandatory parameter of {omission}")
    for text in sorted(set(TABLE.pairs) - TABLE.used):
        _say(f"summary no longer used: {text}")
    for goal in sorted(set(GOALS.texts) - GOALS.used):
        _say(f"goal text no longer used: {goal}")
    for name in sorted(set(CLASSES.texts) - CLASSES.used):
        _say(f"class text no longer used: {name}")


if __name__ == "__main__":
    sys.exit(main())
