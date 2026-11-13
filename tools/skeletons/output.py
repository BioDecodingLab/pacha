"""Format the generated files with Ruff, write them safely and list the operations.

The generator writes over a file only while the file still matches the fingerprint that
the ledger generated.json kept when the generator last wrote it. A file that a task has
changed since then stays as it is, and the generator reports it, so running the generator
again never loses a body that someone filled.
"""

import hashlib
import json
import subprocess  # nosec B404 # The generator runs the project's own Ruff on its output.
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from tools.skeletons.members import operation_signature
from tools.skeletons.placement import Placement
from tools.skeletons.types import render

HERE: Final = Path(__file__).resolve().parent
LEDGER: Final = HERE / "generated.json"
OPERATIONS: Final = HERE / "operations.json"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _ruff(arguments: list[str], path: str, text: str) -> str:
    """Run Ruff on a text through its standard input and return what Ruff prints."""
    done = subprocess.run(  # noqa: S603  # nosec B603 # A fixed command of the project's own Ruff.
        [sys.executable, "-m", "ruff", *arguments, "--stdin-filename", path, "-"],
        input=text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if done.returncode not in {0, 1}:
        message = f"Ruff failed on {path}: {done.stderr.strip()}"
        raise RuntimeError(message)
    return done.stdout


def formatted(path: str, text: str) -> str:
    """Sort a file's imports and format it as the checks of scripts/check.sh expect.

    Args:
        path: The file's path, which tells Ruff the settings to use.
        text: The file's text.

    Returns:
        The formatted text.
    """
    sorted_imports = _ruff(["check", "--select", "I", "--fix-only", "--quiet"], path, text)
    return _ruff(["format", "--quiet"], path, sorted_imports or text)


@dataclass
class Outcome:
    """What one run of the generator did to the files.

    Attributes:
        written: The files written or rewritten.
        unchanged: The files that already held the generated text.
        kept: The files left as they are, because someone changed them since the generator
            wrote them.
    """

    written: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)


def write_files(root: Path, files: Iterable[tuple[str, str]], *, dry_run: bool) -> Outcome:
    """Write the generated files that are new or that nobody changed since the last run.

    Args:
        root: The repository's root.
        files: Each file's path below the root and its text, before formatting.
        dry_run: Whether to only report what a run would do.

    Returns:
        What the run did, or would do.
    """
    ledger: dict[str, str] = (
        json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    )
    outcome = Outcome()
    for path, text in files:
        final = formatted(path, text)
        target = root / path
        current = target.read_text(encoding="utf-8") if target.exists() else None
        if current == final:
            outcome.unchanged.append(path)
            ledger[path] = _digest(final)
            continue
        if current is not None and ledger.get(path) != _digest(current):
            outcome.kept.append(path)
            continue
        outcome.written.append(path)
        ledger[path] = _digest(final)
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(final, encoding="utf-8")
    if not dry_run:
        LEDGER.write_text(
            json.dumps(dict(sorted(ledger.items())), indent=1) + "\n", encoding="utf-8"
        )
    return outcome


def operations_list(placement: Placement) -> str:
    """List each operation's module, service and signature, as the tests check them.

    Each type is written in full, such as ``pacha.shared_kernel.identifiers.PersonId``, the
    form in which the test prints the annotation it finds.

    Args:
        placement: The homes of all types.

    Returns:
        The JSON text.
    """
    design = placement.design

    def full(name: str) -> str:
        symbol = placement.kernel_symbol(name)
        if symbol is None:
            message = f"the catalog names {name}, which the kernel lacks"
            raise KeyError(message)
        return f"{symbol.module}.{symbol.name}"

    rows: dict[str, Mapping[str, object]] = {}
    for module in design.modules:
        for name in module.operations:
            signature = operation_signature(design.operations[name])
            rows[name] = {
                "module": module.package,
                "service": module.service,
                "params": [[param, render(expr, full)] for param, expr, _ in signature.params],
                "returns": render(signature.returns, full),
            }
    return json.dumps(dict(sorted(rows.items())), indent=1) + "\n"
