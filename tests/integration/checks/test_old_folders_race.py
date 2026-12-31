"""Run an invented test with the settings of pyproject.toml while pytest deletes an old folder.

All runs of pytest on one computer share one root for their temporary folders, and each run
deletes the older folders at its end. When another run changes such a folder at that moment,
pytest warns «(rm_rf) error removing», and ``filterwarnings`` makes an error of every warning
that it does not name. Only a whole run shows the exit code that follows, since the folders go
after the last test (D-1119).
"""

import os
import subprocess
import sys
from pathlib import Path

PROJECT_FILE = Path(__file__).resolve().parents[3] / "pyproject.toml"
FILTER_LINE = "  'ignore:\\(rm_rf\\) error removing:pytest.PytestWarning',\n"
# pytest keeps the folders of the last three runs, so the child, the fifth run, deletes two.
OLD_FOLDERS = 4
# pytest renames an old folder to «garbage-» and an identifier, empties the folder and removes it.
# Python announces each removal to an audit hook just before it happens. A file that the hook puts
# there makes the removal fail as another run would, at the same moment on every run of this test.
CONFTEST = """import sys
from pathlib import Path

late_files = ["late.txt"]


def put_late_file(event, arguments):
    if event == "os.rmdir" and late_files:
        folder = Path(arguments[0])
        if folder.name.startswith("garbage-"):
            (folder / late_files.pop()).touch()


sys.addaudithook(put_late_file)
"""


def _run_child(folder: Path, settings: str) -> subprocess.CompletedProcess[str]:
    """Run one passing test with the settings, in a root that holds folders of older runs."""
    suite = folder / "suite"
    suite.mkdir()
    (suite / "pyproject.toml").write_text(settings, encoding="utf-8")
    (suite / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    # pytest makes the run's folder, and later deletes the old ones, only for a test that asks for
    # a temporary folder.
    (suite / "test_quick.py").write_text("def test_quick(tmp_path):\n    pass\n", encoding="utf-8")
    for number in range(OLD_FOLDERS):
        (folder / "pytest-of-tester" / f"pytest-{number}").mkdir(parents=True)

    # A test worker runs this test, and the child must read none of the variables that pytest and
    # pytest-xdist set in it. LOGNAME names the person in the name of the root's folder.
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("PYTEST_")
    }
    environment |= {
        "LOGNAME": "tester",
        "PYTEST_DEBUG_TEMPROOT": str(folder),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    # pyproject.toml sets an option of pytest-bdd, which pytest refuses without the plugin.
    command = [sys.executable, "-m", "pytest", "test_quick.py", "-p", "pytest_bdd.plugin"]
    return subprocess.run(  # noqa: S603 -- the test runs its own interpreter on its own suite.
        command, capture_output=True, check=False, cwd=suite, env=environment, text=True
    )


def test_a_late_file_in_an_old_folder_fails_no_run(tmp_path: Path) -> None:
    completed = _run_child(tmp_path, PROJECT_FILE.read_text(encoding="utf-8"))

    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_without_the_filter_line_the_same_run_fails(tmp_path: Path) -> None:
    settings = PROJECT_FILE.read_text(encoding="utf-8").replace(FILTER_LINE, "")

    completed = _run_child(tmp_path, settings)

    assert completed.returncode == 1, completed.stdout + completed.stderr
    # The error leaves the late file behind. The child's log may lack the warning's own text,
    # because Python then also reports the directory listing that pytest left open.
    assert list(tmp_path.glob("pytest-of-tester/garbage-*/late.txt"))
