"""Tests of the choice of the journeys that the check of a pull request runs (D-1119).

Each test arranges an invented window in its own folder: three story specs, one spec that drives
Electron, the stories and screens that they read, a route table that imports every screen, and
the files of the build and the runner. It then asks which spec files a change of some files
runs. The last tests read the repository's own window, so the rule stays true of its code.
"""

import re
from collections.abc import Mapping
from pathlib import Path

import pytest

from tools.journey_scope import (
    ImportGraph,
    JourneyScopeError,
    WindowPath,
    choose_journeys,
    storybook_id_prefix,
    walks_of_specs,
    window_files,
)

REPOSITORY_WINDOW = Path(__file__).resolve().parents[3] / "window"
STORY_SPECS = frozenset({"e2e/cameras.spec.ts", "e2e/surveys.spec.ts", "e2e/faults.spec.ts"})
EVERY_SPEC = STORY_SPECS | {"e2e/smoke.spec.ts"}
# The specs that load the route table: the story specs whose stories mount it, and smoke.
TABLE_SPECS = frozenset({"e2e/cameras.spec.ts", "e2e/surveys.spec.ts", "e2e/smoke.spec.ts"})
# The specs of the repository's window that drive Electron, and so open every screen.
REPOSITORY_ELECTRON_SPECS = frozenset(
    {
        "e2e/core-journey.spec.ts",
        "e2e/installed-app.spec.ts",
        "e2e/interrupted-work.spec.ts",
        "e2e/main-journey.spec.ts",
        "e2e/relay.spec.ts",
        "e2e/signed-in-person.spec.ts",
        "e2e/smoke.spec.ts",
    }
)
# The invented window. Each text holds only the imports and names that the choice reads.
WINDOW_FILES: Mapping[str, str] = {
    "package.json": "{}\n",
    "README.md": "# The window\n",
    "vitest.config.ts": "export default {};\n",
    "scripts/generate-tokens.ts": "export {};\n",
    "scripts/tokens.test.ts": "export {};\n",
    "scripts/text-twins.ts": "export {};\n",
    "electron.vite.config.ts": "import { textTwins } from './scripts/text-twins.ts';\n",
    "design/tokens.json": "{}\n",
    ".storybook/preview.tsx": "import '../src/renderer/styles/base.css';\n",
    "src/renderer/styles/base.css": (
        "@import './tokens.css';\nbody { background: url('../assets/leaf.svg#shape'); }\n"
    ),
    "src/renderer/styles/tokens.css": ":root {}\n",
    "src/renderer/assets/leaf.svg": "<svg/>\n",
    "src/renderer/assets/mark.png": "png\n",
    "src/renderer/public/icon.png": "png\n",
    "src/renderer/env.d.ts": "export {};\n",
    "src/renderer/components/Button.tsx": "import { Icon } from './icons.tsx';\n",
    "src/renderer/components/icons.tsx": "import { Button } from './Button.tsx';\n",
    "src/renderer/components/widgets/index.ts": "export {};\n",
    "src/renderer/screens/cameras/Cameras.tsx": (
        "import { Button } from '../../components/Button.tsx';\n"
        "import { Widget } from '../../components/widgets';\n"
    ),
    "src/renderer/screens/cameras/Cameras.test.tsx": "import './Cameras.tsx';\n",
    "src/renderer/screens/cameras/Cameras.stories.tsx": (
        "import {\n  CamerasScreen,\n} from './Cameras.tsx';\n"
        "import { ROUTES } from '../../shell/routes.tsx';\n"
        "export default { title: 'Screens/Cameras', args: { title: 'Lotes' } };\n"
    ),
    "src/renderer/screens/cameras/Faults.tsx": "export {};\n",
    "src/renderer/screens/cameras/Faults.stories.tsx": (
        "import './Faults.tsx';\nexport default { title: 'Screens/Cameras faults' };\n"
    ),
    "src/renderer/screens/surveys/Surveys.tsx": (
        "import { Button } from '../../components/Button';\n"
    ),
    "src/renderer/screens/surveys/Surveys.stories.tsx": (
        "import { ROUTES } from '../../shell/routes.tsx';\n"
        "export default { title: 'Screens/Surveys' };\n"
    ),
    "src/renderer/screens/cameras/texts.ts": "export const ROUTE_LABEL = 'Cámaras';\n",
    "src/renderer/screens/Home.tsx": "export {};\n",
    "src/renderer/shell/Welcome.tsx": "export {};\n",
    "src/renderer/shell/navigation.ts": "export {};\n",
    "src/renderer/shell/routes.tsx": (
        "import { screenId } from './navigation.ts';\n"
        "import { CamerasScreen } from '../screens/cameras/Cameras.tsx';\n"
        "import {\n  SurveysScreen,\n} from '../screens/surveys/Surveys.tsx';\n"
        "import { HomeScreen } from '../screens/Home.tsx';\n"
        "import { WelcomeScreen } from './Welcome.tsx';\n"
        "import { ROUTE_LABEL } from '../screens/cameras/texts.ts';\n"
        "export const ROUTES = [\n"
        "  { id: screenId('camaras'), label: ROUTE_LABEL, Screen: CamerasScreen },\n"
        "  { id: screenId('campanas'), label: 'Campañas', Screen: SurveysScreen },\n"
        "  { id: screenId('inicio'), label: 'Inicio', Screen: HomeScreen },\n"
        "  { id: screenId('bienvenida'), label: 'Bienvenida', Screen: WelcomeScreen },\n"
        "];\n"
    ),
    "src/renderer/index.html": '<script type="module" src="./main.tsx"></script>\n',
    "src/renderer/main.tsx": "import './App.tsx';\n",
    "src/renderer/App.tsx": (
        "import './shell/routes.tsx';\nconst founding = import('./Founding.tsx');\n"
    ),
    "src/renderer/Founding.tsx": "const art = new URL('./assets/art.webp', import.meta.url);\n",
    "src/renderer/assets/art.webp": "webp\n",
    "src/main/index.ts": (
        "import tokens from '../../design/tokens.json';\n"
        "import markFile from '../renderer/assets/mark.png?asset';\n"
    ),
    "src/preload/index.ts": "export {};\n",
    "src/shared/bridge.ts": "export {};\n",
    "e2e/storybook.ts": "export const openStory = 1;\n",
    "e2e/cameras.spec.ts": (
        "import { openStory } from './storybook.ts';\nconst STORY = 'screens-cameras--';\n"
    ),
    "e2e/cameras.spec.ts-snapshots/list-1440.png": "png\n",
    "e2e/cameras.spec.ts-notes.txt": "The baselines of the list.\n",
    "e2e/faults.spec.ts": (
        "import { openStory } from './storybook.ts';\nconst ID = 'screens-cameras-faults--list';\n"
    ),
    "e2e/surveys.spec.ts": (
        "import { openStory } from './storybook.ts';\nconst STORY = 'screens-surveys';\n"
    ),
    "e2e/smoke.spec.ts": (
        "import { _electron as electron } from '@playwright/test';\n"
        "import type { PachaBridge } from '../src/shared/bridge.ts';\n"
    ),
}


def _window(folder: Path, changes: Mapping[str, str | None] | None = None) -> Path:
    """Write the invented window into the test's folder, each change applied; None deletes."""
    window = folder / "window"
    for name, text in (dict(WINDOW_FILES) | dict(changes or {})).items():
        if text is not None:
            (window / name).parent.mkdir(parents=True, exist_ok=True)
            (window / name).write_text(text, encoding="utf-8")
    return window


def _running(window: Path, *changed: str) -> set[str]:
    return {
        choice.spec
        for choice in choose_journeys(window, [WindowPath(path) for path in changed])
        if choice.runs
    }


def _holds_only_types(path: Path) -> bool:
    """Tell whether a file of the window is a script of types alone, which the build drops.

    In Prettier's format a statement starts at the margin with a word, and its other lines start
    with a space or a bracket, as a comment's lines start with a space or a slash. Each line that
    a word opens at the margin is therefore a statement.
    """
    if path.suffix not in {".ts", ".tsx"}:
        return False
    statements = re.findall(r"^\w.*", path.read_text(encoding="utf-8"), re.MULTILINE)
    return all(re.match(r"(?:(?:export )?(?:type|interface)|import type) ", s) for s in statements)


@pytest.mark.parametrize(
    ("changed", "running"),
    [
        pytest.param(
            "src/renderer/screens/cameras/Cameras.tsx",
            {"e2e/cameras.spec.ts", "e2e/smoke.spec.ts"},
            id="screen-that-its-story-imports",
        ),
        pytest.param(
            "src/renderer/screens/surveys/Surveys.tsx",
            {"e2e/surveys.spec.ts", "e2e/smoke.spec.ts"},
            id="screen-that-its-story-mounts-through-the-route-table",
        ),
        pytest.param("src/renderer/screens/cameras/Faults.tsx", {"e2e/faults.spec.ts"}),
        pytest.param(
            "src/renderer/components/Button.tsx",
            TABLE_SPECS,
            id="shared-component-and-an-import-without-its-extension",
        ),
        pytest.param(
            "src/renderer/components/widgets/index.ts", {"e2e/cameras.spec.ts", "e2e/smoke.spec.ts"}
        ),
        pytest.param("src/renderer/shell/routes.tsx", TABLE_SPECS),
        pytest.param("src/renderer/shell/navigation.ts", TABLE_SPECS),
        pytest.param(
            "src/renderer/screens/cameras/texts.ts", TABLE_SPECS, id="route-table-s-import-of-data"
        ),
        pytest.param(
            "src/renderer/screens/Home.tsx",
            TABLE_SPECS,
            id="route-table-screen-in-no-screen-folder",
        ),
        pytest.param(
            "src/renderer/shell/Welcome.tsx", TABLE_SPECS, id="route-table-screen-outside-screens"
        ),
        pytest.param("src/renderer/styles/tokens.css", STORY_SPECS, id="style-sheet-import"),
        pytest.param("src/renderer/assets/leaf.svg", STORY_SPECS, id="style-sheet-url"),
        pytest.param(".storybook/preview.tsx", STORY_SPECS),
        pytest.param("e2e/storybook.ts", STORY_SPECS),
        pytest.param("e2e/surveys.spec.ts", {"e2e/surveys.spec.ts"}),
        pytest.param("e2e/cameras.spec.ts-snapshots/list-1440.png", {"e2e/cameras.spec.ts"}),
        pytest.param(
            "e2e/cameras.spec.ts-snapshots/gone-1440.png",
            {"e2e/cameras.spec.ts"},
            id="deleted-baseline",
        ),
        pytest.param("src/shared/bridge.ts", set(), id="imported-for-its-types-alone"),
        pytest.param("src/renderer/index.html", {"e2e/smoke.spec.ts"}),
        pytest.param("src/renderer/Founding.tsx", {"e2e/smoke.spec.ts"}, id="dynamic-import"),
        pytest.param("src/renderer/assets/mark.png", {"e2e/smoke.spec.ts"}, id="asset-query"),
        pytest.param("src/renderer/assets/art.webp", {"e2e/smoke.spec.ts"}, id="asset-url"),
        pytest.param("src/renderer/public/icon.png", {"e2e/smoke.spec.ts"}),
        pytest.param("design/tokens.json", {"e2e/smoke.spec.ts"}, id="imported-outside-src"),
        pytest.param("src/renderer/screens/cameras/Cameras.test.tsx", set(), id="unit-test"),
        pytest.param("src/renderer/env.d.ts", set(), id="no-import-under-src"),
        pytest.param("e2e/cameras.spec.ts-notes.txt", set(), id="beside-a-baseline-folder"),
        pytest.param("README.md", set()),
        pytest.param("vitest.config.ts", set(), id="read-by-another-step"),
        pytest.param("scripts/tokens.test.ts", set(), id="unit-test-outside-src"),
        pytest.param("scripts/tokens.ts", set(), id="read-by-a-story-that-no-spec-opens"),
        pytest.param("src/renderer/screens/cameras/Gone.test.tsx", set(), id="deleted-unit-test"),
        pytest.param("electron.vite.config.ts", {"e2e/smoke.spec.ts"}, id="settings-of-the-build"),
        pytest.param("scripts/text-twins.ts", {"e2e/smoke.spec.ts"}, id="plugin-of-the-build"),
        pytest.param("package.json", EVERY_SPEC),
        pytest.param("scripts/generate-tokens.ts", EVERY_SPEC, id="no-import-outside-src"),
        pytest.param("tsconfig.web.json", EVERY_SPEC, id="deleted-file-outside-src"),
        pytest.param("src/renderer/Gone.tsx", EVERY_SPEC, id="deleted-file-under-src"),
    ],
)
def test_a_change_runs_the_specs_whose_walk_reaches_it(
    tmp_path: Path, changed: str, running: set[str]
) -> None:
    window = _window(tmp_path)

    assert _running(window, changed) == running


@pytest.mark.parametrize(
    "statement",
    [
        pytest.param("import type { Person, Role } from './person.ts';", id="named"),
        pytest.param("import type {\n  Person,\n  Role,\n} from './person.ts';", id="many-lines"),
        pytest.param("import type Person from './person.ts';", id="default"),
        pytest.param("import type * as people from './person.ts';", id="namespace"),
        pytest.param('export type { Person } from "./person.ts";', id="named-re-export"),
        pytest.param("export type * from './person.ts';", id="re-export-of-all"),
    ],
)
def test_an_import_of_types_alone_leads_to_no_journey(tmp_path: Path, statement: str) -> None:
    window = _window(
        tmp_path,
        {"src/preload/person.ts": "export {};\n", "src/preload/index.ts": f"{statement}\n"},
    )

    assert _running(window, "src/preload/person.ts") == set()


@pytest.mark.parametrize(
    "statement",
    [
        pytest.param("import { type Person } from './person.ts';", id="type-among-the-names"),
        pytest.param("export { type Person } from './person.ts';", id="re-export-of-a-name"),
        pytest.param("import type from './person.ts';", id="a-value-named-type"),
        pytest.param(
            "import type { Role } from './role.ts';\nimport { person } from './person.ts';",
            id="after-an-import-of-types",
        ),
    ],
)
def test_an_import_that_the_build_keeps_still_leads_to_its_journeys(
    tmp_path: Path, statement: str
) -> None:
    window = _window(
        tmp_path,
        {"src/preload/person.ts": "export {};\n", "src/preload/index.ts": f"{statement}\n"},
    )

    assert _running(window, "src/preload/person.ts") == {"e2e/smoke.spec.ts"}


def test_an_import_of_types_moves_no_screen_of_the_route_table(tmp_path: Path) -> None:
    # The tool tells the table's screens by the place of their imports in the text, so an import of
    # types above them must leave those places as they are.
    table = (
        "import type { ScreenId } from './navigation.ts';\n"
        + (WINDOW_FILES["src/renderer/shell/routes.tsx"])
    )
    window = _window(tmp_path, {"src/renderer/shell/routes.tsx": table})

    running = _running(window, "src/renderer/screens/surveys/Surveys.tsx")

    assert running == {"e2e/surveys.spec.ts", "e2e/smoke.spec.ts"}


def test_a_change_of_several_files_runs_every_spec_that_reaches_one(tmp_path: Path) -> None:
    window = _window(tmp_path)

    running = _running(
        window,
        "src/renderer/screens/cameras/Faults.tsx",
        "src/renderer/screens/surveys/Surveys.tsx",
    )

    assert running == {"e2e/faults.spec.ts", "e2e/surveys.spec.ts", "e2e/smoke.spec.ts"}


@pytest.mark.parametrize(
    "changed", ["src/renderer/screens/surveys/act-texts.en.ts", "src/renderer/language.ts"]
)
def test_a_twin_and_the_language_of_the_page_run_the_specs_of_the_spanish_texts(
    tmp_path: Path, changed: str
) -> None:
    window = _window(
        tmp_path,
        {
            "src/renderer/language.ts": "export {};\n",
            "src/renderer/screens/surveys/Surveys.tsx": "import { ACTS } from './act-texts.ts';\n",
            "src/renderer/screens/surveys/act-texts.ts": "export {};\n",
            "src/renderer/screens/surveys/act-texts.en.ts": "export {};\n",
        },
    )

    running = _running(window, changed)

    assert running == {"e2e/surveys.spec.ts", "e2e/smoke.spec.ts"}


def test_a_story_spec_that_names_no_story_reads_every_story(tmp_path: Path) -> None:
    window = _window(
        tmp_path, {"e2e/route.spec.ts": "import { openStory } from './storybook.ts';\n"}
    )

    running = _running(window, "src/renderer/screens/cameras/Cameras.tsx")

    assert running == {"e2e/cameras.spec.ts", "e2e/route.spec.ts", "e2e/smoke.spec.ts"}


@pytest.mark.parametrize(
    ("changed", "opened"),
    [
        pytest.param("src/renderer/screens/cameras/Cameras.tsx", True, id="the-start-itself"),
        pytest.param("src/renderer/screens/cameras/Faults.tsx", True, id="a-longer-title"),
        pytest.param("src/renderer/screens/surveys/Surveys.tsx", False, id="another-title"),
        pytest.param("src/renderer/screens/old/Old.tsx", False, id="the-start-in-the-middle"),
    ],
)
def test_a_story_spec_that_gives_a_start_of_titles_reads_the_stories_under_it(
    tmp_path: Path, changed: str, *, opened: bool
) -> None:
    spec = (
        "import { testStoriesInEnglish } from './english.ts';\n"
        "testStoriesInEnglish({ titlePrefix: 'Screens/Cameras' });\n"
    )
    window = _window(
        tmp_path,
        {
            "e2e/english.ts": "import './storybook.ts';\n",
            "e2e/english.spec.ts": spec,
            "src/renderer/screens/old/Old.tsx": "export {};\n",
            "src/renderer/screens/old/Old.stories.tsx": (
                "import './Old.tsx';\nexport default { title: 'Old/Screens/Cameras' };\n"
            ),
        },
    )

    running = _running(window, changed)

    assert ("e2e/english.spec.ts" in running) is opened


@pytest.mark.parametrize(
    "meta",
    [
        pytest.param("{}", id="no-title"),
        pytest.param("{ args: { title: 'Lotes' } }", id="an-argument-named-title"),
    ],
)
def test_a_story_file_without_a_title_of_its_own_is_read_by_every_story_spec(
    tmp_path: Path, meta: str
) -> None:
    window = _window(
        tmp_path,
        {
            "src/renderer/screens/Loose.tsx": "export {};\n",
            "src/renderer/screens/Loose.stories.tsx": (
                f"import './Loose.tsx';\nexport default {meta};\n"
            ),
        },
    )

    running = _running(window, "src/renderer/screens/Loose.tsx")

    assert running == STORY_SPECS


def test_a_journey_file_named_as_a_test_is_a_spec(tmp_path: Path) -> None:
    window = _window(tmp_path, {"e2e/route.test.ts": "export {};\n"})

    running = _running(window, "e2e/route.test.ts")

    assert running == {"e2e/route.test.ts"}


@pytest.mark.parametrize(
    "second_import",
    [
        pytest.param("import { SURVEYS_ID } from '../screens/surveys/Surveys.tsx';\n", id="named"),
        pytest.param(
            "import { SurveysScreen, SURVEYS_ID } from '../screens/surveys/Surveys.tsx';\n",
            id="named-with-the-screen",
        ),
        pytest.param("import '../screens/surveys/Surveys.tsx';\n", id="bare"),
    ],
)
def test_a_screen_that_the_route_table_also_imports_for_another_use_reaches_every_table_spec(
    tmp_path: Path, second_import: str
) -> None:
    table = WINDOW_FILES["src/renderer/shell/routes.tsx"] + second_import
    window = _window(tmp_path, {"src/renderer/shell/routes.tsx": table})

    running = _running(window, "src/renderer/screens/surveys/Surveys.tsx")

    assert running == TABLE_SPECS


def test_a_screen_that_another_screen_imports_runs_the_other_screen_s_specs(
    tmp_path: Path,
) -> None:
    faults = "import '../surveys/Surveys.tsx';\n"
    window = _window(tmp_path, {"src/renderer/screens/cameras/Faults.tsx": faults})

    running = _running(window, "src/renderer/screens/surveys/Surveys.tsx")

    assert running == {"e2e/surveys.spec.ts", "e2e/faults.spec.ts", "e2e/smoke.spec.ts"}


def test_a_deleted_story_file_runs_every_journey(tmp_path: Path) -> None:
    story = "src/renderer/screens/surveys/Surveys.stories.tsx"
    window = _window(tmp_path, {story: None})

    choices = choose_journeys(window, [WindowPath(story)])

    assert {choice.spec for choice in choices if choice.runs} == EVERY_SPEC
    assert choices[0].reason == (
        f"the change deletes {story}, which no import graph covers, so every journey runs"
    )


def test_a_spec_that_drives_electron_fails_the_choice_without_an_entry_of_the_build(
    tmp_path: Path,
) -> None:
    window = _window(tmp_path, {"src/preload/index.ts": None})

    with pytest.raises(JourneyScopeError, match=r"src/preload/index\.ts"):
        choose_journeys(window, [WindowPath("src/renderer/App.tsx")])


def test_the_reason_gives_the_imports_from_the_spec_s_root_to_the_changed_file(
    tmp_path: Path,
) -> None:
    window = _window(tmp_path)

    choices = choose_journeys(
        window,
        [WindowPath("src/renderer/components/Button.tsx"), WindowPath("src/shared/bridge.ts")],
    )

    assert [choice.line() for choice in choices if choice.spec == "e2e/cameras.spec.ts"] == [
        (
            "run  e2e/cameras.spec.ts: it reads src/renderer/screens/cameras/Cameras.stories.tsx"
            " -> src/renderer/screens/cameras/Cameras.tsx -> src/renderer/components/Button.tsx"
        )
    ]


def test_the_reason_counts_the_other_changed_files_that_the_spec_reads(tmp_path: Path) -> None:
    window = _window(tmp_path)

    choices = choose_journeys(
        window,
        [WindowPath("e2e/storybook.ts"), WindowPath("src/renderer/styles/tokens.css")],
    )

    assert {choice.reason for choice in choices if choice.spec in STORY_SPECS} == {
        f"it reads {spec} -> e2e/storybook.ts, and 1 more changed files" for spec in STORY_SPECS
    }


def test_every_spec_runs_with_the_name_of_the_file_that_no_graph_covers(tmp_path: Path) -> None:
    window = _window(tmp_path)

    choices = choose_journeys(window, [WindowPath("README.md"), WindowPath("package.json")])

    assert {choice.line().split(": ", 1)[1] for choice in choices} == {
        "the change edits package.json, which no import graph covers, so every journey runs"
    }


def test_a_skipped_spec_says_that_it_reaches_none_of_the_changed_files(tmp_path: Path) -> None:
    window = _window(tmp_path)

    choices = choose_journeys(window, [WindowPath("src/shared/bridge.ts")])

    assert next(choice.line() for choice in choices if not choice.runs) == (
        "skip e2e/cameras.spec.ts: it reaches none of the changed files"
    )


@pytest.mark.parametrize("target", ["../../outside.css", "{folder}/outside.css"])
def test_the_graph_leaves_out_a_file_outside_the_window(tmp_path: Path, target: str) -> None:
    (tmp_path / "outside.css").write_text("body {}\n", encoding="utf-8")
    sheet = f"@import '{target.format(folder=tmp_path)}';\n"
    window = _window(tmp_path, {"src/main.css": sheet})

    imports = ImportGraph(window).imports_of(WindowPath("src/main.css"))

    assert imports == ()


def test_a_file_that_is_not_on_the_disk_imports_nothing(tmp_path: Path) -> None:
    window = _window(tmp_path)

    imports = ImportGraph(window).imports_of(WindowPath("src/renderer/Gone.tsx"))

    assert imports == ()


def test_window_files_keeps_the_files_under_window_relative_to_it() -> None:
    changed = ["docs/testing.md", "window/e2e/smoke.spec.ts", "windows/x.ts", "window.md"]

    assert window_files(changed) == ["e2e/smoke.spec.ts"]


@pytest.mark.parametrize(
    ("title", "prefix"),
    [
        ("Screens/Import a card", "screens-import-a-card"),
        ("Shell/ApplicationFrame", "shell-applicationframe"),
        ("Components/Brief notices and bands", "components-brief-notices-and-bands"),
        ("/Design system \u2013 Reference/", "design-system-reference"),
    ],
)
def test_a_story_title_gives_storybook_s_id_prefix(title: str, prefix: str) -> None:
    assert storybook_id_prefix(title) == prefix


def test_a_screen_of_the_window_runs_its_own_story_spec_and_the_electron_journeys() -> None:
    running = _running(REPOSITORY_WINDOW, "src/renderer/screens/cameras/CameraHistory.tsx")

    assert running == {"e2e/cameras.spec.ts"} | REPOSITORY_ELECTRON_SPECS


def test_a_screen_that_another_screen_draws_also_runs_the_spec_of_that_other_screen() -> None:
    # The tabs «Despliegues» and «Registro de campo» share their screen with the surveys, so a
    # change of the surveys screen can change the stories of both.
    running = _running(REPOSITORY_WINDOW, "src/renderer/screens/surveys/Surveys.tsx")

    drawing = {"e2e/surveys.spec.ts", "e2e/deployments.spec.ts", "e2e/field-register.spec.ts"}
    assert running == drawing | REPOSITORY_ELECTRON_SPECS


@pytest.mark.parametrize(
    ("changed", "among"),
    [
        pytest.param(
            "src/renderer/screens/import-card/ImportCardScreen.tsx",
            {"e2e/import-card.spec.ts", "e2e/signed-in-person.spec.ts"},
            id="screen-that-its-story-mounts-through-the-route-table",
        ),
        pytest.param(
            "src/renderer/screens/start-to-annotate/StartToAnnotate.tsx",
            {"e2e/start-to-annotate.spec.ts", "e2e/smoke.spec.ts", "e2e/signed-in-person.spec.ts"},
            id="first-screen-of-the-real-window",
        ),
        pytest.param(
            "src/renderer/screens/take-a-batch/texts.ts",
            {"e2e/application-frame.spec.ts", "e2e/smoke.spec.ts", "e2e/cameras.spec.ts"},
            id="sidebar-label-that-the-route-table-imports",
        ),
        pytest.param(
            "src/renderer/screens/take-a-batch/TakeABatch.tsx",
            {"e2e/take-a-batch.spec.ts", "e2e/start-to-review.spec.ts"},
            id="screen-that-the-review-row-draws",
        ),
        pytest.param(
            "e2e/main-journey.css",
            {"e2e/main-journey.spec.ts"},
            id="style-sheet-of-the-journey-s-pictures",
        ),
    ],
)
def test_a_change_of_the_window_runs_the_journeys_that_open_it(
    changed: str, among: set[str]
) -> None:
    running = _running(REPOSITORY_WINDOW, changed)

    assert among <= running


@pytest.mark.parametrize(
    ("name", "text", "only_types"),
    [
        pytest.param(
            "camera-row.ts",
            "import type { Camera } from './schema.ts';\n\n/** A row of the list. */\n"
            "export interface CameraRow {\n  readonly camera: Camera;\n}\n\n"
            "type Side =\n  | 'left'\n  | 'right';\nexport type { Camera, Side };\n",
            True,
            id="types",
        ),
        pytest.param(
            "camera-row.ts",
            "export type Side = 'left' | 'right';\nexport const SIDES = ['left', 'right'];\n",
            False,
            id="a-type-and-a-value",
        ),
        pytest.param("cameras.css", ".row {\n  color: red;\n}\n", False, id="a-style-sheet"),
    ],
)
def test_a_script_holds_only_types_when_each_of_its_statements_declares_one(
    tmp_path: Path, name: str, text: str, *, only_types: bool
) -> None:
    (tmp_path / name).write_text(text, encoding="utf-8")

    assert _holds_only_types(tmp_path / name) is only_types


def test_the_story_specs_of_the_window_reach_every_file_of_its_screens_but_types() -> None:
    screens = REPOSITORY_WINDOW / "src" / "renderer" / "screens"
    files = {
        path.relative_to(REPOSITORY_WINDOW).as_posix()
        for path in screens.rglob("*")
        if path.is_file() and ".test." not in path.name and not _holds_only_types(path)
    }

    walks = walks_of_specs(REPOSITORY_WINDOW)

    reached = {
        path
        for spec, walk in walks.items()
        if spec not in REPOSITORY_ELECTRON_SPECS
        for path in walk
    }
    assert sorted(files - reached) == []
