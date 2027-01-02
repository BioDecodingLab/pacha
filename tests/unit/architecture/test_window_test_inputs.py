"""Tests that scripts/check.sh knows every file outside window/ that the window's tests read.

An own run and the check of a pull request skip window-tests on a branch that changes none of the
files of the array WINDOW_TEST_INPUTS (D-1114). Some tests of the window read a module of the core,
to match its strings word for word. If the array lacked such a module, a change of it would reach
the merge queue before these tests first ran on it.

These tests therefore read the quoted texts of every script that vitest loads. A text counts as a
path from the window's folder, where vitest runs, and as a path from the script's own folder. A
path that a script puts together from parts hides the file that it names, so a path that leaves the
window with a part `${...}` fails, and so does a quoted `.py` name that leads to no file. Other
paths from parts can pass unseen, such as `join(process.cwd(), '..', 'docs', 'checks.md')`, so a
script writes its path whole, in one quoted text.
"""

import re
from collections.abc import Collection, Iterator
from os.path import normpath
from pathlib import Path

import pytest

from tests.support.check_scripts import ROOT, inputs_of

# vitest also loads the settings and the set-up files at the window's root; window/e2e belongs to
# Playwright.
SCRIPT_FOLDERS = ("src", "scripts", ".storybook")
SCRIPT_SUFFIXES = frozenset({".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"})
# A comment that starts its line. Comments name modules of the core, such as `answering.py`, that
# no test reads.
COMMENT = re.compile(r"^[ \t]*(?://[^\n]*|/\*.*?\*/)", re.MULTILINE | re.DOTALL)
# Any text between two quotes of one line. A closing quote may open the next text too, so an
# apostrophe earlier on the line hides no path.
QUOTED = re.compile(r"""['"`](?P<text>[^'"`\n]+)(?=['"`])""")


def _scripts(root: Path) -> Iterator[Path]:
    """Give each script that vitest loads from the window of a repository."""
    window = root / "window"
    below = (file for name in SCRIPT_FOLDERS for file in (window / name).rglob("*"))
    return (file for file in (*window.iterdir(), *below) if file.suffix in SCRIPT_SUFFIXES)


def _faults(root: Path, inputs: Collection[str]) -> list[str]:
    """Give each quoted path by which a change could pass the window's tests unseen.

    Args:
        root: The root of the repository.
        inputs: The files and folders of WINDOW_TEST_INPUTS, relative to the root.

    Returns:
        One line per fault, with the script, the quoted text and what is wrong with it.
    """
    return [
        f"{script.relative_to(root).as_posix()}: «{text}» {fault}"
        for script in sorted(_scripts(root))
        for text in _quoted_texts(script)
        if (fault := _fault(text, script, root, inputs))
    ]


def _quoted_texts(script: Path) -> list[str]:
    code = COMMENT.sub("", script.read_text(encoding="utf-8"))
    return [found["text"] for found in QUOTED.finditer(code)]


def _fault(text: str, script: Path, root: Path, inputs: Collection[str]) -> str | None:
    """Say what is wrong with one quoted text, or give None for a text without a fault."""
    if not text.startswith("../") and not text.endswith(".py"):
        return None
    window = root / "window"
    written, *hidden = text.split("${")
    paths = [Path(normpath(folder / written)) for folder in (window, script.parent)]
    outside = [path for path in paths if not path.is_relative_to(window)]
    if hidden and text.startswith("../") and outside:
        return "leaves window/ and holds a part that only the run knows"
    if text.endswith(".py") and not any(path.is_file() for path in paths):
        return "leads to no file"
    covered = [root / path for path in inputs]
    unknown = [path for path in outside if not any(path.is_relative_to(known) for known in covered)]
    if any(path.exists() for path in unknown):
        return "is no input of the check window-tests"
    return None


def _repository(folder: Path, script: str, text: str) -> Path:
    """Write an invented repository whose window holds one script of its own."""
    files = {
        "src/pacha/rules.py": 'REASON = "late"\n',
        "src/pacha/other.py": 'REASON = "early"\n',
        "window/vitest.config.ts": "export default {};\n",
        "window/src/home/texts.ts": "export {};\n",
        "window/scripts/tokens.ts": "export {};\n",
        "window/.storybook/main.ts": "export {};\n",
        script: text,
    }
    for name, content in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    return folder


def test_every_file_outside_the_window_that_its_tests_name_is_an_input() -> None:
    assert _faults(ROOT, inputs_of("WINDOW_TEST_INPUTS")) == []


def test_every_input_of_the_windows_tests_is_on_the_disk() -> None:
    # git finds no change under a path that no longer exists, so a module that moved would leave
    # a line behind that never runs the tests again.
    assert [path for path in inputs_of("WINDOW_TEST_INPUTS") if not (ROOT / path).exists()] == []


@pytest.mark.parametrize(
    ("script", "code", "fault"),
    [
        pytest.param(
            "window/src/home/Home.test.ts",
            "read(resolve(process.cwd(), '../src/pacha/other.py'));\n",
            "«../src/pacha/other.py» is no input of the check window-tests",
            id="from-the-folder-of-the-window",
        ),
        pytest.param(
            "window/src/home/Home.test.ts",
            "read(new URL('../../../src/pacha/other.py', import.meta.url));\n",
            "«../../../src/pacha/other.py» is no input of the check window-tests",
            id="from-the-folder-of-the-script",
        ),
        pytest.param(
            "window/scripts/tokens.test.ts",
            "it(\"reads the core's reason\", () => read('../src/pacha/other.py'));\n",
            "«../src/pacha/other.py» is no input of the check window-tests",
            id="after-an-apostrophe-on-its-line",
        ),
        pytest.param(
            "window/.storybook/preview.tsx",
            'read("../src/pacha/other.py");\n',
            "«../src/pacha/other.py» is no input of the check window-tests",
            id="in-the-settings-of-storybook",
        ),
        pytest.param(
            "window/vitest.setup.ts",
            "/* The core. */ read('../src/pacha/other.py');\n",
            "«../src/pacha/other.py» is no input of the check window-tests",
            id="at-the-root-of-the-window",
        ),
        pytest.param(
            "window/src/home/Home.test.ts",
            "readdirSync(resolve(process.cwd(), '../src/pacha'));\n",
            "«../src/pacha» is no input of the check window-tests",
            id="a-folder",
        ),
        pytest.param(
            "window/src/home/Home.test.ts",
            "read(`../src/pacha/${module}`);\n",
            "«../src/pacha/${module}» leaves window/ and holds a part that only the run knows",
            id="a-template",
        ),
        pytest.param(
            "window/src/home/Home.test.ts",
            "read(join(CORE, 'rules.py'));\n",
            "«rules.py» leads to no file",
            id="a-name-without-its-folder",
        ),
        pytest.param(
            "window/src/home/Home.test.ts",
            "read(`${CORE}/rules.py`);\n",
            "«${CORE}/rules.py» leads to no file",
            id="a-folder-that-only-the-run-knows",
        ),
    ],
)
def test_a_path_that_hides_a_file_from_the_check_is_found(
    tmp_path: Path, script: str, code: str, fault: str
) -> None:
    root = _repository(tmp_path, script, code)

    assert _faults(root, ["window", "src/pacha/rules.py"]) == [f"{script}: {fault}"]


@pytest.mark.parametrize(
    ("script", "code"),
    [
        pytest.param(
            "window/src/home/Home.test.ts", "read('../src/pacha/rules.py');\n", id="input"
        ),
        pytest.param("window/src/home/Home.test.ts", "import './texts.ts';\n", id="in-the-window"),
        pytest.param(
            "window/src/home/Home.test.ts",
            "// `other.py` writes it.\n/**\n * See '../src/pacha/other.py'.\n */\n",
            id="a-comment",
        ),
        pytest.param("window/e2e/home.spec.ts", "read('../src/pacha/other.py');\n", id="a-journey"),
    ],
)
def test_a_path_that_hides_nothing_from_the_check_is_no_fault(
    tmp_path: Path, script: str, code: str
) -> None:
    root = _repository(tmp_path, script, code)

    assert _faults(root, ["window", "src/pacha/rules.py"]) == []


def test_a_folder_among_the_inputs_covers_each_file_under_it(tmp_path: Path) -> None:
    script = "window/src/home/Home.test.ts"
    root = _repository(tmp_path, script, "read('../src/pacha/other.py');\n")

    assert _faults(root, ["window", "src/pacha"]) == []
