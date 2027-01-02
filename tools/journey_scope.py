"""Choose the journeys that the check of a pull request runs, from the files that it changes.

The journeys step of scripts/check.sh holds the browser queue while it runs, and on 15 December
2026 it ran about 14 minutes in each turn while other checks waited for theirs. With
PACHA_CHECK_KIND=pr, the step therefore runs only the spec files under window/e2e that the
change can reach; every other run, the checks of main included, runs every journey, so the
whole set still gates each merge (D-1119).

A spec file reaches a file of window/ through the import graph of the files that it reads.
Its roots are the spec itself with its folder of screenshot baselines, plus the following:

- A spec that imports e2e/storybook.ts reads the built Storybook: every file of .storybook/
  and each story file that the spec names, or every story file when it names none. A spec names
  a story file by the ID prefix or by the start of one of the file's titles.
- A spec that drives Electron reads the built window: the three entries of electron-vite, its
  settings with the plugins that they import, and the page's public folder.

From each root, the graph follows the relative imports of scripts, style sheets and pages, except
an import of types alone, as _TYPE_ONLY explains. A text file with an English twin also leads to
the twin, as LANGUAGE_FILE explains. The graph follows the route table's import of a screen only
into a screen that the spec opens, as the comment of ROUTE_TABLE explains. A changed file decides
as follows:

1. A file outside window/ reaches no journey.
2. A file that a spec's graph reaches, or a screenshot baseline of the spec, runs that spec.
3. Any other file on the disk under src/, e2e/ or .storybook/, such as a unit test or a file that
   holds only types, reaches no journey.
4. Any other file of window/ runs every journey, since the build, Storybook or Playwright may
   read it, unless it is Markdown, a unit test or one of _READ_BY_OTHER_STEPS. A deleted file
   under src/, e2e/ or .storybook/ falls here, since no graph can read which spec read it.

    python -m tools.journey_scope --base COMMIT --chosen FILE [--window window]
"""

import argparse
import posixpath
import re
import shutil
import subprocess  # nosec B404 # the tool runs git to read which files the change touches.
import sys
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Final, NewType

WindowPath = NewType("WindowPath", str)
"""A path relative to the window's folder, with forward slashes, such as «e2e/smoke.spec.ts»."""

WINDOW: Final = "window"
STORYBOOK_FIXTURE: Final = WindowPath("e2e/storybook.ts")
STORYBOOK_SETTINGS: Final = ".storybook"
# electron-vite builds the main process, the preload script and the page from these entries
# when its configuration names none, as window/electron.vite.config.ts does (D-1050).
ELECTRON_ENTRIES: Final = (
    WindowPath("src/main/index.ts"),
    WindowPath("src/preload/index.ts"),
    WindowPath("src/renderer/index.html"),
)
# The build of the window reads its plugins through these settings, so a change to a plugin, such as
# the one that picks the language of the texts, can change what every Electron journey sees.
ELECTRON_SETTINGS: Final = WindowPath("electron.vite.config.ts")
# The plugin of window/scripts/text-twins.ts answers an import of a text file, such as
# «home/texts.ts», with that file, its English twin «home/texts.en.ts» and this file, which reads
# the language of the page. No import names the last two, yet a fault in either breaks the page in
# both languages, since the page loads all three (ADR-0046).
LANGUAGE_FILE: Final = WindowPath("src/renderer/language.ts")
# The route table imports every screen so that the sidebar can list it, and every application
# frame loads the table, yet a frame renders only the screen that its address or a click opens.
# The walk therefore follows the table's import of a screen, a file that the table imports only
# for the components that its rows name as Screen, only into a screen that the spec opens. A spec
# that drives Electron opens every screen, since a click in the real window's sidebar reaches any
# of them. A story spec opens the screens in the folders of its story files, since a screen's
# stories live in its folder, whether they import the screen or mount it through the table. The
# table's other imports, such as the sidebar's label from a screen's texts.ts, stay ordinary
# imports, since every frame shows them (D-1119).
ROUTE_TABLE: Final = WindowPath("src/renderer/shell/routes.tsx")
SCREENS_FOLDER: Final = "src/renderer/screens/"
# Vite copies the page's public folder into the build without any import.
PAGE_PUBLIC_FOLDER: Final = "src/renderer/public"
# The window files that only the lint, the format, the unit tests, npm audit's filter, the token
# generator, the check of the texts, the installer or a story that no spec opens read. Neither the
# build of the window, nor Playwright, nor a story that a spec opens reads one, so a change to one
# alone runs no journey. Once a spec opens a story that imports one, that spec's walk reaches it
# (D-1119).
_READ_BY_OTHER_STEPS: Final = frozenset(
    {
        "audit-exceptions.json",
        "scripts/check-texts.ts",
        "scripts/contrast.ts",
        "scripts/fast-check-seed.ts",
        "scripts/loose-texts.ts",
        "scripts/text-faults.ts",
        "scripts/text-values.ts",
        "scripts/texts-waiting.json",
        "scripts/tokens.ts",
        "scripts/twin-differences.ts",
        "eslint.config.js",
        ".prettierrc.json",
        ".prettierignore",
        "vitest.config.ts",
        "vitest.setup.ts",
        "vitest.seed.ts",
        "electron-builder.yml",
    }
)
# The walks cover what the build, Storybook and Playwright read in these folders, so a file on the
# disk there that no walk reaches, such as a unit test, runs no journey (D-1119).
_GRAPH_FOLDERS: Final = frozenset({"src", "e2e", STORYBOOK_SETTINGS})

# Playwright's default pattern of test files, which window/playwright.config.ts keeps.
_SPEC_FILE: Final = re.compile(r"\.(?:spec|test)\.[cm]?[jt]sx?$")
_UNIT_TEST: Final = re.compile(r"\.test\.[cm]?[jt]sx?$")
# A story file's meta names its place in the catalogue with a slash, such as
# «title: 'Screens/Cameras'»; an argument named title, such as «title: 'Lotes'», holds none.
_STORY_TITLE: Final = re.compile(r"""\btitle:\s*(['"`])([^'"`\n]*/[^'"`\n]*)\1""")
# The characters that Storybook turns into a dash when it makes a story's ID from its title.
_STORYBOOK_DASHED: Final = re.compile(
    "[" + re.escape(" \u2019\u2013\u2014\u2015\u2032\u00bf'`~!@#$%^&*()_|+-=?;:\",.<>{}[]\\/") + "]"
)
# A spec that opens every story under a start of titles, as e2e/english.ts does, names no story
# by its ID; it gives the start itself, such as «titlePrefix: 'Shell/'».
_TITLE_START: Final = re.compile(r"""\btitlePrefix:\s*(['"`])(?P<start>[^'"`\n]+)\1""")
# A spec that drives Electron imports Playwright's launcher, `_electron`.
_ELECTRON_LAUNCH: Final = re.compile(r"\b_electron\b")
# A row of the route table names its screen's component, as in «Screen: CamerasScreen».
_ROW_SCREEN: Final = re.compile(r"\bScreen:\s*([A-Za-z_$][\w$]*)")
# An import of named values, such as «import { CamerasScreen } from './Cameras.tsx';».
_NAMED_IMPORT: Final = re.compile(r"""\bimport\s*\{(?P<names>[^}]*)\}\s*from\s*['"]""")

# A statement that imports or re-exports only types, such as «import type { Camera } from
# './schema.ts'» or «export type * from './schema.ts'». The build drops such a statement, so no
# journey runs anything of the module that it names. «import { type Camera } from './schema.ts'» is
# no match: window/tsconfig.base.json sets verbatimModuleSyntax, so the compiler keeps that import.
# Storybook still reads the types, for the table of properties that it shows beside a component; no
# journey opens that table, and the check «storybook» builds the catalogue in every run. On 1
# January 2027, a change of types alone took 47 of the 48 spec files, 36 of them for the types
# only, and the arbiter ruled that day that types lead to no journey (D-1114).
_TYPE_ONLY: Final = re.compile(
    r"""\b(?:import|export)\s+type\s+(?:\{[^}]*\}|\*(?:\s+as\s+[\w$]+)?|[\w$]+)\s*from\s*"""
    r"""(['"])[^'"\n]*\1"""
)

_SCRIPT_SUFFIXES: Final = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
# Static and dynamic imports and re-exports, such as «from './Button.tsx'», «import
# './button.css'» and «import('./lazy.ts')», and assets that «new URL(...)» names.
_SCRIPT_IMPORTS: Final = (
    re.compile(r"""(?:\bfrom|\bimport)\s*\(?\s*(['"])(?P<target>\.[^'"\n]*)\1"""),
    re.compile(r"""\bnew\s+URL\(\s*(['"])(?P<target>\.[^'"\n]*)\1\s*,\s*import\.meta\.url"""),
)
_STYLE_IMPORTS: Final = (
    re.compile(r"""@import\s+(?:url\(\s*)?(['"]?)(?P<target>[^'"()\s;]+)\1"""),
    re.compile(r"""\burl\(\s*(['"]?)(?P<target>[^'"()\s]+)\1\s*\)"""),
)
_PAGE_IMPORTS: Final = (re.compile(r"""\b(?:src|href)\s*=\s*(['"])(?P<target>[^'"]+)\1"""),)
# Vite resolves an import without its extension, or of a folder, by trying these in this order.
_EXTENSIONS: Final = (".mjs", ".js", ".mts", ".ts", ".jsx", ".tsx", ".json")
_RESOLVED_SUFFIXES: Final = ("", *_EXTENSIONS, *(f"/index{extension}" for extension in _EXTENSIONS))


class JourneyScopeError(Exception):
    """The window lacks a file that the rule of the choice needs, so every journey must run."""


@dataclass(frozen=True)
class JourneyChoice:
    """Whether the check runs the journeys of one spec file, and why.

    Attributes:
        spec: The spec file, such as «e2e/cameras.spec.ts».
        runs: True when the check runs the spec's journeys.
        reason: The words that the check prints after the spec, for a reviewer.
    """

    spec: WindowPath
    runs: bool
    reason: str

    def line(self) -> str:
        """Give the line that the check prints, such as «run  e2e/smoke.spec.ts: ...»."""
        return f"{'run ' if self.runs else 'skip'} {self.spec}: {self.reason}"


def window_files(changed: Iterable[str]) -> list[WindowPath]:
    """Keep the changed files under window/, relative to that folder, in order.

    Args:
        changed: Paths relative to the repository, with forward slashes, as git prints them.

    Returns:
        Each path that starts with «window/», without that start.
    """
    start = f"{WINDOW}/"
    return [WindowPath(path.removeprefix(start)) for path in changed if path.startswith(start)]


def storybook_id_prefix(title: str) -> str:
    """Give the start of the ID of every story under a title, as Storybook makes it.

    Args:
        title: The title of a story file's meta, such as «Screens/Import a card».

    Returns:
        The title in lower case with each run of dashed characters made one dash, without dashes
        at either end, such as «screens-import-a-card».
    """
    dashed = _STORYBOOK_DASHED.sub("-", title.lower())
    return re.sub("-+", "-", dashed).strip("-")


def screen_folder(path: str) -> str | None:
    """Give the folder of the screen that holds a file, or None outside the screens' folders.

    Args:
        path: A file of the window, such as «src/renderer/screens/cameras/Cameras.tsx».

    Returns:
        The screen's folder, such as «src/renderer/screens/cameras/», or None for a file outside
        SCREENS_FOLDER or right inside it.
    """
    name, slash, _ = path.removeprefix(SCREENS_FOLDER).partition("/")
    return f"{SCREENS_FOLDER}{name}/" if path.startswith(SCREENS_FOLDER) and slash else None


@dataclass(frozen=True)
class OpenedScreens:
    """The screens that a spec can render through the route table, by the folders that hold them.

    Attributes:
        folders: The screens' folders, such as «src/renderer/screens/cameras/».
        every: True when the spec can open every screen, as a spec that drives Electron can.
    """

    folders: frozenset[str] = frozenset()
    every: bool = False

    def opens(self, screen: WindowPath) -> bool:
        """Tell whether the spec can render a screen; one outside the screens' folders counts."""
        folder = screen_folder(screen)
        return self.every or folder is None or folder in self.folders


EVERY_SCREEN: Final = OpenedScreens(every=True)
NO_SCREEN: Final = OpenedScreens()


class ImportGraph:
    """The files of the window that each file imports, each file read from the disk once."""

    def __init__(self, window: Path) -> None:
        """Keep the window's folder; the graph reads each file the first time a walk needs it.

        Args:
            window: The window's folder, which holds src/, e2e/ and .storybook/.
        """
        self._window = window
        self._imports: dict[WindowPath, tuple[WindowPath, ...]] = {}

    def walk(
        self, roots: Iterable[WindowPath], opened: OpenedScreens
    ) -> dict[WindowPath, WindowPath | None]:
        """Give every file that the roots reach, each with the file that imported it.

        Args:
            roots: The files where the walk starts; a root that does not exist is kept.
            opened: The screens into which the walk follows the route table's imports of screens.

        Returns:
            Each reached file mapped to the file that first imported it, or to None for a root.
        """
        importer: dict[WindowPath, WindowPath | None] = dict.fromkeys(roots)
        waiting = deque(importer)
        while waiting:
            path = waiting.popleft()
            for target in self.imports_of(path):
                if target not in importer and self._follows(path, target, opened):
                    importer[target] = path
                    waiting.append(target)
        return importer

    def _follows(self, path: WindowPath, target: WindowPath, opened: OpenedScreens) -> bool:
        if path == ROUTE_TABLE and target in self.screens_of_route_table:
            return opened.opens(target)
        return True

    @cached_property
    def screens_of_route_table(self) -> frozenset[WindowPath]:
        """Give the files that ROUTE_TABLE imports only for the components of its rows' screens.

        A file that the table also imports for another name, or by an import that names nothing,
        such as «import './x.css'», is left out, since every frame that loads the table uses it.
        """
        text = _text(self._window / ROUTE_TABLE)
        screens = set(_ROW_SCREEN.findall(text))
        spans = [
            found.span()
            for found in _NAMED_IMPORT.finditer(text)
            if {name.strip() for name in found["names"].split(",")} - {""} <= screens
        ]
        for_screens: set[WindowPath] = set()
        for_others: set[WindowPath] = set()
        for found, target in self._references(ROUTE_TABLE, text):
            inside = any(start <= found.start() < end for start, end in spans)
            (for_screens if inside else for_others).add(target)
        return frozenset(for_screens - for_others)

    def imports_of(self, path: WindowPath) -> tuple[WindowPath, ...]:
        """Give the window files that one file imports.

        Args:
            path: A file of the window; one that does not exist or is no text imports nothing.

        Returns:
            The files of the window that its relative imports name and that exist, without those
            that it imports for types alone, and for a text file with a twin the two files that
            the plugin adds.
        """
        if path not in self._imports:
            text = _text(self._window / path)
            named = tuple(target for _, target in self._references(path, text))
            self._imports[path] = named + self._added_by_text_twins(path)
        return self._imports[path]

    def _added_by_text_twins(self, path: WindowPath) -> tuple[WindowPath, ...]:
        """Give the files that load with a text file although no import names them."""
        twin = WindowPath(f"{path.removesuffix('.ts')}.en.ts")
        return (twin, LANGUAGE_FILE) if (self._window / twin).is_file() else ()

    def _references(
        self, path: WindowPath, text: str
    ) -> Iterable[tuple[re.Match[str], WindowPath]]:
        """Give each import of a file's text that the build keeps and that names a window file."""
        folder = posixpath.dirname(path)
        # Spaces of the same length keep the place of every other import, which
        # screens_of_route_table compares with places in the whole text.
        text = _TYPE_ONLY.sub(lambda found: " " * len(found[0]), text)
        for pattern in _import_patterns(path):
            for found in pattern.finditer(text):
                target = self._resolve(folder, found["target"])
                if target is not None:
                    yield found, target

    def _resolve(self, folder: str, target: str) -> WindowPath | None:
        """Give the window file that an import names, or None outside the window or the disk."""
        bare = target.split("?", 1)[0].split("#", 1)[0]
        # A path from the root names Vite's public folder or the disk, never a file beside this one.
        if bare.startswith("/"):
            return None
        joined = posixpath.normpath(posixpath.join(folder, bare))
        if joined == ".." or joined.startswith("../"):
            return None
        for suffix in _RESOLVED_SUFFIXES:
            if (self._window / f"{joined}{suffix}").is_file():
                return WindowPath(f"{joined}{suffix}")
        return None


def _import_patterns(path: str) -> tuple[re.Pattern[str], ...]:
    if path.endswith(_SCRIPT_SUFFIXES):
        return _SCRIPT_IMPORTS
    if path.endswith(".css"):
        return _STYLE_IMPORTS
    if path.endswith(".html"):
        return _PAGE_IMPORTS
    return ()


@dataclass(frozen=True)
class _Window:
    """The files of the window that the choice reads, found once per run."""

    folder: Path
    specs: tuple[WindowPath, ...]
    # Each story file with its titles; an empty set when it has none.
    stories: Mapping[WindowPath, frozenset[str]]
    storybook_settings: tuple[WindowPath, ...]
    page_public_files: tuple[WindowPath, ...]

    @classmethod
    def read(cls, folder: Path) -> "_Window":
        """Find the spec files, the story files and the files that no import names."""
        return cls(
            folder=folder,
            specs=_files_under(folder, "e2e", lambda name: bool(_SPEC_FILE.search(name))),
            stories={
                story: frozenset(found[2] for found in _STORY_TITLE.finditer(_text(folder / story)))
                for story in _files_under(folder, "src", lambda name: name.endswith(".stories.tsx"))
            },
            storybook_settings=_files_under(folder, STORYBOOK_SETTINGS, lambda _: True),
            page_public_files=_files_under(folder, PAGE_PUBLIC_FOLDER, lambda _: True),
        )

    def walk_of(self, spec: WindowPath, graph: ImportGraph) -> dict[WindowPath, WindowPath | None]:
        """Give every file that one spec reads, each with the file that imported it."""
        roots, opened = [spec], NO_SCREEN
        if STORYBOOK_FIXTURE in graph.walk([spec], NO_SCREEN):
            stories = self._stories_named_by(spec)
            roots += [*self.storybook_settings, *stories]
            opened = OpenedScreens(frozenset(filter(None, map(screen_folder, stories))))
        if _ELECTRON_LAUNCH.search(_text(self.folder / spec)):
            missing = [entry for entry in ELECTRON_ENTRIES if not (self.folder / entry).is_file()]
            if missing:
                msg = f"the window lacks electron-vite's entry {missing[0]}"
                raise JourneyScopeError(msg)
            roots += [*ELECTRON_ENTRIES, ELECTRON_SETTINGS, *self.page_public_files]
            opened = EVERY_SCREEN
        return graph.walk(roots, opened)

    def _stories_named_by(self, spec: WindowPath) -> list[WindowPath]:
        """Give the story files that the spec names, or every story file when it names none.

        A story file without a title of its own may hold any story, so every story spec reads it.
        An ID prefix counts when a dash pair or the end of a quoted text follows it, as in
        «'screens-cameras--list'» or «const STORY = 'screens-foundorganisation'». A start of
        titles, as in «titlePrefix: 'Shell/'», names each title that starts with it.
        """
        text = _text(self.folder / spec)
        starts = tuple(found["start"] for found in _TITLE_START.finditer(text))
        named = [
            story
            for story, titles in self.stories.items()
            if not titles
            or any(
                title.startswith(starts)
                or re.search(rf"{re.escape(storybook_id_prefix(title))}(?:--|['\"`])", text)
                for title in titles
            )
        ]
        if not any(self.stories[story] for story in named):
            return list(self.stories)
        return named


def _files_under(folder: Path, part: str, keeps: Callable[[str], bool]) -> tuple[WindowPath, ...]:
    """Give the files under one folder of the window whose names pass the test, in order."""
    return tuple(
        sorted(
            WindowPath(path.relative_to(folder).as_posix())
            for path in (folder / part).rglob("*")
            if path.is_file() and keeps(path.name)
        )
    )


def _text(file: Path) -> str:
    return file.read_text(encoding="utf-8", errors="replace") if file.is_file() else ""


def _reads_every_journey(window: Path, path: WindowPath) -> bool:
    """Tell whether a changed file that no spec's graph reaches runs every journey."""
    if path.endswith(".md") or path in _READ_BY_OTHER_STEPS or _UNIT_TEST.search(path):
        return False
    # A walk reads only the files on the disk, so it never reaches a deleted file, even one that
    # a spec read before the change, such as a story file that Storybook found by its name.
    return path.split("/", 1)[0] not in _GRAPH_FOLDERS or not (window / path).exists()


def _snapshot_owner(path: WindowPath, specs: Iterable[WindowPath]) -> WindowPath | None:
    """Give the spec whose folder of screenshot baselines holds the file, as Playwright names it."""
    return next((spec for spec in specs if path.startswith(f"{spec}-snapshots/")), None)


def _chain(importer: Mapping[WindowPath, WindowPath | None], path: WindowPath) -> str:
    """Give the imports from a root down to one file, such as «a.tsx -> b.tsx -> c.css»."""
    links = [path]
    while (parent := importer[links[-1]]) is not None:
        links.append(parent)
    return " -> ".join(reversed(links))


def walks_of_specs(window: Path) -> dict[WindowPath, dict[WindowPath, WindowPath | None]]:
    """Give each spec file of the window with every file that it reads.

    Args:
        window: The window's folder.

    Returns:
        Each spec file under e2e/, in the order of their paths, with each file that its walk
        reaches mapped to the file that first imported it, or to None for a root.

    Raises:
        JourneyScopeError: A spec drives Electron and an entry of the window's build is missing.
    """
    files = _Window.read(window)
    graph = ImportGraph(window)
    return {spec: files.walk_of(spec, graph) for spec in files.specs}


def choose_journeys(window: Path, changed: Sequence[WindowPath]) -> list[JourneyChoice]:
    """Choose which spec files of the window the check of a change runs, each with its reason.

    Args:
        window: The window's folder.
        changed: The changed files of the window, relative to its folder, deleted ones included.

    Returns:
        One choice per spec file under e2e/, in the order of their paths.

    Raises:
        JourneyScopeError: A spec drives Electron and an entry of the window's build is missing.
    """
    walks = walks_of_specs(window)
    specs = tuple(walks)
    unreached = [
        path
        for path in changed
        if not any(path in walk for walk in walks.values()) and _snapshot_owner(path, specs) is None
    ]
    every = next((path for path in unreached if _reads_every_journey(window, path)), None)
    if every is not None:
        act = "edits" if (window / every).exists() else "deletes"
        reason = f"the change {act} {every}, which no import graph covers, so every journey runs"
        return [JourneyChoice(spec, runs=True, reason=reason) for spec in specs]
    return [_choice(spec, walks[spec], changed, specs) for spec in specs]


def _choice(
    spec: WindowPath,
    importer: Mapping[WindowPath, WindowPath | None],
    changed: Sequence[WindowPath],
    specs: Sequence[WindowPath],
) -> JourneyChoice:
    """Choose one spec from the files that its walk reached and from its screenshot baselines."""
    reached = [path for path in changed if path in importer]
    if reached:
        others = f", and {len(reached) - 1} more changed files" if len(reached) > 1 else ""
        return JourneyChoice(
            spec, runs=True, reason=f"it reads {_chain(importer, reached[0])}{others}"
        )
    baselines = [path for path in changed if _snapshot_owner(path, specs) == spec]
    if baselines:
        return JourneyChoice(
            spec, runs=True, reason=f"the change edits its baseline {baselines[0]}"
        )
    return JourneyChoice(spec, runs=False, reason="it reaches none of the changed files")


def _git_lines(arguments: Sequence[str]) -> list[str]:
    """Give the paths that one git command prints, each ended by a NUL byte."""
    git = shutil.which("git")
    if git is None:
        msg = "git is not on the PATH"
        raise JourneyScopeError(msg)
    result = subprocess.run(  # noqa: S603 -- git's own command with fixed words, and no shell.
        [git, *arguments],  # nosec B603 # git's own command with fixed words, and no shell.
        capture_output=True,
        check=True,
    )
    return [path for path in result.stdout.decode().split("\0") if path]


def changed_since(base: str) -> list[str]:
    """Give every file that differs on disk from the base, deleted, untracked and renamed ones too.

    Args:
        base: The commit where the branch left main, as scripts/lib/base.sh gives it.

    Returns:
        The paths relative to the repository; a renamed file counts under both names.

    Raises:
        CalledProcessError: git fails, such as on an unknown commit.
        JourneyScopeError: git is not on the PATH.
    """
    tracked = _git_lines(["diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", base, "--"])
    untracked = _git_lines(["ls-files", "-z", "--others", "--exclude-standard"])
    return sorted({*tracked, *untracked})


def main(argv: Sequence[str] | None = None) -> int:
    """Print the choice of each spec file and write the chosen ones into a file, one per line.

    Args:
        argv: The command's arguments; None reads them from the command line.

    Returns:
        0 once the file holds the choice, and 1 when every journey must run because git or the
        window failed the choice.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.journey_scope", description=__doc__)
    parser.add_argument("--base", required=True, help="the commit where the branch left main")
    parser.add_argument("--chosen", required=True, type=Path, help="the file of chosen specs")
    parser.add_argument("--window", default=WINDOW, type=Path, help="the window's folder")
    arguments = parser.parse_args(argv)
    try:
        changed = window_files(changed_since(arguments.base))
        choices = choose_journeys(arguments.window, changed)
    except (subprocess.CalledProcessError, JourneyScopeError, OSError) as error:
        sys.stderr.write(f"journeys: the choice failed ({error})\n")
        return 1
    sys.stdout.write(
        f"journeys: {len(changed)} files of window/ changed since {arguments.base}; "
        "each path below is relative to window/\n"
    )
    for choice in choices:
        sys.stdout.write(f"{choice.line()}\n")
    arguments.chosen.write_text(
        "".join(f"{choice.spec}\n" for choice in choices if choice.runs), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
