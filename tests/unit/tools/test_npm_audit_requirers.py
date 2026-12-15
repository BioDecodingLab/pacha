"""Tests of condition 2's second way: no package that requires a flagged install can take a fix."""

from collections.abc import Callable, Mapping

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.support.npm_audit import (
    ADDED,
    TAR_7,
    TAR_8,
    TAR_ADVISORY,
    TOOLS,
    FakeRegistry,
    fix_sources,
    lock_file,
    tar_entry,
    tar_registry,
)
from tools.npm_audit_exceptions import Advisory, AdvisoryId, Severity, Verdict, judge
from tools.npm_registry import Requirements

# The scene of 2 December 2026 in tests.support.npm_audit: tar 7.5.24 is flagged below 8.0.2,
# tar 8 exists, npm reports a fix that it cannot install, and the tools that require tar
# accept only tar 7.


def _tar_advisory(vulnerable_range: str = "<8.0.2") -> Advisory:
    return Advisory(
        advisory=AdvisoryId(TAR_ADVISORY),
        package="tar",
        title="tar writes outside the folder that it extracts into",
        severity=Severity.HIGH,
        vulnerable_range=vulnerable_range,
        fix_offered=True,
    )


def _judge_tar(
    registry: FakeRegistry,
    lock: Mapping[str, Mapping[str, object]] | None = None,
    vulnerable_range: str = "<8.0.2",
) -> Verdict:
    sources = fix_sources(registry, lock_file(TOOLS if lock is None else lock))
    advisory = _tar_advisory(vulnerable_range)
    return judge(advisory, tar_entry(), shipped_pass=True, today=ADDED, sources=sources)


def test_an_advisory_passes_while_every_requirer_admits_only_flagged_releases() -> None:
    verdict = _judge_tar(tar_registry())

    assert verdict.passed
    assert verdict.line.startswith(f"{TAR_ADVISORY} in tar (high) passes until 2026-12-17")


def test_an_advisory_fails_once_one_requirer_admits_a_fixed_release() -> None:
    pacote = Requirements(version="23.0.0", ranges={"tar": ("^8.0.0",)})

    verdict = _judge_tar(tar_registry(pacote))

    assert not verdict.passed
    assert verdict.line == (
        f"{TAR_ADVISORY} in tar (high) fails: npm audit fix can install a fixed release,"
        " so install it; pacote 23.0.0 accepts tar ^8.0.0, which admits the fixed release"
        " 8.0.2, so update pacote"
    )


def test_a_second_declared_range_that_admits_a_fixed_release_fails_the_advisory() -> None:
    pacote = Requirements(version="23.0.0", ranges={"tar": ("^7.4.3", ">=7.5.0 <9.0.0")})

    verdict = _judge_tar(tar_registry(pacote))

    assert "accepts tar >=7.5.0 <9.0.0, which admits the fixed release 8.0.2" in verdict.line


def test_a_flagged_release_after_the_install_is_no_fix() -> None:
    pacote = Requirements(version="23.0.0", ranges={"tar": ("^8.0.0",)})

    verdict = _judge_tar(tar_registry(pacote), vulnerable_range="<8.2.0")

    assert verdict.passed


def test_a_release_before_the_range_is_a_downgrade_and_no_fix() -> None:
    verdict = _judge_tar(tar_registry(), vulnerable_range=">=7.5.22 <8.0.0")

    assert verdict.passed


def test_an_advisory_fails_when_a_requirer_no_longer_requires_the_package() -> None:
    pacote = Requirements(version="23.0.0", ranges={"ssri": ("^13.0.0",)})

    verdict = _judge_tar(tar_registry(pacote))

    assert not verdict.passed
    assert verdict.line.endswith("pacote 23.0.0 no longer requires tar, so update pacote")


def test_an_advisory_fails_when_the_window_requires_the_flagged_package_itself() -> None:
    lock: Mapping[str, Mapping[str, object]] = {
        **TOOLS,
        "": {"name": "window", "devDependencies": {"tar": "^7.5.0"}},
    }

    verdict = _judge_tar(tar_registry(), lock)

    assert not verdict.passed
    assert verdict.line.endswith("the window's package.json requires tar, so change its range")


def test_an_advisory_fails_when_no_package_requires_the_flagged_install() -> None:
    lock: Mapping[str, Mapping[str, object]] = {
        "": {"name": "window"},
        "node_modules/tar": {"version": "7.5.24"},
    }

    verdict = _judge_tar(tar_registry(), lock)

    assert not verdict.passed
    assert verdict.line.endswith("the lock file names no package that requires a flagged tar")


def test_an_advisory_fails_when_the_lock_file_installs_the_package_under_an_alias() -> None:
    # app-builder-lib and pacote hold tar 7, yet archiver's tar sits in the folder t.
    lock: Mapping[str, Mapping[str, object]] = {
        **TOOLS,
        "node_modules/archiver": {"version": "9.0.0", "dependencies": {"t": "npm:tar@^7.5.0"}},
        "node_modules/t": {"name": "tar", "version": "7.5.24"},
    }

    verdict = _judge_tar(tar_registry(), lock)

    assert not verdict.passed
    assert verdict.line.endswith(
        "the lock file installs tar under an alias in node_modules/t,"
        " whose requirers the filter does not read"
    )


def test_a_requirer_of_a_fixed_install_needs_no_check() -> None:
    # archiver keeps a fixed tar of its own, so only the flagged install's requirers count.
    lock: Mapping[str, Mapping[str, object]] = {
        **TOOLS,
        "node_modules/archiver": {"version": "9.0.0", "dependencies": {"tar": "^8.0.0"}},
        "node_modules/archiver/node_modules/tar": {"version": "8.0.2"},
    }

    verdict = _judge_tar(tar_registry(), lock)

    assert verdict.passed


@pytest.mark.parametrize(
    ("registry", "cause"),
    [
        (FakeRegistry({}), "npm view app-builder-lib described no release"),
        (
            FakeRegistry(
                {}, requirements={"app-builder-lib": Requirements("26.18.0", {"tar": ("^7",)})}
            ),
            "npm view tar@^7 named no release",
        ),
    ],
)
def test_an_advisory_fails_when_the_registry_cannot_answer_about_a_requirer(
    registry: FakeRegistry, cause: str
) -> None:
    verdict = _judge_tar(registry)

    assert not verdict.passed
    assert verdict.line.endswith(cause)


def test_an_install_that_the_filter_cannot_read_still_needs_its_requirers_checked() -> None:
    lock: Mapping[str, Mapping[str, object]] = {
        **TOOLS,
        "node_modules/tar": {"version": "7.5.24-beta.1"},
    }

    verdict = _judge_tar(tar_registry(), lock)

    assert not verdict.passed
    assert verdict.line.endswith("cannot read the version '7.5.24-beta.1'")


def test_a_release_that_the_filter_cannot_read_fails_the_advisory() -> None:
    registry = tar_registry()
    registry.within["tar", "^7.4.3"] = (*TAR_7, "8.0.0-rc.1")

    verdict = _judge_tar(registry)

    assert not verdict.passed
    assert "cannot read the version '8.0.0-rc.1'" in verdict.line


# The chain of 15 December 2026 in short: node-gyp's latest release accepts tar 8, but the
# latest @electron/rebuild accepts only node-gyp 12, whose releases accept only tar 7.
_CHAIN: dict[str, dict[str, object]] = {
    "": {"name": "window", "devDependencies": {"app-builder-lib": "^26.0.0"}},
    "node_modules/app-builder-lib": {
        "version": "26.18.0",
        "dependencies": {"tar": "^7.5.7", "@electron/rebuild": "^4.2.1"},
    },
    "node_modules/@electron/rebuild": {"version": "4.2.1", "dependencies": {"node-gyp": "^12.2.0"}},
    "node_modules/node-gyp": {"version": "12.4.0", "dependencies": {"tar": "^7.5.4"}},
    "node_modules/tar": {"version": "7.5.24"},
}
_NODE_GYP_CAUSE = (
    f"{TAR_ADVISORY} in tar (high) fails: npm audit fix can install a fixed release, so install"
    " it; node-gyp 13.2.0 accepts tar ^8.0.0, which admits the fixed release 8.0.2, so update"
    " node-gyp"
)


def _chain_registry(latest: Mapping[str, Requirements] | None = None) -> FakeRegistry:
    registry = tar_registry()
    registry.requirements.update(
        {
            "app-builder-lib": Requirements(
                version="26.18.0", ranges={"tar": ("^7.5.7",), "@electron/rebuild": ("^4.2.1",)}
            ),
            "@electron/rebuild": Requirements(version="4.2.1", ranges={"node-gyp": ("^12.2.0",)}),
            "node-gyp": Requirements(version="13.2.0", ranges={"tar": ("^8.0.0",)}),
            **(latest or {}),
        }
    )
    registry.within.update(
        {
            ("tar", "^7.5.4"): TAR_7[4:],
            ("node-gyp", "^12.1.0"): ("12.1.0", "12.2.0", "12.3.0", "12.4.0"),
            ("node-gyp", "^12.2.0"): ("12.2.0", "12.3.0", "12.4.0"),
            ("node-gyp", "^13.0.0"): ("13.0.0", "13.2.0"),
            ("node-gyp", ">=12.2.0"): ("12.2.0", "12.3.0", "12.4.0", "13.0.0", "13.2.0"),
            ("@electron/rebuild", "^4.2.1"): ("4.2.1",),
            ("@electron/rebuild", "^5.0.0"): ("5.0.0",),
        }
    )
    return registry


def test_a_requirer_that_its_own_requirers_keep_below_the_fix_lets_the_advisory_pass() -> None:
    verdict = _judge_tar(_chain_registry(), _CHAIN)

    assert verdict.passed


def test_a_holder_that_drops_node_gyp_holds_node_gyp_while_its_own_holder_keeps_it() -> None:
    # @electron/rebuild 5.0.0 needs no node-gyp, yet app-builder-lib keeps @electron/rebuild 4.
    registry = _chain_registry({"@electron/rebuild": Requirements(version="5.0.0", ranges={})})

    verdict = _judge_tar(registry, _CHAIN)

    assert verdict.passed


def test_a_requirer_that_drops_tar_lets_the_advisory_pass_while_its_holders_keep_it() -> None:
    # node-gyp 13.2.0 would need no tar, yet @electron/rebuild keeps node-gyp at 12.
    registry = _chain_registry({"node-gyp": Requirements(version="13.2.0", ranges={})})

    verdict = _judge_tar(registry, _CHAIN)

    assert verdict.passed


def _rebuild_admits_a_later_node_gyp(registry: FakeRegistry) -> None:
    registry.within["node-gyp", "^12.2.0"] = ("12.2.0", "12.3.0", "12.4.0", "12.5.0")


def _app_builder_admits_a_later_rebuild(registry: FakeRegistry) -> None:
    registry.requirements["@electron/rebuild"] = Requirements(
        version="4.3.0", ranges={"node-gyp": ("^13.0.0",)}
    )
    registry.within["@electron/rebuild", "^4.2.1"] = ("4.2.1", "4.3.0")


def _the_window_lets_app_builder_drop_node_gyp(registry: FakeRegistry) -> None:
    registry.requirements["@electron/rebuild"] = Requirements(version="5.0.0", ranges={})
    registry.requirements["app-builder-lib"] = Requirements(
        version="27.0.0", ranges={"tar": ("^7.5.7",), "@electron/rebuild": ("^5.0.0",)}
    )


@pytest.mark.parametrize(
    "lets_it_move",
    [
        _rebuild_admits_a_later_node_gyp,
        _app_builder_admits_a_later_rebuild,
        _the_window_lets_app_builder_drop_node_gyp,
    ],
)
def test_a_requirer_that_a_chain_above_it_lets_move_fails_the_advisory(
    lets_it_move: Callable[[FakeRegistry], None],
) -> None:
    registry = _chain_registry()
    lets_it_move(registry)

    verdict = _judge_tar(registry, _CHAIN)

    assert verdict.line == _NODE_GYP_CAUSE


@pytest.mark.parametrize(
    "ranges",
    [
        {"dependencies": {"tar": "*"}},
        {"dependencies": {"tar": "^7.5.4"}, "peerDependencies": {"tar": "*"}},
    ],
)
def test_a_requirer_whose_own_range_admits_a_fixed_release_fails_the_advisory(
    ranges: Mapping[str, object],
) -> None:
    lock: Mapping[str, Mapping[str, object]] = {
        **_CHAIN,
        "node_modules/node-gyp": {"version": "12.4.0", **ranges},
    }
    registry = _chain_registry()
    registry.within["tar", "*"] = TAR_7 + TAR_8

    verdict = _judge_tar(registry, lock)

    assert not verdict.passed
    assert verdict.line.endswith(
        "node-gyp 12.4.0 accepts tar *, which admits the fixed release 8.0.2, so update tar"
    )


def test_a_requirer_that_no_package_requires_counts_as_free_to_move() -> None:
    lock: Mapping[str, Mapping[str, object]] = {
        key: value for key, value in _CHAIN.items() if "rebuild" not in key
    }

    verdict = _judge_tar(_chain_registry(), lock)

    assert verdict.line == _NODE_GYP_CAUSE


def test_one_holder_that_lets_the_requirer_move_fails_the_advisory_beside_one_that_holds() -> None:
    lock: Mapping[str, Mapping[str, object]] = {
        **_CHAIN,
        "": {
            "name": "window",
            "devDependencies": {"app-builder-lib": "^26.0.0", "@npmcli/run-script": "^10.0.0"},
        },
        "node_modules/@npmcli/run-script": {
            "version": "10.0.4",
            "dependencies": {"node-gyp": "^12.1.0"},
        },
    }
    run_script = Requirements(version="11.0.1", ranges={"node-gyp": ("^13.0.0",)})

    verdict = _judge_tar(_chain_registry({"@npmcli/run-script": run_script}), lock)

    assert verdict.line == _NODE_GYP_CAUSE


def test_a_chain_that_comes_back_to_a_package_on_it_counts_as_free_to_move() -> None:
    # node-gyp requires @electron/rebuild too, so the climb from @electron/rebuild returns to
    # node-gyp, which proves nothing about whether node-gyp can move.
    lock: Mapping[str, Mapping[str, object]] = {
        **_CHAIN,
        "node_modules/node-gyp": {
            "version": "12.4.0",
            "dependencies": {"tar": "^7.5.4", "@electron/rebuild": "^4.2.1"},
        },
    }
    rebuild = Requirements(version="4.3.0", ranges={"node-gyp": ("^13.0.0",)})

    verdict = _judge_tar(_chain_registry({"@electron/rebuild": rebuild}), lock)

    assert verdict.line == _NODE_GYP_CAUSE


def test_an_advisory_fails_when_the_registry_cannot_answer_about_a_holder() -> None:
    registry = _chain_registry()
    del registry.requirements["@electron/rebuild"]

    verdict = _judge_tar(registry, _CHAIN)

    assert verdict.line == f"{_NODE_GYP_CAUSE}; npm view @electron/rebuild described no release"


def test_a_release_that_the_filter_cannot_read_above_the_requirer_fails_the_advisory() -> None:
    registry = _chain_registry()
    registry.within["node-gyp", "^12.2.0"] = ("12.2.0", "12.4.0", "12.5.0-rc.1")

    verdict = _judge_tar(registry, _CHAIN)

    assert verdict.line == f"{_NODE_GYP_CAUSE}; cannot read the version '12.5.0-rc.1'"


def test_a_holder_whose_second_range_admits_a_later_release_fails_the_advisory() -> None:
    lock: Mapping[str, Mapping[str, object]] = {
        **_CHAIN,
        "node_modules/@electron/rebuild": {
            "version": "4.2.1",
            "dependencies": {"node-gyp": "^12.2.0"},
            "peerDependencies": {"node-gyp": ">=12.2.0"},
        },
    }

    verdict = _judge_tar(_chain_registry(), lock)

    assert verdict.line == _NODE_GYP_CAUSE


def _aliased_chain(alias: str) -> dict[str, dict[str, object]]:
    # @electron/rebuild installs node-gyp in the folder gyp, under the npm alias given.
    chain = {key: value for key, value in _CHAIN.items() if key != "node_modules/node-gyp"}
    return {
        **chain,
        "node_modules/@electron/rebuild": {"version": "4.2.1", "dependencies": {"gyp": alias}},
        "node_modules/gyp": {
            "name": "node-gyp",
            "version": "12.4.0",
            "dependencies": {"tar": "^7.5.4"},
        },
    }


def test_a_holder_whose_alias_admits_a_later_release_fails_the_advisory() -> None:
    # app-builder-lib keeps @electron/rebuild at 4.2.1, whose alias admits node-gyp 13.
    alias = "npm:node-gyp@>=12.2.0"
    rebuild = Requirements(version="4.2.1", ranges={"gyp": (alias,)})

    verdict = _judge_tar(_chain_registry({"@electron/rebuild": rebuild}), _aliased_chain(alias))

    assert verdict.line == _NODE_GYP_CAUSE


def test_a_holder_whose_alias_keeps_the_install_at_its_version_lets_the_advisory_pass() -> None:
    # app-builder-lib admits @electron/rebuild 4.3.0, which keeps the alias of node-gyp 12.
    alias = "npm:node-gyp@^12.2.0"
    registry = _chain_registry(
        {"@electron/rebuild": Requirements(version="4.3.0", ranges={"gyp": (alias,)})}
    )
    registry.within["@electron/rebuild", "^4.2.1"] = ("4.2.1", "4.3.0")

    verdict = _judge_tar(registry, _aliased_chain(alias))

    assert verdict.passed


@pytest.mark.parametrize("alias", ["npm:node-gyp", "npm:node-gyp@", "npm:nan@^12.2.0"])
def test_an_alias_that_the_filter_cannot_read_fails_the_advisory(alias: str) -> None:
    verdict = _judge_tar(_chain_registry(), _aliased_chain(alias))

    assert verdict.line == f"{_NODE_GYP_CAUSE}; cannot read the alias {alias!r} of node-gyp"


_RELEASES = st.lists(
    st.tuples(st.integers(6, 9), st.integers(0, 6), st.integers(0, 30)), max_size=12
)


@given(_RELEASES)
def test_an_advisory_passes_exactly_when_no_later_release_leaves_the_range(
    releases: list[tuple[int, int, int]],
) -> None:
    within = tuple(".".join(map(str, release)) for release in releases)
    registry = FakeRegistry(
        {"tar": "8.1.0"},
        requirements={"pacote": Requirements(version="22.0.1", ranges={"tar": ("*",)})},
        within={("tar", "*"): within},
    )
    lock: Mapping[str, Mapping[str, object]] = {
        "": {"name": "window"},
        "node_modules/pacote": {"version": "21.5.3", "dependencies": {"tar": "*"}},
        "node_modules/tar": {"version": "7.5.24"},
    }

    verdict = _judge_tar(registry, lock, vulnerable_range=">=7.5.22 <8.0.2")

    # A fixed release is later than the install, 7.5.24, and outside the range.
    assert verdict.passed == all(
        release <= (7, 5, 24) or (7, 5, 22) <= release < (8, 0, 2) for release in releases
    )
