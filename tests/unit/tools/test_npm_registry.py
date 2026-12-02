"""Tests of the registry that describes the releases of npm packages to the audit filter."""

import json
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from tools.npm_registry import NpmRegistry, RegistryError, RememberingRegistry, Requirements

_POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake npm is a shell script, which Windows cannot run"
)
_REQUIREMENTS_COMMAND = (
    "view pacote version dependencies optionalDependencies peerDependencies --json"
)


def _fake_npm(folder: Path, script: str, monkeypatch: pytest.MonkeyPatch) -> None:
    npm = folder / "npm"
    npm.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    npm.chmod(npm.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(folder))


def _answering_npm(
    folder: Path, command: str, answer: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The fake npm answers only the expected command, so a wrong command fails the test. The
    # PATH holds only the fake, so the script prints with the shell's own printf.
    script = f"test \"$*\" = \"{command}\" || exit 9\nprintf '%s\\n' '{json.dumps(answer)}'"
    _fake_npm(folder, script, monkeypatch)


# The latest release.


@_POSIX_ONLY
def test_npm_names_the_latest_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_npm(tmp_path, 'test "$*" = "view picomatch version" && echo 4.0.7', monkeypatch)

    assert NpmRegistry(tmp_path).latest_release("picomatch") == "4.0.7"


@_POSIX_ONLY
def test_a_failing_npm_names_no_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_npm(tmp_path, "echo offline >&2; exit 1", monkeypatch)

    with pytest.raises(RegistryError, match="offline"):
        NpmRegistry(tmp_path).latest_release("picomatch")


@_POSIX_ONLY
def test_a_version_from_a_failing_npm_names_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_npm(tmp_path, "echo 4.0.7; exit 1", monkeypatch)

    with pytest.raises(RegistryError):
        NpmRegistry(tmp_path).latest_release("picomatch")


@_POSIX_ONLY
def test_an_npm_that_prints_nothing_names_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_npm(tmp_path, "exit 0", monkeypatch)

    with pytest.raises(RegistryError):
        NpmRegistry(tmp_path).latest_release("picomatch")


def test_a_computer_without_npm_names_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(RegistryError, match="not on the PATH"):
        NpmRegistry(tmp_path).latest_release("picomatch")


# What the latest release requires.


@_POSIX_ONLY
def test_npm_describes_the_ranges_that_the_latest_release_declares(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = {"version": "22.0.1", "dependencies": {"tar": "^7.4.3", "ssri": "^13.0.0"}}
    _answering_npm(tmp_path, _REQUIREMENTS_COMMAND, answer, monkeypatch)

    requirements = NpmRegistry(tmp_path).latest_requirements("pacote")

    assert requirements == Requirements(
        version="22.0.1", ranges={"tar": ("^7.4.3",), "ssri": ("^13.0.0",)}
    )


@_POSIX_ONLY
def test_every_kind_of_requirement_gives_its_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = {
        "version": "22.0.1",
        "dependencies": {"tar": "^7.4.3"},
        "optionalDependencies": {"tar": "^7.5.0"},
        "peerDependencies": {"tar": ">=7 <9"},
    }
    _answering_npm(tmp_path, _REQUIREMENTS_COMMAND, answer, monkeypatch)

    requirements = NpmRegistry(tmp_path).latest_requirements("pacote")

    assert requirements.ranges == {"tar": ("^7.4.3", "^7.5.0", ">=7 <9")}


@_POSIX_ONLY
@pytest.mark.parametrize("kind", ["optionalDependencies", "peerDependencies"])
def test_a_package_required_under_one_other_kind_alone_gives_its_range(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A release that names tar only here still requires it, so the filter must not read it
    # as a release that no longer requires tar.
    answer = {"version": "22.0.1", "dependencies": {"ssri": "^13.0.0"}, kind: {"tar": "^7.4.3"}}
    _answering_npm(tmp_path, _REQUIREMENTS_COMMAND, answer, monkeypatch)

    requirements = NpmRegistry(tmp_path).latest_requirements("pacote")

    assert requirements.ranges == {"ssri": ("^13.0.0",), "tar": ("^7.4.3",)}


@_POSIX_ONLY
def test_a_release_that_requires_nothing_declares_no_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answering_npm(tmp_path, _REQUIREMENTS_COMMAND, "5.0.0", monkeypatch)

    requirements = NpmRegistry(tmp_path).latest_requirements("pacote")

    assert requirements == Requirements(version="5.0.0", ranges={})


@_POSIX_ONLY
def test_an_answer_without_a_version_describes_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answering_npm(tmp_path, _REQUIREMENTS_COMMAND, {"dependencies": {}}, monkeypatch)

    with pytest.raises(RegistryError, match="described no release"):
        NpmRegistry(tmp_path).latest_requirements("pacote")


# The releases that a range admits.


@_POSIX_ONLY
def test_npm_lists_the_releases_that_a_range_admits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answering_npm(tmp_path, "view tar@^7.5.23 version --json", ["7.5.23", "7.5.24"], monkeypatch)

    assert NpmRegistry(tmp_path).releases_within("tar", "^7.5.23") == ("7.5.23", "7.5.24")


@_POSIX_ONLY
def test_a_range_that_admits_one_release_lists_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answering_npm(tmp_path, "view tar@7.5.24 version --json", "7.5.24", monkeypatch)

    assert NpmRegistry(tmp_path).releases_within("tar", "7.5.24") == ("7.5.24",)


@_POSIX_ONLY
def test_a_range_that_admits_no_release_lists_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_npm(
        tmp_path, "echo 'npm error 404 No match found for version ^99.0.0' >&2; exit 1", monkeypatch
    )

    with pytest.raises(RegistryError, match="No match found"):
        NpmRegistry(tmp_path).releases_within("tar", "^99.0.0")


@_POSIX_ONLY
def test_an_answer_that_is_no_list_of_versions_lists_no_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answering_npm(tmp_path, "view tar@^7.5.23 version --json", {"7.5.24": 1}, monkeypatch)

    with pytest.raises(RegistryError, match="listed no release"):
        NpmRegistry(tmp_path).releases_within("tar", "^7.5.23")


# Each question asked once.


@dataclass
class _CountingRegistry:
    asked: list[tuple[str, ...]] = field(default_factory=list)

    def latest_release(self, package: str) -> str:
        self.asked.append(("latest", package))
        return "8.1.0"

    def latest_requirements(self, package: str) -> Requirements:
        self.asked.append(("requirements", package))
        if package == "offline-tool":
            msg = "npm view offline-tool named no release: offline"
            raise RegistryError(msg)
        return Requirements(version="22.0.1", ranges={"tar": ("^7.4.3",)})

    def releases_within(self, package: str, version_range: str) -> tuple[str, ...]:
        self.asked.append(("within", package, version_range))
        return ("7.4.3", "7.5.24")


def test_a_remembering_registry_asks_each_question_once() -> None:
    counting = _CountingRegistry()
    registry = RememberingRegistry(counting)

    answers = [
        (
            registry.latest_release("tar"),
            registry.latest_requirements("pacote"),
            registry.releases_within("tar", "^7.4.3"),
        )
        for _ in range(3)
    ]

    assert answers == [answers[0]] * 3
    assert counting.asked == [
        ("latest", "tar"),
        ("requirements", "pacote"),
        ("within", "tar", "^7.4.3"),
    ]


def test_a_remembering_registry_tells_two_questions_apart() -> None:
    counting = _CountingRegistry()
    registry = RememberingRegistry(counting)

    registry.releases_within("tar", "^7.4.3")
    registry.releases_within("tar", "^7.5.7")
    registry.releases_within("minipass", "^7.4.3")

    assert len(counting.asked) == 3


def test_a_remembering_registry_asks_a_failing_question_once_and_fails_each_time() -> None:
    counting = _CountingRegistry()
    registry = RememberingRegistry(counting)

    for _ in range(2):
        with pytest.raises(RegistryError, match="offline"):
            registry.latest_requirements("offline-tool")

    assert counting.asked == [("requirements", "offline-tool")]
