"""rclone's process keeps the computer's variables, except those that point into the home folder.

rclone looks in its home folder at every start, so a home folder on a network server that stops
answering holds rclone back before it listens. The daemon therefore gives rclone the folder of
PACHA's configuration file as its home (D-263, D-1119).
"""

from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.adapters.rclone_process import RcloneAddress, _daemon_environment

_HOME = Path("/data/pacha")
_NAMES = st.one_of(
    st.sampled_from(["HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "PATH", "RCLONE_RC_PASS"]),
    st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ_", min_size=1, max_size=12),
)
_VARIABLES = st.dictionaries(_NAMES, st.text(max_size=20), max_size=8)


@given(parent=_VARIABLES, password=st.text(min_size=1, max_size=20))
def test_rclone_gets_its_own_home_and_sign_in_and_every_other_variable(
    parent: dict[str, str], password: str
) -> None:
    environment = _daemon_environment(parent, _HOME, password)

    assert environment["HOME"] == str(_HOME)
    assert environment["RCLONE_RC_USER"] == "pacha"
    assert environment["RCLONE_RC_PASS"] == password
    assert "XDG_CONFIG_HOME" not in environment
    assert "XDG_CACHE_HOME" not in environment
    changed = {"HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "RCLONE_RC_USER", "RCLONE_RC_PASS"}
    assert {name: value for name, value in parent.items() if name not in changed} == {
        name: value for name, value in environment.items() if name not in changed
    }


def test_the_computers_variables_stay_as_they_were() -> None:
    parent = {"HOME": "/home/iris", "XDG_CACHE_HOME": "/home/iris/.cache", "PATH": "/usr/bin"}

    _daemon_environment(parent, _HOME, "secret")

    assert parent == {
        "HOME": "/home/iris",
        "XDG_CACHE_HOME": "/home/iris/.cache",
        "PATH": "/usr/bin",
    }


def test_the_text_of_an_address_leaves_out_the_password() -> None:
    address = RcloneAddress("http://127.0.0.1:5572/", "an-invented-password")

    # An error that quotes the address may reach PACHA's log, where no password belongs (QA-0).
    assert "an-invented-password" not in f"{address} {address!r}"
