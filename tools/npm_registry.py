"""Ask the npm registry about the releases of a package, for the filter of npm audit.

The filter of ``tools/npm_audit_exceptions.py`` lets an advisory of the window's tools pass
only while no fixed release exists. It asks the registry three questions: a package's
latest release, the ranges that this release declares for the packages it requires, and
the releases that such a range admits. ``npm view`` answers each from the window's folder,
with the window's npm settings.
"""

import shutil
import subprocess  # nosec B404 # the registry runs npm view to describe a package's releases.
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Protocol

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

_NPM_TIMEOUT_SECONDS: Final = 120


class DeclaredRanges(BaseModel):
    """The ranges that a package's manifest declares for the packages it requires.

    Attributes:
        dependencies: The range of each dependency, such as ``{"tar": "^7.4.3"}``.
        optional_dependencies: The range of each optional dependency.
        peer_dependencies: The range of each peer dependency, which the requiring package
            expects beside itself.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    dependencies: dict[str, str] = Field(default_factory=dict)
    optional_dependencies: dict[str, str] = Field(
        default_factory=dict, alias="optionalDependencies"
    )
    peer_dependencies: dict[str, str] = Field(default_factory=dict, alias="peerDependencies")

    def ranges_for(self, package: str) -> tuple[str, ...]:
        """List every range that the manifest declares for one package.

        Args:
            package: The required package, such as ``tar``.

        Returns:
            One range per kind of requirement that names the package, none when no kind does.
        """
        kinds = (self.dependencies, self.optional_dependencies, self.peer_dependencies)
        return tuple(ranges[package] for ranges in kinds if package in ranges)


class _ViewedRelease(DeclaredRanges):
    version: str


# npm view prints the bare version when a release requires no package, and a bare version
# when a range admits only one release.
_VIEWED_RELEASE: Final = TypeAdapter[_ViewedRelease | str](_ViewedRelease | str)
_RELEASES: Final = TypeAdapter[tuple[str, ...] | str](tuple[str, ...] | str)


@dataclass(frozen=True, slots=True)
class Requirements:
    """What a package's latest release requires, as the registry describes it.

    Attributes:
        version: The latest release, such as ``22.0.1``.
        ranges: Each range that the release declares for a package it requires, among its
            dependencies, optional dependencies and peer dependencies, such as ``("^7.4.3",)``
            for tar.
    """

    version: str
    ranges: Mapping[str, tuple[str, ...]]


class RegistryError(Exception):
    """The registry did not name a release, or did not describe one."""


class Registry(Protocol):
    """The npm registry, which describes the releases of each package (C12 of D-1066)."""

    def latest_release(self, package: str) -> str:
        """Name the version that the package's «latest» tag points to.

        Args:
            package: The npm package, such as ``picomatch``.

        Returns:
            The version, such as ``4.0.7``.

        Raises:
            RegistryError: The registry did not answer with a version.
        """

    def latest_requirements(self, package: str) -> Requirements:
        """Describe what the release under the package's «latest» tag requires.

        Args:
            package: The npm package, such as ``pacote``.

        Returns:
            The release and the ranges that it declares.

        Raises:
            RegistryError: The registry did not describe the release.
        """

    def releases_within(self, package: str, version_range: str) -> tuple[str, ...]:
        """List the releases of a package that a declared range admits, as npm reads it.

        Args:
            package: The npm package, such as ``tar``.
            version_range: The range, such as ``^7.4.3``.

        Returns:
            The releases, such as ``7.4.3`` to ``7.5.24``.

        Raises:
            RegistryError: The registry named no release.
        """


@dataclass(frozen=True, slots=True)
class NpmRegistry:
    """The registry as ``npm view`` reads it from the window's folder, with its settings.

    Attributes:
        folder: The window's folder, which holds its package.json.
    """

    folder: Path

    def latest_release(self, package: str) -> str:
        """Name the version that the package's «latest» tag points to.

        Args:
            package: The npm package, such as ``picomatch``.

        Returns:
            The version, such as ``4.0.7``.

        Raises:
            RegistryError: npm is missing, fails or prints no version.
        """
        return self._view(package, "version")

    def latest_requirements(self, package: str) -> Requirements:
        """Describe what the release under the package's «latest» tag requires.

        Args:
            package: The npm package, such as ``pacote``.

        Returns:
            The release and the ranges that it declares.

        Raises:
            RegistryError: npm is missing, fails or prints no release that it can read.
        """
        fields = ("version", "dependencies", "optionalDependencies", "peerDependencies")
        text = self._view(package, *fields, "--json")
        try:
            viewed = _VIEWED_RELEASE.validate_json(text)
        except ValidationError as error:
            msg = f"npm view {package} described no release: {error}"
            raise RegistryError(msg) from error
        if isinstance(viewed, str):
            return Requirements(version=viewed, ranges={})
        required = {*viewed.dependencies, *viewed.optional_dependencies, *viewed.peer_dependencies}
        ranges = {name: viewed.ranges_for(name) for name in required}
        return Requirements(version=viewed.version, ranges=ranges)

    def releases_within(self, package: str, version_range: str) -> tuple[str, ...]:
        """List the releases of a package that a declared range admits, as npm reads it.

        Args:
            package: The npm package, such as ``tar``.
            version_range: The range, such as ``^7.4.3``.

        Returns:
            The releases, such as ``7.4.3`` to ``7.5.24``.

        Raises:
            RegistryError: npm is missing, fails, finds no release or prints none that it
                can read.
        """
        text = self._view(f"{package}@{version_range}", "version", "--json")
        try:
            releases = _RELEASES.validate_json(text)
        except ValidationError as error:
            msg = f"npm view {package}@{version_range} listed no release: {error}"
            raise RegistryError(msg) from error
        return (releases,) if isinstance(releases, str) else releases

    def _view(self, subject: str, *fields: str) -> str:
        npm = shutil.which("npm")
        if npm is None:
            msg = "npm is not on the PATH"
            raise RegistryError(msg)
        try:
            result = subprocess.run(  # noqa: S603 -- the command is npm's own, with no shell.
                [npm, "view", subject, *fields],  # nosec B603 # npm's own command, no shell.
                cwd=self.folder,
                capture_output=True,
                text=True,
                check=False,
                timeout=_NPM_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as error:
            msg = f"npm view {subject} gave no answer within {_NPM_TIMEOUT_SECONDS} s"
            raise RegistryError(msg) from error
        answer = result.stdout.strip()
        if result.returncode != 0 or not answer:
            msg = f"npm view {subject} named no release: {result.stderr.strip()}"
            raise RegistryError(msg)
        return answer


@dataclass(frozen=True, slots=True)
class RememberingRegistry:
    """A registry that asks another one each question once and gives its answer again.

    Every advisory of one package asks the same questions about the packages that require
    it, such as eighteen advisories of tar about the same three requirers, and npm takes
    about a second per answer. A failure is kept too, so an offline registry costs one wait
    per question instead of one per advisory.

    Attributes:
        registry: The registry that answers each question the first time.
    """

    registry: Registry
    _latest: dict[str, str | RegistryError] = field(default_factory=dict, init=False, repr=False)
    _requirements: dict[str, Requirements | RegistryError] = field(
        default_factory=dict, init=False, repr=False
    )
    _releases: dict[tuple[str, str], tuple[str, ...] | RegistryError] = field(
        default_factory=dict, init=False, repr=False
    )

    def latest_release(self, package: str) -> str:
        """Name the version that the package's «latest» tag points to.

        Args:
            package: The npm package, such as ``picomatch``.

        Returns:
            The version, such as ``4.0.7``.

        Raises:
            RegistryError: The registry did not answer with a version, now or before.
        """
        return _remember(self._latest, package, lambda: self.registry.latest_release(package))

    def latest_requirements(self, package: str) -> Requirements:
        """Describe what the release under the package's «latest» tag requires.

        Args:
            package: The npm package, such as ``pacote``.

        Returns:
            The release and the ranges that it declares.

        Raises:
            RegistryError: The registry did not describe the release, now or before.
        """
        return _remember(
            self._requirements, package, lambda: self.registry.latest_requirements(package)
        )

    def releases_within(self, package: str, version_range: str) -> tuple[str, ...]:
        """List the releases of a package that a declared range admits, as npm reads it.

        Args:
            package: The npm package, such as ``tar``.
            version_range: The range, such as ``^7.4.3``.

        Returns:
            The releases, such as ``7.4.3`` to ``7.5.24``.

        Raises:
            RegistryError: The registry named no release, now or before.
        """
        return _remember(
            self._releases,
            (package, version_range),
            lambda: self.registry.releases_within(package, version_range),
        )


def _remember[Key, Answer](
    answers: dict[Key, Answer | RegistryError], question: Key, ask: Callable[[], Answer]
) -> Answer:
    if question not in answers:
        try:
            answers[question] = ask()
        except RegistryError as error:
            answers[question] = error
    answer = answers[question]
    if isinstance(answer, RegistryError):
        raise RegistryError(str(answer)) from answer
    return answer
