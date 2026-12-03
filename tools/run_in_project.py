"""Run a tool of the window or the Rust crate inside the project that holds each file.

The window and the Rust crate each keep their tools in their own folder, beside their
package.json or Cargo.toml (C19 of D-1066), so a hook must run ESLint or clippy from that
folder. This helper groups the files that pre-commit hands it by the nearest folder above
each file that holds the manifest, and runs the command once in each folder. In «files» mode
it appends that folder's files, relative to the folder; in «project» mode it checks the whole
project, as tsc and clippy do.

    python -m tools.run_in_project package.json files "npx --no-install eslint" <file> ...
    python -m tools.run_in_project Cargo.toml project "cargo clippy" <file> ...
"""

import argparse
import shlex
import subprocess  # nosec B404 # the helper exists to run the repository's own check tools.
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from enum import Enum
from pathlib import Path


class Mode(Enum):
    """Whether the command receives the files or checks the whole project."""

    FILES = "files"
    PROJECT = "project"


class NoProjectError(Exception):
    """A file sits under no folder that holds the manifest."""


def project_of(path: Path, manifest: str, root: Path) -> Path:
    """Find the nearest folder above a file that holds the manifest.

    Args:
        path: The file, relative to the root or absolute.
        manifest: The manifest's file name, such as package.json.
        root: The repository, above which the search stops.

    Returns:
        The folder that holds the manifest.

    Raises:
        NoProjectError: No folder between the file and the root holds the manifest.
    """
    root = root.resolve()
    folder = (root / path).resolve().parent
    while folder.is_relative_to(root):
        if (folder / manifest).is_file():
            return folder
        if folder == root:
            break
        folder = folder.parent
    msg = f"{path}: no {manifest} in its folder or above it"
    raise NoProjectError(msg)


def group_by_project(paths: Sequence[Path], manifest: str, root: Path) -> Mapping[Path, list[Path]]:
    """Group files by the project that holds each one.

    Args:
        paths: The files.
        manifest: The manifest's file name.
        root: The repository.

    Returns:
        Each project's folder with its files, relative to that folder.

    Raises:
        NoProjectError: A file belongs to no project.
    """
    groups: defaultdict[Path, list[Path]] = defaultdict(list)
    for path in paths:
        project = project_of(path, manifest, root)
        groups[project].append((root / path).resolve().relative_to(project))
    return groups


def _print(line: str) -> None:
    print(line, flush=True)  # noqa: T201 -- the header names the project whose output follows.


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command once in each project that holds one of the files.

    Args:
        argv: The command-line arguments without the program's name.

    Returns:
        0 when every run passes, and 1 when one fails or a file belongs to no project.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.run_in_project", description=__doc__)
    parser.add_argument("manifest", help="the manifest that marks a project, such as package.json")
    parser.add_argument("mode", type=Mode, help="«files» appends the files, «project» omits them")
    parser.add_argument(
        "command",
        help="the command, as one string that a POSIX shell would split into its words",
    )
    parser.add_argument("files", nargs="*", type=Path, help="the files that pre-commit hands over")
    arguments = parser.parse_args(argv)
    root = Path.cwd()
    try:
        groups = group_by_project(arguments.files, arguments.manifest, root)
    except NoProjectError as error:
        _print(str(error))
        return 1
    failed = False
    for project, files in sorted(groups.items()):
        command = shlex.split(arguments.command)
        if arguments.mode is Mode.FILES:
            command += [str(file) for file in files]
        _print(f"== {project.relative_to(root.resolve())}: {arguments.command}")
        result = subprocess.run(  # noqa: S603 -- the reviewed hook settings give the command.
            command,  # nosec B603 # the reviewed hook settings give the command; no shell runs.
            cwd=project,
            check=False,
        )
        failed = failed or result.returncode != 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
