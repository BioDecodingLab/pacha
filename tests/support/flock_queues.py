"""Stand-ins for the tests of the queues of scripts/lib/advisories.sh and scripts/lib/browsers.sh.

Both queues make a check run wait for its turn on a lock file through flock (D-1119). Their tests
hold a queue's lock as another check run would, put a flock that records its arguments first on
the PATH, or give a PATH without flock, as a Mac offers.
"""

import fcntl
import os
import shutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

BASH = shutil.which("bash") or "bash"
TOUCH = shutil.which("touch") or "touch"

# The program runs the queues only on the node, which runs Linux, and Windows lacks fcntl's locks
# (D-1119). mypy, which checks the code as Windows too, follows only a test of sys.platform, so
# this assertion tells it the module's systems. The two queue tests import the module itself and
# reach its names only after their own such assertion, and tests/integration/checks/conftest.py
# keeps pytest on Windows from importing them.
assert sys.platform != "win32"


@contextmanager
def held_lock(lock: Path) -> Iterator[None]:
    """Hold a queue's lock, as another check run of the node would, until the block ends.

    Args:
        lock: The queue's lock file, which the block creates with its folder.

    Yields:
        Nothing; the lock lasts while the block runs.
    """
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("w", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def recording_flock(folder: Path, flock: str) -> tuple[str, Path]:
    """Put a flock first on a PATH that writes down its arguments and hands the call on.

    The stand-in calls the real flock, so a queued run still takes the queue's lock.

    Args:
        folder: The test's own folder, which receives the stand-in and the file of arguments.
        flock: The real flock.

    Returns:
        The PATH, and the file where the stand-in writes its arguments, one per line.
    """
    stand_ins = folder / "bin"
    stand_ins.mkdir()
    arguments = folder / "flock-arguments"
    stand_in = stand_ins / "flock"
    stand_in.write_text(
        f'#!{BASH}\nprintf "%s\\n" "$@" >"{arguments}"\nexec "{flock}" "$@"\n', encoding="utf-8"
    )
    stand_in.chmod(0o755)
    return f"{stand_ins}{os.pathsep}{os.environ['PATH']}", arguments


def path_without_flock(folder: Path) -> str:
    """Give a PATH that holds only touch, as a computer without flock, such as a Mac, offers.

    Args:
        folder: The test's own folder, which receives the PATH's one folder.

    Returns:
        The PATH.
    """
    tools = folder / "bin"
    tools.mkdir()
    (tools / "touch").symlink_to(TOUCH)
    return str(tools)
