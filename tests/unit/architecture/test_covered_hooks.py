"""Tests that a check covers each hook that the check «pre-commit» leaves out.

scripts/check.sh leaves out the hooks of its table COVERED_HOOKS, because another check of the same
run reads at least the files that the hook would read, by the same rules (D-1114). Nothing in the
run itself would show a pair that no longer holds. Each row below therefore states what the pair
rests on: the hook's settings, every command of its check, and the files that the check reads. A
test fails when one of them changes, and a person then judges the pair again: the row takes the
new text while the check still covers the hook, and otherwise the pair leaves the table. A covering
check may skip only a branch that changes no file that the hook would read.
"""

import re
import shutil
import subprocess
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from json import loads
from pathlib import Path

import pytest
from identify.identify import tags_from_path

from tests.support.check_scripts import (
    CHECK_SCRIPT,
    ROOT,
    WINDOW_LIBRARY,
    commands_of,
    functions_of,
    hook_settings,
    inputs_of,
    left_out_hooks,
)
from tools.run_in_project import NoProjectError, project_of

GIT = shutil.which("git") or "git"
START_LINE = re.compile(r"^start (?P<check>\S+) (?P<command>.+)$")
# The command by which a check skips a branch that changes none of the files of an array.
SKIP = re.compile(r'^if skip_when_unchanged "\$\{(?P<inputs>\w+)\[@\]\}"; then$')
NPM_SCRIPT = re.compile(r'^npm --prefix "\$WINDOW" run --silent (?P<name>\S+)$')
# The settings that name, install or schedule a hook and change nothing that it reads or reports. A
# test of its own keeps the pinned version of markdownlint-cli2 equal in the hook and the check.
NEUTRAL_SETTINGS = {"name", "language", "additional_dependencies", "stages", "require_serial"}
UV = "uv run --frozen --quiet"
IN_WINDOW = f"{UV} python -m tools.run_in_project package.json"
IN_CRATE = f"{UV} python -m tools.run_in_project Cargo.toml project"
PYTHON_AND_SETTINGS = r"\.py$|^pyproject\.toml$"
TYPESCRIPT = r"\.(ts|tsx|mts|cts)$"
CARGO_FILES = r"\.rs$|(^|/)Cargo\.(toml|lock)$"
# The body of repository_files: every tracked file, and every new one that git does not ignore.
REPOSITORY_FILES = r"""
git ls-files -z --cached --others --exclude-standard | while IFS= read -r -d '' file; do
if [ -f "$file" ]; then
printf '%s\0' "$file"
fi
done
"""
# The body of branch_base: the commit where the branch left main.
BRANCH_BASE = r"""
git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null || {
echo "no main branch to compare with, so the branch's commits are unknown"
return 1
}
"""
CLIPPY_CHECK = r"""
check_clippy
echo "cargo builds in $RUST_TARGET"
export CARGO_TARGET_DIR=$RUST_TARGET
cargo clippy --manifest-path "$RUST" --all-targets --all-features -- -D warnings || return 1
cargo clippy --manifest-path "$RUST" --all-targets -- -D warnings || return 1
cargo clippy --manifest-path "$FUZZ" --all-targets -- -D warnings
"""

# Whether a check reads a tracked file, given by its path from the root of the repository.
type CheckReads = Callable[[str, Path], bool]


def _every_file(_path: str, _root: Path) -> bool:
    return True


def _all_but_the_readme(path: str, _root: Path) -> bool:
    return path != "README.md"


def _named_as_python(path: str, _root: Path) -> bool:
    """Tell whether Ruff finds the file by itself in a folder, where it goes by the ending."""
    return path.endswith((".py", ".pyi"))


def _in_a_project(path: str, root: Path, manifest: str, projects: set[str]) -> bool:
    """Tell whether the hook would run in one of the projects that the check reads."""
    try:
        project = project_of(Path(path), manifest, root)
    except NoProjectError:
        return False
    return project.relative_to(root.resolve()).as_posix() in projects


def _in_the_window(path: str, root: Path) -> bool:
    return _in_a_project(path, root, "package.json", {"window"})


def _linted_in_the_window(path: str, root: Path) -> bool:
    """Tell whether `eslint .` reads the file: its settings name no pattern for .jsx files."""
    return _in_the_window(path, root) and not path.endswith(".jsx")


def _in_a_crate(path: str, root: Path) -> bool:
    return _in_a_project(path, root, "Cargo.toml", {"rust", "rust/fuzz"})


@dataclass(frozen=True)
class CoveredHook:
    """One pair of the table COVERED_HOOKS, with what it rests on.

    Attributes:
        hook: The hook's id in .pre-commit-config.yaml.
        check: The check of scripts/check.sh that covers the hook.
        settings: The hook's settings that decide what it runs and which files it reads.
        commands: Every bash command of the check, one per line, from the command of its start
            line to its last one, which decides the check's verdict. The body of a function and
            the text of an npm script follow the command that names them.
        check_reads: Whether the check reads a file that the hook would read. A hook that
            receives no file names reads what its command names, and so does its check.
    """

    hook: str
    check: str
    settings: Mapping[str, str]
    commands: str
    check_reads: CheckReads = _every_file

    def unread(self, paths: list[str], root: Path) -> list[str]:
        """Give the files that the hook would read and its check would not."""
        return [
            path
            for path in paths
            if _hook_reads(self.settings, path, root) and not self.check_reads(path, root)
        ]


COVERED_HOOKS = (
    CoveredHook(
        "ruff-lint",
        check="ruff-lint",
        settings={"entry": f"{UV} ruff check --force-exclude", "types_or": "[python, pyi]"},
        commands="run ruff check .",
        check_reads=_named_as_python,
    ),
    CoveredHook(
        "ruff-format",
        check="ruff-format",
        settings={
            "entry": f"{UV} ruff format --check --force-exclude",
            "types_or": "[python, pyi]",
        },
        commands="run ruff format --check .",
        check_reads=_named_as_python,
    ),
    CoveredHook(
        "mypy",
        check="mypy",
        settings={
            "entry": f"{UV} mypy",
            "files": r"\.pyi?$|^pyproject\.toml$|^uv\.lock$",
            "pass_filenames": "false",
        },
        commands=r"""
check_mypy
local system cache status=0 folders=("$PWD/src" "$PWD/tests" "$PWD/tools")
for system in linux win32 darwin; do
take_cache_slot "mypy-$system" cache "$OUT/mypy-cache-$system"
run mypy --platform "$system" --cache-dir "$cache" "${folders[@]}" 2>&1 |
sed "s/^/$system: /" || status=1
let_go_of_cache_slot
done
return "$status"
""",
    ),
    CoveredHook(
        "pylint",
        check="pylint",
        settings={
            "entry": "bash scripts/hooks/pylint.sh",
            "files": PYTHON_AND_SETTINGS,
            "pass_filenames": "false",
        },
        commands=r"""
check_pylint
UV_NO_SYNC=1 bash scripts/hooks/pylint.sh
""",
    ),
    CoveredHook(
        "bandit",
        check="bandit",
        settings={
            "entry": f"{UV} bandit -q -c pyproject.toml -r src tools",
            "files": PYTHON_AND_SETTINGS,
            "pass_filenames": "false",
        },
        commands="run bandit -q -c pyproject.toml -r src tools",
    ),
    CoveredHook(
        "import-linter",
        check="import-linter",
        settings={
            "entry": f"{UV} lint-imports",
            "files": PYTHON_AND_SETTINGS,
            "pass_filenames": "false",
        },
        commands="run lint-imports",
    ),
    CoveredHook(
        "prettier",
        check="window-prettier",
        settings={
            "entry": f'{IN_WINDOW} files "npx --no-install prettier --check"',
            "files": r"\.(ts|tsx|mts|cts|js|jsx|mjs|cjs|css)$",
        },
        commands=r"""
window_format
npm --prefix "$WINDOW" run --silent format:check
prettier --check .
""",
        check_reads=_in_the_window,
    ),
    CoveredHook(
        "eslint",
        check="window-eslint",
        settings={
            "entry": f'{IN_WINDOW} files "npx --no-install eslint --max-warnings 0"',
            "files": r"\.(ts|tsx|mts|cts|js|jsx|mjs|cjs)$",
        },
        commands=r"""
window_lint
npm --prefix "$WINDOW" run --silent lint
eslint . --max-warnings 0
""",
        check_reads=_linted_in_the_window,
    ),
    CoveredHook(
        "tsc",
        check="window-types",
        settings={
            "entry": f'{IN_WINDOW} project "npm run --silent typecheck"',
            "files": rf"{TYPESCRIPT}|(^|/)tsconfig[^/]*\.json$",
        },
        commands=r"""
window_types
npm --prefix "$WINDOW" run --silent typecheck
tsc -p tsconfig.node.json && tsc -p tsconfig.web.json && tsc -p tsconfig.e2e.json
""",
        check_reads=_in_the_window,
    ),
    CoveredHook(
        "vitest",
        check="window-tests",
        settings={
            "entry": f'{IN_WINDOW} files "npx --no-install vitest related --run --passWithNoTests"',
            "files": TYPESCRIPT,
        },
        commands=r"""
check_window_tests
if ! run_of_the_program || [ "${PACHA_CHECK_KIND:-}" = pr ]; then
if skip_when_unchanged "${WINDOW_TEST_INPUTS[@]}"; then
return 0
fi
fi
in_browser_queue window_tests "$OUT"
local out
out=$(realpath -m "$1")
(cd "$WINDOW" && PACHA_COVERAGE_DIR="$out/window-coverage" npx --no-install vitest run --coverage)
""",
        check_reads=_in_the_window,
    ),
    CoveredHook(
        "rustfmt",
        check="rust-format",
        settings={"entry": f'{IN_CRATE} "cargo fmt --check"', "files": r"\.rs$"},
        commands=r"""
check_rust_format
cargo fmt --manifest-path "$RUST" --check || return 1
cargo fmt --manifest-path "$FUZZ" --check
""",
        check_reads=_in_a_crate,
    ),
    CoveredHook(
        "clippy",
        check="clippy",
        settings={
            "entry": f'{IN_CRATE} "cargo clippy --all-targets --all-features -- -D warnings"',
            "files": CARGO_FILES,
        },
        commands=CLIPPY_CHECK,
        check_reads=_in_a_crate,
    ),
    CoveredHook(
        "clippy-default-features",
        check="clippy",
        settings={
            "entry": f'{IN_CRATE} "cargo clippy --all-targets -- -D warnings"',
            "files": CARGO_FILES,
        },
        commands=CLIPPY_CHECK,
        check_reads=_in_a_crate,
    ),
    CoveredHook(
        "cargo-deny",
        check="cargo-deny",
        settings={
            "entry": f'{IN_CRATE} "cargo deny check"',
            "files": r"(^|/)(Cargo\.(toml|lock)|deny\.toml)$",
        },
        commands=r"""
check_cargo_deny
if skip_when_unchanged "${RUST_DEPENDENCY_INPUTS[@]}"; then
return 0
fi
in_advisory_queue with_fetch_retries cargo deny --manifest-path "$RUST" check || return 1
in_advisory_queue with_fetch_retries cargo deny --manifest-path "$FUZZ" check
""",
        check_reads=_in_a_crate,
    ),
    # The patterns of the next three hooks admit only files of the folders that their checks read.
    CoveredHook(
        "vale",
        check="vale",
        settings={"entry": "vale --no-wrap", "files": r"^docs/.*\.md$"},
        # Vale fails on errors alone, so the check hides warnings and passes or fails as the hook.
        commands=r"""
check_vale
vale --no-wrap --minAlertLevel=error docs
""",
    ),
    CoveredHook(
        "markdownlint",
        check="markdownlint",
        settings={"entry": "markdownlint-cli2", "files": r"^(docs|src|tests)/.*\.md$"},
        commands=r"""
check_markdown
npx --no-install "markdownlint-cli2@$MARKDOWNLINT_VERSION" "docs/**/*.md" "src/**/*.md" \
  "tests/**/*.md" "rust/*.md" "window/**/*.md" "#window/node_modules"
""",
    ),
    CoveredHook(
        "actionlint",
        check="actionlint",
        settings={"entry": f"{UV} actionlint", "files": r"^\.github/workflows/.*\.ya?ml$"},
        commands="run actionlint",
    ),
    CoveredHook(
        "forbidden-paths",
        check="forbidden-paths",
        settings={"entry": f"{UV} python -m tools.forbidden_paths"},
        commands=rf"""
check_forbidden_paths
local files
mapfile -d '' -t files < <(repository_files)
{REPOSITORY_FILES}
run python -m tools.forbidden_paths "${{files[@]}}"
""",
    ),
    CoveredHook(
        "names",
        check="names",
        settings={
            "entry": f"{UV} python -m tools.names_check",
            "types": "[text]",
            "exclude": r"^README\.md$",
        },
        # The commands after the first call of tools.names_check read the branch's commit messages.
        commands=rf"""
check_names
local files messages="$OUT/commit-messages" base commit failed=0
mapfile -d '' -t files < <(repository_files | grep -z -v -x 'README.md')
{REPOSITORY_FILES}
run python -m tools.names_check "${{files[@]}}" || failed=1
base=$(branch_base) || {{
{BRANCH_BASE}
echo "$base"
return 1
}}
rm -rf "$messages"
mkdir -p "$messages"
for commit in $(git rev-list "$base..HEAD"); do
git log -1 --format=%B "$commit" >"$messages/$commit.txt"
done
mapfile -d '' -t files < <(find "$messages" -type f -print0)
if [ "${{#files[@]}}" -gt 0 ]; then
run python -m tools.names_check "${{files[@]}}" || failed=1
fi
return "$failed"
""",
        check_reads=_all_but_the_readme,
    ),
    CoveredHook(
        "silenced-checks",
        check="silenced-checks",
        settings={"entry": f"{UV} python -m tools.silenced_checks", "types": "[text]"},
        commands=rf"""
check_silenced
local files
mapfile -d '' -t files < <(repository_files)
{REPOSITORY_FILES}
run python -m tools.silenced_checks "${{files[@]}}"
""",
    ),
    CoveredHook(
        "scenario-flows",
        check="scenario-flows",
        settings={
            "entry": f"{UV} python -m tools.scenario_flows",
            "files": r"^(tests/acceptance/features/.*\.feature|docs/use-cases/UC-\d+\.md)$",
            "pass_filenames": "false",
        },
        commands="run python -m tools.scenario_flows --all",
    ),
)
EACH_PAIR = pytest.mark.parametrize("pair", COVERED_HOOKS, ids=lambda pair: pair.hook)


def _tags(file: Path) -> frozenset[str]:
    """Give the kinds of a file, such as «python» and «text», as pre-commit itself reads them."""
    return frozenset(tags_from_path(str(file)))


def _listed(setting: str) -> set[str]:
    """Give the names in a setting such as `[python, pyi]`."""
    return set(re.findall(r"\w+", setting))


def _hook_reads(settings: Mapping[str, str], path: str, root: Path) -> bool:
    """Tell whether pre-commit would start the hook for a file.

    Args:
        settings: The hook's settings, as the hooks file writes them.
        path: The file's path from the root, with forward slashes.
        root: The root of the repository, on disk.
    """
    if not re.search(settings.get("files", ""), path):
        return False
    if re.search(settings.get("exclude", "^$"), path):
        return False
    all_of, one_of = _listed(settings.get("types", "")), _listed(settings.get("types_or", ""))
    if not all_of and not one_of:
        return True
    tags = _tags(root / path)
    return all_of <= tags and (not one_of or bool(one_of & tags))


def _start_commands(script: str) -> dict[str, str]:
    """Give the command of each check that a script starts before its first `wait`."""
    before, wait, _ = script.partition("\nwait\n")
    assert wait, "scripts/check.sh holds no `wait`"
    starts = (START_LINE.match(line) for line in before.splitlines())
    return {start["check"]: start["command"] for start in starts if start}


def _spelt_out(command: str, functions: Mapping[str, str]) -> list[str]:
    """Give a command, then the commands of what it names: a function or an npm script.

    Args:
        command: One command of a check.
        functions: The body of each function of the check scripts, by its name. `run` and
            `skip_when_unchanged` are not among them, since tests of their own say what they do.
    """
    commands = [command]
    npm_script = NPM_SCRIPT.match(command)
    if npm_script:
        commands.append(_npm_scripts()[npm_script["name"]])
    for name in re.findall(r"\w+", command):
        for inner in commands_of(functions.get(name, "")):
            commands += _spelt_out(inner, functions)
    return commands


def _commands_of_the_check(check: str) -> list[str]:
    """Give every command of a check of scripts/check.sh, in order, from its start line on."""
    script = CHECK_SCRIPT.read_text(encoding="utf-8")
    # The script loads the library before it defines its own functions, so its own ones win.
    functions = functions_of(WINDOW_LIBRARY.read_text(encoding="utf-8")) | functions_of(script)
    del functions["run"], functions["skip_when_unchanged"]
    return _spelt_out(_start_commands(script)[check], functions)


def _inputs(array: str) -> set[str]:
    """Give the files of an array of inputs, each folder as all the tracked files under it."""
    paths = inputs_of(array)
    folders = tuple(f"{path}/" for path in paths if (ROOT / path).is_dir())
    return set(paths) | {file for file in _tracked_files() if file.startswith(folders)}


def _npm_scripts() -> dict[str, str]:
    """Give the npm scripts of the window, by name."""
    package = loads((ROOT / "window" / "package.json").read_text(encoding="utf-8"))
    return {name: str(command) for name, command in package["scripts"].items()}


def _tracked_files(*options: str) -> list[str]:
    """Give the files that git tracks and that lie on the disk, by their paths from the root."""
    listed = subprocess.run(  # noqa: S603 -- the test asks git for the repository's own files.
        [GIT, "ls-files", "-z", "--cached", *options], cwd=ROOT, capture_output=True, check=True
    )
    names = listed.stdout.decode("utf-8").split("\0")
    return [name for name in names if (ROOT / name).is_file()]


def test_the_script_leaves_out_the_hooks_of_these_rows_alone() -> None:
    assert left_out_hooks() == {pair.hook: pair.check for pair in COVERED_HOOKS}


@EACH_PAIR
def test_the_left_out_hook_still_runs_before_each_commit_with_the_settings_of_its_row(
    pair: CoveredHook,
) -> None:
    hook = hook_settings()[pair.hook]

    deciding = {name: value for name, value in hook.items() if name not in NEUTRAL_SETTINGS}

    assert "pre-commit" in hook["stages"].strip("[]").split(", ")
    assert deciding == pair.settings


@EACH_PAIR
def test_the_check_runs_the_commands_of_its_row_and_no_other(pair: CoveredHook) -> None:
    assert _commands_of_the_check(pair.check) == commands_of(pair.commands)


def test_run_starts_a_tool_of_the_project_and_ends_with_its_status() -> None:
    # Ten checks of the rows start their tool through this function, so one command after the
    # tool would hide the failures of them all.
    functions = functions_of(CHECK_SCRIPT.read_text(encoding="utf-8"))

    assert commands_of(functions["run"]) == ['uv run --no-sync "$@"']


@EACH_PAIR
def test_a_covering_check_skips_only_a_branch_that_changes_no_file_of_its_hook(
    pair: CoveredHook,
) -> None:
    # A check that skips calls skip_when_unchanged, or writes the file of a skip, whose name ends
    # in .skipped. test_dependency_checks_on_change.py runs the first way, and a check that skips
    # by the second way names no inputs, so nothing would show which branches it skips.
    read_by_the_hook = {path for path in _tracked_files() if _hook_reads(pair.settings, path, ROOT)}
    skips = [command for command in _commands_of_the_check(pair.check) if "skip" in command]

    calls = [SKIP.match(command) for command in skips]
    missed = [read_by_the_hook - _inputs(call["inputs"]) for call in calls if call]

    assert None not in calls
    assert missed == [set() for _ in skips]


@EACH_PAIR
def test_the_check_reads_every_tracked_file_that_the_hook_would_read(pair: CoveredHook) -> None:
    assert pair.unread(_tracked_files(), ROOT) == []


def test_git_tracks_no_python_file_that_gitignore_hides_from_ruff() -> None:
    # Ruff skips an ignored file when it searches a folder, and reads it when a hook names it.
    ignored = _tracked_files("--ignored", "--exclude-standard")

    assert [path for path in ignored if "python" in _tags(ROOT / path)] == []


def test_the_hook_mypy_reads_the_folders_that_its_check_names() -> None:
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    folders = re.findall(r'"\$PWD/(\w+)"', " ".join(_commands_of_the_check("mypy")))

    assert settings["tool"]["mypy"]["files"] == folders


def test_the_fuzz_crate_has_no_feature_that_only_the_hook_clippy_would_build() -> None:
    # The check reads the fuzz crate with its default features alone. An optional dependency
    # makes a feature of its own name.
    crate = tomllib.loads((ROOT / "rust" / "fuzz" / "Cargo.toml").read_text(encoding="utf-8"))

    optional = [
        name
        for name, dependency in crate["dependencies"].items()
        if isinstance(dependency, dict) and dependency.get("optional")
    ]

    assert crate.get("features", {}) == {}
    assert optional == []


@pytest.mark.parametrize(
    ("hook", "path"),
    [
        ("prettier", "tools/page.css"),
        ("prettier", "tools/commitlint/rules.mjs"),
        ("eslint", "docs/show.js"),
        ("eslint", "window/src/Card.jsx"),
        ("tsc", "tools/tsconfig.json"),
        ("vitest", "tools/commitlint/rules.test.ts"),
        ("rustfmt", "tools/loops/src/lib.rs"),
        ("clippy", "tools/loops/Cargo.toml"),
        ("clippy-default-features", "tools/loops/Cargo.toml"),
        ("cargo-deny", "tools/loops/deny.toml"),
        ("ruff-lint", "tools/report"),
        ("ruff-format", "tools/report"),
    ],
)
def test_a_file_that_only_the_hook_would_read_is_found(
    tmp_path: Path, hook: str, path: str
) -> None:
    # The invented repository holds a project of each kind that the checks read, one that they
    # do not, and a Python script without an ending, which its first line names as Python.
    read_by_both = ["core.py", "window/src/card.ts", "rust/Cargo.toml", "rust/fuzz/Cargo.toml"]
    manifests = ["window/package.json", "tools/commitlint/package.json", "tools/loops/Cargo.toml"]
    for name in [*read_by_both, *manifests, path]:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    (tmp_path / path).chmod(0o755)
    pair = next(pair for pair in COVERED_HOOKS if pair.hook == hook)

    unread = pair.unread([*read_by_both, path], tmp_path)

    assert unread == [path]
