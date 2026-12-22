<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# Repository layout and checks

## Overview

This page shows where each part of the repository lives and which checks every pull request must pass. The Python core is one uv project with one package per module, beside the shared kernel and the local API ([D-1039](decisions.md#technology-of-the-modules)), and `uv sync` builds the Rust crate of the three loops ([D-1046](decisions.md#technology-of-the-modules)) in `rust/` into the package `pacha_loops`. The Electron window in `window/` is TypeScript and React built by Vite ([D-1050](decisions.md#technology-of-the-modules)): its pages reach the core only through the main process (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), its shell lays out screens in three widths ([D-402](decisions.md#phase-2-requirements-september-to-november-2026), [D-403](decisions.md#phase-2-requirements-september-to-november-2026)), and a table below records each refinement of the Figma ([D-1117](decisions.md#how-the-coding-runs)). An import-linter contract lets a module import only the shared kernel, so modules read each other through read-only views ([D-1038](decisions.md#technology-of-the-modules), C14 of [D-1066](decisions.md#rules-of-the-code)).

`scripts/check.sh` runs the pull-request checks of the [test strategy](testing.md) in parallel, the checks of prose, secrets, names and commits of [checks.md](checks.md) among them, and `scripts/nightly.sh` runs its slow checks once a night ([D-1119](decisions.md#rules-of-the-code)). On the node, the steps of both scripts that start a browser take turns in one queue, so one run drives browsers at a time, and a run of the program takes the next turn first. The check of a pull request, like an agent's own run, runs only the journeys that its change reaches. GitHub's machines run the suite on Windows and macOS and build the installers, at no cost now that the repository is public ([ADR-0044](adr/0044-make-the-repository-public.md)). Every tool has a release in the last twelve months, except pytest-xdist, which the test strategy keeps under watch ([D-1051](decisions.md#technology-of-the-modules)). httpx2 serves as FastAPI's test client, the role that [D-1051](decisions.md#technology-of-the-modules) gave httpx, because Starlette 1.10's test client deprecates httpx and pytest's strict warning filter turns that warning into a failure.

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| node | The cluster machine on which the agents write the code and every check runs, with 16 cores and 128 GB from 11 to 16 November 2026 ([D-1100](decisions.md#phase-5-implementation-november-2026)). | The node runs `scripts/check.sh` for each pull request. |
| program | The process on the node, using no model, that starts the agents, runs the checks and merges a pull request once the checks pass and a reviewer approves ([D-1114](decisions.md#how-the-coding-runs)). | The program runs `scripts/nightly.sh` on main once a night. |
| pull-request checks and nightly run | The pull-request checks must pass before the program merges a pull request. The nightly run holds the slow checks and runs once a day on main ([test strategy](testing.md)). | Mutation testing runs only in the nightly run. |
| uv and its lock file | uv installs Python and the project's packages. uv's lock file, `uv.lock`, fixes the version and hash of every package. | `uv sync --frozen` installs the same versions on the node and on GitHub. |
| package | A folder of Python code with an `__init__.py`, imported by its dotted name. | `pacha.media` holds the Media module. |
| layers contract | An import-linter rule: a package imports only packages in a lower layer, and packages of one layer marked independent never import each other. | An import of `pacha.annotation` inside `pacha.media` breaks the contract. |
| shared kernel | The small model that the modules build against together: typed identifiers, the record envelope, the verdict and the read-only views ([architecture](architecture.md)). | Annotation reads a person's roles through a view whose data structure sits in the kernel. |
| FastAPI and Starlette | FastAPI is the Python web framework that builds the local API ([D-1050](decisions.md#technology-of-the-modules)). FastAPI runs on Starlette, which also supplies its test client. | `create_app` returns a FastAPI application. |
| ASGI | The Asynchronous Server Gateway Interface, the standard interface between a Python web server and its application. | Under ASGI, the server answers HTTP 403 when the application closes a WebSocket before it accepts the opening. |
| local API, WebSocket and launch key | The local API is the core's only door to the Electron window, over HTTP and over a WebSocket, a connection that stays open so the core can send the window its updates. The launch key is the secret that the window hands the core at each start (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A request without the key gets the status 401. |
| loopback address | The address 127.0.0.1, through which a computer talks to itself and which no other computer reaches. | The core binds 127.0.0.1 on a port that the system chooses. |
| coverage floor | The smallest share of a module's statements and branches that the tests must run ([D-1119](decisions.md#rules-of-the-code)). | Annotation needs 90%. |
| mutant and mutation score | A mutant is a small change that a tool, here mutmut, makes to the code. The mutation score is the share of mutants on which a test fails. | mutmut turns `<` into `<=` in the consensus rule, and a test must fail. |
| benchmark | A test that times one path over several rounds and fails when the time misses its budget from the quality attributes. | pytest-benchmark times the check of one record file against the 20 ms of QA-4. |
| physical core and hardware thread | A physical core is one processor core of the chip. A hardware thread is one of the instruction streams that a core runs at once; Linux numbers each as a CPU, and the threads of one core share its execution units. | CPUs 10 and 138 are the two threads of one core of the node, so work on CPU 10 can slow a benchmark on CPU 138. |
| advisory and audit exception | An advisory is a published notice of a flaw in some releases of a package, with an identifier and a severity. An audit exception lets one advisory pass its check until a lapse date: in `window/audit-exceptions.json`, an advisory of one of the window's tools passes npm audit; in `audit-exceptions.json`, an advisory of any locked Python package, shipped or not, passes pip-audit. | GHSA-7c32-79xj-j3jp flags every tar before 8.0.2, and its exception lapses on 21 January 2027. |
| signal and trap | A signal is a short notice that the system sends a process, such as INT for Ctrl-C or TERM for kill and pkill. A trap is the shell's handler that runs when a given signal arrives. | `pkill -f scripts/check.sh` sends TERM, and the trap of `scripts/lib/stop.sh` writes the signal's name into the log. |
| process group | A set of processes that one signal reaches at once. A process joins its parent's group unless it starts a group of its own. | The program starts `scripts/check.sh` in a group of its own, so the trap's TERM to that group reaches a check whose parent died. |
| worktree | A second checkout of one clone, with its own folder and branch, that shares the clone's history and its git folder. | The program checks main in the worktree `main-check`, beside the worktree of each task. |
| lasting cache and slot | A lasting cache is a folder of a tool's results that outlives a check run, so a later run reuses what earlier runs checked or built. A slot is one of the four folders of a lasting cache, which one run at a time holds. | `.git/pacha-checks/mypy-win32/2` is the second slot of the Windows mypy cache. |
| flock | The Linux command that locks a file for one shell and the processes it starts, until the last of them closes the file or ends. Told not to wait, flock fails at once on a file that another run holds locked. | While another run holds `1.lock`, `take_cache_slot` locks `2.lock` and uses slot 2. |
| shared and exclusive mode | flock holds a file in shared mode, which any number of runs may share, or in exclusive mode, which one run holds alone. A file held in shared mode refuses exclusive mode, and a file held in exclusive mode refuses both. | Three runs of the program hold `browser-queue-program.lock` in shared mode at once, and an own run's try to take it in exclusive mode fails while one of them holds it. |
| spec file | A file of Playwright's journeys under `window/e2e/`, named `*.spec.ts` or `*.test.ts`. | `surveys.spec.ts` holds the journeys of the surveys screen. |
| window's route table and application frame | The route table is the list of the window's screens in `window/src/renderer/shell/routes.tsx`, one row per screen. The application frame draws the sidebar from that table and the top bar around the screen on view. | The row «Tarjetas y medios» names `ImportCardScreen` as its screen. |
| import graph | The files that a file imports, the files that those import, and so on. | `Surveys.stories.tsx` imports `Surveys.tsx`, which imports `Button.tsx`. |
| queue and turn | A queue is one lock file that the check runs of the node take one after another. A turn is the time that one step holds the lock; a step that finds it held waits, up to a limit. | While one run's journeys hold `browser-queue.lock`, another run's window-tests waits for its turn. |
| run of the program | A run of `scripts/check.sh` or `scripts/nightly.sh` that the program starts, with `PACHA_CHECK_JOBS` set. Its browser steps take the next turn before any own run's. | The check of a pull request, the check of main, the merge queue's check and the nightly run. |
| own run | A run of either script whose environment lacks `PACHA_CHECK_JOBS`. An own run of `scripts/check.sh` chooses its journeys from its own change. | A coder's `bash scripts/check.sh` before the commit. |
| soft and hard limit | The soft limit of processes caps how many processes and threads one account may run, and Linux checks it each time a process starts another. A process may raise its own soft limit without privilege, up to the hard limit, which only a privileged process may raise. | On the node, `ulimit -Su` prints 4096 and `ulimit -Hu` prints 4126746. |
| thread pool, OpenBLAS, OpenMP and x265 | A thread pool is the set of threads that a library starts once and reuses for its work. OpenBLAS runs NumPy's matrix products on its pool, OpenMP runs PyTorch's operations on its own, and x265 encodes the HEIC photos that pillow-heif writes. | `OPENBLAS_NUM_THREADS=1` makes NumPy's matrix product run on the calling thread. |
| worker and seed | A worker is one of several processes that run tests at once. A seed fixes the random order of the tests, so a run repeats exactly. | `pytest -n 6` starts six workers, and pytest-randomly prints `--randomly-seed=1794516621`. |
| Hypothesis and its profiles | Hypothesis generates many inputs for a property-based test, which states a rule for every input. A profile is a named set of its settings. | The profile `pr` runs the same examples each time, and `nightly` draws up to 1,000 per test. |
| Gherkin scenario | A scenario of a use case written as Given, When and Then steps in plain language ([test strategy](testing.md)). | pytest-bdd runs each scenario under `tests/acceptance/features/` as a test. |
| GitHub Actions workflow | A file under `.github/workflows/` that tells GitHub's machines which jobs to run and when. | `systems.yml` runs the Python suite on Windows and macOS. |
| Allure report | One web page that gathers the results of a run. | `build/checks/allure-report/index.html` after `scripts/check.sh`. |
| crate and Cargo | A crate is a Rust package. Cargo, Rust's build tool, builds, tests and lints it, and `Cargo.lock` fixes the version of each crate it uses. | `cargo test --manifest-path rust/Cargo.toml` runs the loops' tests. |
| PyO3, maturin and wheel | PyO3 lets Python call Rust functions. maturin builds a crate into a wheel, the file that installs a Python package ([D-1050](decisions.md#technology-of-the-modules)). | `uv sync` builds the wheel of `pacha_loops` and installs it in `.venv`. |
| pure path class | A class of Python's `pathlib` that reads a path in one system's form without touching a disk: `PureWindowsPath` for Windows, `PurePosixPath` for Linux and macOS. | `PureWindowsPath("E:\\Survey 2026\\CAM03_R4").name` gives `CAM03_R4` on Linux too. |
| stub | A `.pyi` file that declares a module's functions and types for mypy, without their code. | `rust/pacha_loops.pyi` declares `digest_media(content: bytes)`. |
| rustfmt and clippy | Rust's formatter and Rust's linter. | clippy fails a function that copies an argument it only reads. |
| proptest | Rust's library for property-based tests, as Hypothesis is for Python. | A property checks that every key of a length other than 32 bytes is refused. |
| QuickXorHash and rayon | QuickXorHash is the 160-bit hash that OneDrive reports for each file ([D-584](decisions.md#phase-2-requirements-september-to-november-2026)). rayon is Rust's library that runs the parts of one task on several threads at once. | `digest_media` gives each of the four digests of a file to its own rayon task. |
| fuzzing and cargo-fuzz | Fuzzing feeds a function millions of generated inputs in search of a crash. cargo-fuzz runs Rust's fuzz targets under libFuzzer, a fuzzing engine. | The target `record_file` feeds malformed record files to the check. |
| cargo-mutants and cargo-deny | cargo-mutants makes the mutants of Rust code and runs cargo test on each. cargo-deny checks the crates that a crate uses for known flaws, licences, banned crates and sources. | cargo-deny fails a change that adds `rusqlite`, a crate that opens SQLite. |
| main process, preload script and page | Electron runs one main process, with Node, and one page per window, without Node. The preload script runs before the page and hands it chosen functions only. | The main process holds the launch key; a page calls `window.pacha.request`. |
| IPC | Inter-process communication: the messages that Electron passes between its main process and a page's preload script, each on a named channel. | The preload script sends a page's call on the channel `pacha:local-api-request`. |
| preflight | The check request, with the method `OPTIONS`, that a browser sends before a call to another origin, that is another scheme, host or port. The preflight carries none of the call's own headers. | A page that called the local API itself would send a preflight without the launch key, and the core would answer 401. |
| React, Vite and Storybook | React draws the screens from components, Vite builds them, and Storybook shows each component in each of its states, called stories. | The story `NarrowMenuOpen` shows the narrow layout with its menu open. |
| design token | A named value of the Figma's design system, such as a colour per mode or a text style. | «Neutros/fondo» becomes `--color-neutros-fondo`, `#F3F5F1` in the light mode and `#0E1A13` in the dark one. |
| axe | A library that finds accessibility violations in a page, such as a button without a name. | A story whose button lacks a name fails its test. |
| Radix Primitives | React components that give dialogs, menus and tooltips their keyboard and screen-reader behaviour, without a look of their own ([D-1106](decisions.md#rules-of-the-code)). | The narrow menu is a Radix dialog, so Escape closes it. |

## Each part of the repository has one folder

The following table lists the folders and files that hold code, checks or the project's rules for contributors:

| Path | What it holds | Decisions |
| --- | --- | --- |
| `pyproject.toml`, `uv.lock`, `.python-version` | The uv project of the core, Python 3.12, and the settings of every Python tool. | [D-1050](decisions.md#technology-of-the-modules), [D-1105](decisions.md#rules-of-the-code) |
| `src/pacha/annotation/` to `src/pacha/desktop_shell/` | The seven modules: `annotation`, `synchronisation`, `models`, `field_register`, `media`, `publication` and `desktop_shell`. Each holds a README that links its design page, five files of skeletons and the generated `tables.py`, which the [code layout](code-layout.md) describes. | [D-1039](decisions.md#technology-of-the-modules); C10 of [D-1066](decisions.md#rules-of-the-code) |
| `src/pacha/shared_kernel/` | The contracts that cross module boundaries: identifiers, enumerations, DTOs, values, records, views and the outbox. | [D-1038](decisions.md#technology-of-the-modules) |
| `src/pacha/local_api/` | The start of the core, the composition of the seven modules, one address per operation, the two guards, the one enforcement point, the changes socket and the stand-ins of unbuilt parts; [the architecture page](architecture.md#process-boundaries) gives each file. | [D-1049](decisions.md#technology-of-the-modules), S1 and S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-190](decisions.md#phase-2-requirements-september-to-november-2026) |
| `src/pacha_worker/` | The models worker, a process of its own: the pipe, the order of its jobs, the runners of its job kinds, the detector that ONNX Runtime runs, the training in PyTorch and the scoring of evaluations. The package loads no database code, and it loads PyTorch only from the training pack, which the dependency group `training` installs for the checks. | [D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), S7 and S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `rust/` | The crate of the three Rust loops, its Python binding and stub, its integration tests with the golden record file of `rust/tests/fixtures`, and the settings of maturin, clippy, cargo-deny and cargo-mutants. | [D-1046](decisions.md#technology-of-the-modules), [D-1050](decisions.md#technology-of-the-modules) |
| `rust/fuzz/` | The three fuzz targets, in a crate with its own lock file. The record-file target damages the golden file and fails when a changed file passes untouched. | [D-1046](decisions.md#technology-of-the-modules), [D-1119](decisions.md#rules-of-the-code) |
| `tools/` | The coverage-floor check, the mutation-score checks for Python and for Rust, `tools/skeletons`, which generates the skeletons, `tools/contract_tests`, which generates the operation contract tests, and `tools/module_tables`, which generates each module's tables; none of them ships. | [D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code) |
| `tools/names_check.py`, `tools/forbidden_paths.py`, `tools/silenced_checks.py`, `tools/scenario_flows.py`, `tools/docs_rules.py`, `tools/docs_changes.py`, `tools/run_in_project.py` | The repository's own checks of [checks.md](checks.md), the reader of the lines that a branch writes, and the helper that runs a hook in the folder of its project. | [D-1082](decisions.md#repository-release-and-documents), C22 and C23 of [D-1066](decisions.md#rules-of-the-code), [D-1047](decisions.md#rules-of-the-code) |
| `tools/flow_coverage.py`, `tools/flow_coverage_plugin.py` | The scenario list of a change, which marks each scenario as passing, failing or pending, and the pytest plugin that tells the list each test's scenario ([testing.md](testing.md#acceptance-tests-come-from-the-scenarios-and-the-coding-agent-cannot-change-them)). | [D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code) |
| `tools/scenario_steps/` | The generator of the step tables of [testing.md](testing.md), with the hand-written inputs in `realises/`, one per use case. | [D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code) |
| `.pre-commit-config.yaml`, `scripts/hooks/` | The hooks before each commit, on each commit message and before each push, and the three scripts that they call. | [D-1103](decisions.md#repository-release-and-documents), [D-1105](decisions.md#rules-of-the-code) |
| `.vale.ini`, `.vale/styles/PACHA/` | Vale's settings and its rules, one file per habit of the writing directive. | [D-1105](decisions.md#rules-of-the-code), C31 of [D-1070](decisions.md#repository-release-and-documents) |
| `.commitlintrc.yml`, `tools/commitlint/`, `scripts/commitlint.sh` | The rules of Conventional Commits, the npm package that pins commitlint, and the script that runs it. | C6 of [D-1063](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules) |
| `scripts/check.sh`, `scripts/nightly.sh` | The pull-request checks and the nightly run. | [D-1103](decisions.md#repository-release-and-documents), [D-1119](decisions.md#rules-of-the-code) |
| `scripts/installer.sh`, `installer/core.spec`, `window/electron-builder.yml` | The build of each system's installer, its install and its smoke tests, PyInstaller's recipe of the packed core, and electron-builder's settings for the three systems ([architecture](architecture.md#where-each-part-runs)). | [D-1050](decisions.md#technology-of-the-modules), C46 to C49 of [D-1075](decisions.md#repository-release-and-documents) |
| `tools/installer_parts.py`, `scripts/lib/licences.sh` | The fetcher of rclone, of FFmpeg under the LGPL and of FFmpeg's source for macOS, each pinned by its SHA-256, and the licence lists that pip-licenses reads in both scripts. | [D-263](decisions.md#privacy-and-storage), [D-1119](decisions.md#rules-of-the-code) |
| `tools/release_sign.py`, the group `release` of `pyproject.toml` | The tool that the job `sign` of `installers.yml` runs at a release tag: it writes one version record for each installer and signs it with the release key's private half, which only GitHub's secret holds ([contributing](contributing.md#the-release-key-signs-each-installers-version-record-at-a-release-tag)). | C50 of [D-1075](decisions.md#repository-release-and-documents), [D-592](decisions.md#phase-2-requirements-september-to-november-2026) |
| `typings/` | The type stubs that mypy reads for packages without type information: pi-heif, which reads HEIC photos. | C3 of [D-1063](decisions.md#rules-of-the-code) |
| `scripts/install-rust-tools.sh` | Installs cargo-deny and cargo-mutants, and for the nightly run cargo-fuzz with its nightly toolchain, each once per computer. | [D-1119](decisions.md#rules-of-the-code) |
| `tests/unit/`, `tests/integration/`, `tests/e2e/` | Unit tests, tests against real parts such as the network stack, and the end-to-end journeys that drive the core alone. | [D-1047](decisions.md#rules-of-the-code) |
| `tests/integration/security/` | The abuser tests of the [threat model](security/threat-model.md): `test_la_4.py` scans every reply and log line of the local API for the launch key and exact coordinates, with its helpers in `tests/support/disclosure.py`. `test_escalation_of_privileges.py` checks every address under every role against `expected_role_matrix.json`. | [D-1119](decisions.md#rules-of-the-code), [QA-0](quality-attributes.md#qa-0-and-the-two-folders), [QA-5](quality-attributes.md#qa-5-and-the-enforcement-point) |
| `tests/support/` | The fixtures and fakes that any test may ask for: a data folder, SQLite files, rows arranged in any module's file, DuckDB's extension folder, a loopback socket, a seeded random stream, a fake clock, fakes of the secure store, the git settings of a throwaway repository, and the lock holder and stand-in flock of the two queue tests. The folder also gives strategies of the worker messages whose constructor checks a rule, for the worker's contract test, and of records, with a record maker and a signer with a fresh key. | [D-1119](decisions.md#rules-of-the-code), C12 of [D-1066](decisions.md#rules-of-the-code) |
| `tools/openapi_document.py` | Writes the local API's OpenAPI document into the window, or checks that it is current. | [D-1050](decisions.md#technology-of-the-modules) |
| `tools/role_matrix/` | Writes the role matrix of Synchronisation and membership and the expected matrix of the test of threat LA-6, from the contracts' role preconditions and the use cases' actors. | [D-190](decisions.md#phase-2-requirements-september-to-november-2026) |
| `tools/duckdb_extensions.py` | Installs DuckDB's sqlite extension into `build/duckdb-extensions` before the tests of `scripts/check.sh` and `scripts/nightly.sh`, since PACHA never downloads it while it runs. | [D-1050](decisions.md#technology-of-the-modules), C17 of [D-1066](decisions.md#rules-of-the-code) |
| `window/package.json`, `window/package-lock.json` | The npm package of the window and its locked versions, with the settings of TypeScript, ESLint, Prettier, Vitest, Storybook and Playwright beside them. | [D-1050](decisions.md#technology-of-the-modules), [D-1105](decisions.md#rules-of-the-code) |
| `window/src/main/`, `window/src/preload/` | The main process, which holds the launch key and sends each call, and the preload script, which hands the pages the bridge. | S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `window/src/shared/` | The bridge's types, the OpenAPI document and the TypeScript types generated from it. | [D-1050](decisions.md#technology-of-the-modules) |
| `window/src/renderer/` | The page: the shell of the three layouts, the basic components of the design system with their style sheets, stories and tests, and the reference stories of the tokens. The screens arrive with their own tasks ([design system](screens/design-system.md)). | [D-1106](decisions.md#rules-of-the-code) |
| `window/design/tokens.json`, `window/scripts/` | The Figma's design tokens and the script that writes them as CSS variables. `window/scripts/fast-check-seed.ts` chooses the seed of the window's property tests. | [D-1117](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code) |
| `window/e2e/` | The end-to-end journeys through the window, the journeys of the design system over the built Storybook with their visual baselines, beside the packages that Playwright needs. | [D-1119](decisions.md#rules-of-the-code) |
| `scripts/lib/window.sh` | The window's checks, which both scripts run. | [D-1119](decisions.md#rules-of-the-code) |
| `scripts/lib/steps.sh` | The steps of `scripts/nightly.sh`: `step` runs one in the foreground, `step_beside` starts one beside the next ones, and `wait_beside` waits for those. Each step prints its line as it ends. | [D-1119](decisions.md#rules-of-the-code) |
| `tools/npm_audit_exceptions.py`, `tools/npm_registry.py`, `tools/npm_lock.py`, `window/audit-exceptions.json` | The filter of npm audit's reports: `tools/npm_registry.py` asks the npm registry about a package's releases, and `tools/npm_lock.py` reads which packages of `window/package-lock.json` require a flagged install, and which require each of those packages. The exceptions file lists the advisories of the window's tools that the filter lets pass, each with its reason, its issue and its lapse date. | [D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code) |
| `tools/pip_audit_exceptions.py`, `audit-exceptions.json` | The filter of pip-audit's report, which asks PyPI whether a package's latest release still carries a flaw, and the file of the flaws that the filter lets pass, each with its reason, its issue and its lapse date. | [D-1114](decisions.md#how-the-coding-runs) |
| `tools/benchmark_cores.py`, `scripts/lib/pins.sh` | The rule that picks, from the kernel's topology, the CPUs of the benchmarks and of the nightly run's mutmut, and `pin_for`, which turns its list into the `taskset` prefix of both scripts. | [D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code) |
| `scripts/lib/stop.sh` | The trap that stops the run's checks when a signal ends the run; `scripts/check.sh` sets it before its first check. After a `pkill -f scripts/check.sh`, only a run that leads its process group, as the program and a terminal start it, stops every command of its checks. | [D-1119](decisions.md#rules-of-the-code) |
| `scripts/lib/advisories.sh` | `python_audit` runs pip-audit over every locked package and hands the report to its filter; `in_advisory_queue` lets one cargo-deny at a time reach the advisory database that the node's runs share, and fails after 30 minutes of waiting. `with_fetch_retries` runs a cargo-deny command again, three times in all at most, while the download of that database from github.com fails. | [D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code) |
| `scripts/lib/browsers.sh` | The queue in front of the browsers: `in_browser_queue` runs a step that starts Chromium or Electron once it holds `browser-queue.lock` in the folder of the lasting caches, a waiting run of the program before any own run. `in_browser_queue` fails the step after 60 minutes of waiting, 30 in the nightly run, and logs the wait and the class of its run apart from the run. | [D-1119](decisions.md#rules-of-the-code), [D-1114](decisions.md#how-the-coding-runs) |
| `scripts/lib/base.sh` | The base of a check run (the merge base on a branch, the last merge's first parent on main, the merge base alone in an own run) and the tracked files that differ on disk from it. `head_is_on_main` tells the program's check of main from a branch, `inputs_unchanged` tells a check of dependencies whether a branch may skip it, and `differs_on_disk` tells an own run whether it changed a file. | [D-1119](decisions.md#rules-of-the-code), [D-1114](decisions.md#how-the-coding-runs) |
| `scripts/lib/caches.sh` | The lasting caches of mypy and of the Rust build folder: `take_cache_slot` takes the first of four slots that no other run holds, through `flock`, and `let_go_of_cache_slot` closes the run's own descriptor of the lock. | [D-1119](decisions.md#rules-of-the-code) |
| `scripts/lib/pull_request.sh` | `pull_request_body`, which prints the body of the pull request that the run belongs to, from the file that `PACHA_PR_BODY_FILE` names or from `gh`, for the check `docs-rules`. | [D-1117](decisions.md#how-the-coding-runs), [D-1112](decisions.md#repository-release-and-documents) |
| `tests/acceptance/features/`, `tests/acceptance/steps/`, `tests/contracts/` | The protected folders: the Gherkin scenarios, their step definitions, the operation contract tests and the contract tests of the boundaries between the parts. | [D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code) |
| `tests/contract_bindings/<package>/<operation>.py` | The contract binding of each operation, which its coder writes: it builds the states that the operation's contract tests need and reads their clauses. | [D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code) |
| `.github/workflows/` | The three GitHub workflows. | [D-1047](decisions.md#rules-of-the-code), [D-1104](decisions.md#repository-release-and-documents), [ADR-0044](adr/0044-make-the-repository-public.md) |
| `CODE_OF_CONDUCT.md`, `SECURITY.md`, `.github/ISSUE_TEMPLATE/`, `.github/pull_request_template.md` | The files of an open-source project: the code of conduct, the security policy, and the templates of issues and pull requests ([contributing](contributing.md#only-collaborators-take-part-until-1-june-2027)). | C25 of [D-1066](decisions.md#rules-of-the-code), [ADR-0044](adr/0044-make-the-repository-public.md) |

## Packages meet only through the shared kernel

The layers contract in `pyproject.toml` puts the local API on top, the seven modules in one middle layer of independent packages, and the shared kernel at the bottom:

```mermaid
flowchart TD
  API["pacha.local_api"] --> MOD["seven modules,<br/>independent of each other"]
  MOD --> K["pacha.shared_kernel"]
```

The following table gives each pair of packages and what may cross between them:

| ID | Pair | What crosses | Decisions and reasons | Reading |
| --- | --- | --- | --- | --- |
| M1 | Local API → module | Each call of the catalog, routed to the module that owns the operation. | S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation. | The local API holds no rules. A module never imports the local API. |
| M2 | Module → shared kernel | Typed identifiers, the record envelope, the verdict and the data structures of the views. | [D-1038](decisions.md#technology-of-the-modules): the views written down in the kernel keep the boundaries. | Every module may import the kernel. |
| M3 | Module ↛ module | Nothing by import. A module reads another through the views, from its file opened read-only, and learns what happened from the records it subscribes to. | [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): only the owner writes its file. [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): the record is the event. | import-linter fails the change. |
| M4 | Shared kernel ↛ module or local API | Nothing. | [D-1038](decisions.md#technology-of-the-modules): the kernel holds only contracts. | import-linter fails the change. |

import-linter checks only the packages that its contract names. A test therefore fails when a package of `pacha` is missing from the contract or from the table of coverage floors.

## Three modules call the Rust loops through one Python module

The crate in `rust/` holds the three loops of [D-1046](decisions.md#technology-of-the-modules). Each rule exists once, in Rust, so the core keeps no Python copy. The loops never open a database: they take bytes and arrays and return arrays. `pyproject.toml` names `rust/` as the source of the package `pacha_loops`, so `uv sync` builds the wheel with maturin and installs it like any other dependency. uv builds it again only when a file listed under `cache-keys` in `rust/pyproject.toml` changes, such as a `.rs` file or the stub.

```mermaid
flowchart LR
  BC2["Synchronisation<br/>and membership"] --> PY["pacha_loops"]
  BC1["Annotation"] --> PY
  BC5["Media"] --> PY
  PY -->|"PyO3"| RS["Rust crate"]
```

The following table gives each module and the loop it calls:

| ID | Pair | What crosses | Decisions and reasons | Reading |
| --- | --- | --- | --- | --- |
| R1 | Synchronisation and membership → `check_record_file` | In: a record file's bytes, the 32-byte Ed25519 public key of its signer and the 32-byte fingerprint of the previous file that the caller holds, or empty bytes. Out: a list of entries, the file's first and then one for each record, each starting with its verdict code and, for an accepted file and each record, followed by a 32-byte fingerprint. | [D-581](decisions.md#records-and-trust): a record file is JSON Lines with a signed first line and a last line that holds the signature. [D-953](decisions.md#records-and-trust) and [D-1092](decisions.md#design-points-fixed-before-the-code): the signature covers the list of fingerprints, each the SHA-256 of a line as written, so a blanked record keeps it valid. | A key of another length, or a previous fingerprint of neither 0 nor 32 bytes, raises `ValueError`, and a value that is not `bytes` raises `TypeError`. A rejected file is no error: it returns its code. |
| R2 | Annotation → `add_vote_points` | In: for each answer, the position of the option it chose and its points. Out: one list of each option's total, then each option's number of answers. | [D-272](decisions.md#consensus-and-review): each answer adds the log-odds of its author's reliability to its option. [D-1044](decisions.md#technology-of-the-modules): points are whole millionths, so every computer adds the same integers. | A negative position, or points beyond 64 bits, raise `OverflowError`. Lists of different lengths, a position at or beyond the option count, and an option count beyond the memory raise `ValueError`. |
| R3 | Media → `digest_media` | In: a media file's bytes. Out: its SHA-256, SHA-1, MD5 and QuickXorHash, as 32, 20, 16 and 20 bytes, in that order. | [D-584](decisions.md#phase-2-requirements-september-to-november-2026): Google Drive reports MD5, SHA-1 and SHA-256, and OneDrive only QuickXorHash. [D-1051](decisions.md#technology-of-the-modules): PACHA computes QuickXorHash itself. | Python receives a tuple of four `bytes` values. A value that is not `bytes` raises `TypeError`. |

For example, an annotator of reliability 0.80 adds ln(0.80 / 0.20) points, or 1,386,294 millionths. Three such answers for option 0 and none for option 1 give `[4158882, 0, 3, 0]`. The following rules hold:

- **The check returns entries, and a rejected file is no error.** The first byte of an entry is a verdict code. The following table gives the codes, which `tests/support/record_check.py` decodes for the tests:

  | Entry | Code | Meaning |
  | --- | --- | --- |
  | File | 0 | Accepted; the entry goes on with the file's own fingerprint. |
  | File | 1 | The form breaks [D-581](decisions.md#records-and-trust). |
  | File | 2 | The format is not 1, so another adapter reads it ([D-1093](decisions.md#design-points-fixed-before-the-code)). |
  | File | 3 | The list holds another number of fingerprints than the file has records. |
  | File | 4 | The first line names another key than the public key's. |
  | File | 5 | The signature fails. |
  | File | 6 | The first line names another previous file than the one given. |
  | Record | 0 | Its line hashes to its listed fingerprint. |
  | Record | 1 | Its line hashes to another fingerprint ([D-953](decisions.md#records-and-trust)). |

  A rejected file has the one entry of its code. An accepted file has its entry and one for each record, in file order.
- **The binding sits behind the Cargo feature `python`.** maturin turns the feature on. cargo test and the fuzz targets build the loops without it, since they could not link Python. `src/python.rs` only converts between Python's values and the loops' types.
- **The stub serves mypy.** `rust/pacha_loops.pyi` declares the three functions, and stubtest fails when the stub and the built module disagree.
- **The digests run at once and take the whole file.** `digest_media` runs the four digests on rayon's threads, each reading the same bytes, so a file costs the time of its slowest digest. The caller reads one file into memory first, and a clip of several gigabytes then sits whole in the 8 GB of the reference laptop ([TC-4](quality-attributes.md#technical-constraints-fix-how-pacha-runs-and-stores-data)). Hashing in chunks needs a hasher that keeps its state between calls. The contract test of the loops refuses such a hasher, since it admits only three functions of bytes and numbers. A later task of Media that needs chunks changes the contract test and the loop together. A benchmark holds the digests to at least the import rate of [QA-6](quality-attributes.md#qa-6-and-the-record-files-of-each-computer), 139 MB a second. That rate is a floor for this step alone, so the copy and the grouping need time beyond it.
- **QuickXorHash follows OneDrive's definition.** The loop writes each byte into a circular vector of 160 bits, 11 bits after the previous byte, and combines the file's length into the last 8 bytes of the digest. For example, the bytes «abc» give `6110c31800000000000000000300000000000000`: «a» fills byte 0, «b» starts at bit 11, «c» at bit 22, and the length 3 sits at byte 12. The tests compare the loop with rclone's `hashsum quickxor`, which implements QuickXorHash on its own, and with hashlib for the other three digests.
- **The vote's totals never round or wrap.** Each total is a 128-bit integer, which holds the exact sum of any number of 64-bit points, whatever their order ([D-1044](decisions.md#technology-of-the-modules)).
- **The core keeps working while a loop reads.** The record-file check and the digests release Python's interpreter lock, so the core's other threads run meanwhile.
- **No database crate enters.** cargo-deny bans the crates that open SQLite, DuckDB or another database, because the loops never open one ([D-1046](decisions.md#technology-of-the-modules)).

## The local API answers only this computer, and only with the launch key

`create_app(launch_key, calls, feed)` makes the application with one address per operation of the catalog and the changes socket, and nothing else. FastAPI's documentation pages and its schema address stay off, since every address must be an operation of the catalog (S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)); scripts read the schema from `FastAPI.openapi()`. The following rules hold:

- **The key travels in one header.** Each request and each WebSocket opening carries `Authorization: Bearer <key>`. The design names the key without its form, so the HTTP standard's bearer scheme fills the gap.
- **The guard runs before routing.** A request without the key gets 401 and `WWW-Authenticate: Bearer`, at a known or an unknown address alike. A WebSocket opening without the key never completes its handshake: under the ASGI specification, the server answers it with HTTP 403, and a browser reports the failed opening as code 1006. Neither refusal lets a caller without the launch key reach the core (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).
- **A web page never reaches the core.** A request or a WebSocket opening that carries `Origin` or `Sec-Fetch-Site` gets 403 or a refused handshake, even with the key. A browser adds those headers, and the main process's fetch and ws never do.
- **The key resists guessing.** The core refuses a key shorter than 32 characters, and its comparison takes the same time wherever two keys differ. The key's printed form hides its value, because logs never hold a key ([QA-0](quality-attributes.md#qa-0-and-the-two-folders)).
- **The socket stays on the computer.** `bind_loopback_socket()` binds 127.0.0.1 on a port that the system chooses, so two launches or two tests never fight over one port ([D-1119](decisions.md#rules-of-the-code)).

## A page reaches the core only through the main process

A page never holds the launch key and never opens a connection to the core. A browser's WebSocket sets no custom header, and a cross-origin request first sends a preflight without the Authorization header, so a page could not present the key itself (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following diagram shows the path of one call:

```mermaid
flowchart LR
  P["Page<br/>React"] -->|"window.pacha.request"| B["Preload script"]
  B -->|"IPC"| M["Main process<br/>launch key"]
  M -->|"HTTP and WebSocket<br/>Authorization: Bearer"| C["Local API"]
```

The following table gives each pair and what crosses it:

| ID | Pair | What crosses | Decisions and reasons | Reading |
| --- | --- | --- | --- | --- |
| W1 | Page → preload script | A call: an HTTP method, a path and an optional JSON input, which a GET never carries. The reply names its outcome: answered, refused or core unavailable. | Context isolation and the sandbox keep Node and Electron out of the page, as Electron's security checklist asks. | `window/src/renderer/api/local-api.ts` types the path from the generated contract. |
| W2 | Preload script → main process | The same call over Electron's IPC, and each text message that the core pushes. | The main process answers only the window's own page, so a foreign page gets «unknown-page». | `BridgeHost` answers «core-unavailable» until a core connects. |
| W3 | Main process → local API | The request with `Authorization: Bearer <key>`, on 127.0.0.1 only. | A path to another host, such as `//example.org/x`, or with hidden credentials is refused before any request leaves, so the key never reaches another host and the page gets a refusal in place of «core-unavailable». A redirect returns to the page unfollowed, so the page's input never leaves the local API and no other host's answer passes for the core's. | The task that packs the core starts it with `LaunchKey.create()` and connects a `LocalApiClient`. `coreOrigin` writes the origin as the URL parser does, `http://127.0.0.1` on port 80, so the origin of each accepted address equals it. |

The window opens no other window, navigates to no other page and grants Chromium no permission. In tests, `PACHA_DATA_DIR` names the data folder, so each journey runs in a folder of its own ([D-1119](decisions.md#rules-of-the-code)).

## The shell lays out every screen in three widths

The shell frames every screen with the sidebar, an optional top bar and the content, and builds no screen itself ([D-402](decisions.md#phase-2-requirements-september-to-november-2026), [D-403](decisions.md#phase-2-requirements-september-to-november-2026)). The window never gets smaller than 640 by 560 px. The following table gives the three layouts:

| Layout | Window width | Sidebar |
| --- | --- | --- |
| Wide | 1440 px and wider | The full sidebar of 248 px, as the Figma component «Navegación/Barra lateral» draws it. |
| Medium | 1024 to 1439 px | The icon rail of 72 px, «Navegación/Barra lateral plegada»; each button carries its label as its name and its tooltip. |
| Narrow | Below 1024 px | A menu button in the top bar opens the full sidebar over a veil, as the frames «Lotes · ventana estrecha 680 × 720» and «Menú abierto · ventana estrecha 680 × 720» draw it. |

A screen adds its entry as one line of `NAVIGATION` in `window/src/renderer/shell/navigation.ts` (C13 of [D-1066](decisions.md#rules-of-the-code)). `window/scripts/generate-tokens.ts` writes the 101 colours, 45 text styles and 9 shadows of `window/design/tokens.json` as CSS variables, and `light-dark()` picks each colour's value for the mode in force. The 9 to 11 px styles of «Mínimo» become 12 px, the smallest text of the window ([D-1106](decisions.md#rules-of-the-code)). A test checks the contrast of every colour pair that the shell draws, in both modes.

Where the Figma lacks a state or conflicts with a decision, the shell refines it within the design system ([D-1117](decisions.md#how-the-coding-runs)). The following table records each refinement for the Figma's reconciliation:

| Refinement | Reason |
| --- | --- |
| A focus ring of 2 px in «Neutros/tinta» on the content, the top bar and the narrow menu's veil, and in «Sobre bosque/marca» in the sidebar. | The Figma draws no focus state. Each colour reaches at least 10:1 on its surfaces, and «Neutros/tinta» reaches 3.57:1 on the veil in the light mode, above the 3:1 of WCAG 2.2. |
| The rail marks the open screen with the full sidebar's amber mark, beside the 14% highlight «Sobre bosque/realce fuerte». | The highlight alone stands 1.54:1 from «Marca/bosque», under the 3:1 that WCAG 2.2 asks of a state's visual cue ([D-1106](decisions.md#rules-of-the-code)). The amber mark reaches 5.94:1. |
| The open narrow menu scrolls its sidebar when the window is shorter than the sidebar's content, 720 px for the Figma's 13 entries, with 16 px of scroll padding and a scrollbar in «Sobre bosque/ícono» on «Marca/bosque». | Frame 157:15321 is 720 px high, and its 13 entries and the person's card fill it to 1 px above its edge, so the Figma draws neither a shorter window nor a scrollbar. At the smallest window of 640 by 560 px, the mouse could not reach the last entries and the focus ring would fall out of view ([D-1106](decisions.md#rules-of-the-code)). |
| A rail button shows its label as a tooltip on hover and on keyboard focus. | The rail of the Figma shows icons only, so the tooltip gives the label to sighted readers. |
| A link «Saltar al contenido» is the first stop of the Tab key. | WCAG 2.2 asks for a way past the sidebar, and the Figma draws none. |

## scripts/check.sh runs the pull-request checks at once and the timed ones alone

The program on the node runs `bash scripts/check.sh` on every pull request, and every agent runs it before opening one ([D-1103](decisions.md#repository-release-and-documents)). `PACHA_CHECK_JOBS` sets the number of test workers, six by default, as the [test strategy](testing.md) gives each check run on the node, and the program sets it on every run that it starts. Before the checks start, `scripts/install-rust-tools.sh` installs any cargo subcommand that is missing, so only the first run on a computer waits for its build. `npm ci` installs the window's packages and commitlint's package only when their lock files change. The journeys and then the benchmarks run alone after the other checks, because both measure time and the journeys ran out of their 30 s beside those checks ([D-1119](decisions.md#rules-of-the-code)). The script prints one line per check and exits 1 when any check fails or dies before it writes its status.

mypy and the Rust checks keep lasting caches, which serve every run and every worktree of the clone, in `.git/pacha-checks/` or in the folder that `PACHA_CHECK_CACHE` names. `scripts/lib/caches.sh` gives each cache four slots, and a run takes a slot that no other run holds, so two runs at once never write one folder; with every slot held, a check builds without a lasting cache, as before. A slot may hold another worktree's work, so each check keeps its verdict to its own files: mypy receives absolute paths, and the Rust checks rebuild the repository's own crates. On a branch that changes none of their inputs, the four checks of dependencies write «skipped» with the reason, which fails nothing; on main they always run in full, and `scripts/nightly.sh` audits for flaws published since the last change. `tests/integration/checks/test_lasting_caches.py`, `test_rust_slot_builds_own_crates.py` and `test_dependency_checks_on_change.py` test these rules on throwaway folders, crates and repositories.

The following table gives each check:

| Check | Tool | Fails when |
| --- | --- | --- |
| ruff-lint, ruff-format | Ruff, the linter and formatter, with every rule but two, lines of 100 characters and a complexity of at most 10 | A rule breaks, or a file is not formatted. |
| mypy | mypy, the type checker, in strict mode with its plugin for Pydantic models, run as Linux, Windows and macOS (`--platform linux`, `win32` and `darwin`), one after another, each in a slot of its own lasting cache, such as `mypy-win32`, apart from the hook `mypy` that the check `pre-commit` starts beside it when the branch changes a Python file, `pyproject.toml` or `uv.lock`. mypy trusts an entry without reading the file when the file's path, size and second of change match it, so the check hands mypy absolute paths: an entry that another worktree wrote names another path, and mypy compares the file's hash first | A type error as any of the three systems, such as `signal.SIGKILL`, which Windows lacks. Each line of mypy's output starts with its system. |
| pylint | Pylint, a second linter, on the core, the tools and the tests | Any message. |
| bandit | Bandit, a scanner of security flaws, on the core and the tools | A finding. |
| import-linter | import-linter's layers contract | A forbidden import (M3, M4). |
| tests | pytest with pytest-xdist for the workers, pytest-randomly for the seed, Hypothesis, pytest-bdd for the Gherkin scenarios, coverage.py and Allure; then `tools/coverage_floors.py` | A failing test, or a module under its floor. |
| pip-audit | pip-audit, which looks up known flaws, over every locked package from PyPI, then `tools/pip_audit_exceptions.py` over its report; cargo-deny audits the Rust loops. A branch skips it unless it changes `uv.lock`, `pyproject.toml`, `audit-exceptions.json`, the filter, `tools/npm_audit_exceptions.py`, which reads the entries, `scripts/lib/licences.sh`, `scripts/lib/advisories.sh` or `scripts/check.sh`; a skip still prints the dated record of the exceptions | A known flaw, unless the three conditions listed below this table let it pass ([D-1114](decisions.md#how-the-coding-runs)); or a report that the filter cannot read, such as one that gives a package neither its flaws nor the reason why it was not audited. |
| pip-licenses | pip-licenses, which compares each licence name whole with the lists of `scripts/lib/licences.sh`; Peewee names no licence in its metadata, so the check reads the MIT text of its licence file. A branch skips it unless it changes `uv.lock`, `pyproject.toml`, `scripts/lib/licences.sh`, `scripts/check.sh` or `rust/pyproject.toml`, which gives the Rust loops' package its licence | A shipped package whose licence name is not on the shipped list, or a tool whose licence name is not on the tools' list ([TC-2](quality-attributes.md#technical-constraints-fix-how-pacha-runs-and-stores-data)). |
| markdownlint | markdownlint-cli2, the Markdown linter, at the version that its hook pins, on `docs/`, `src/`, `tests/`, `window/` without its installed packages, and the crate's README | A Markdown error. |
| actionlint | actionlint, the checker of GitHub workflows, on `.github/workflows/` | An invalid workflow. |
| rust-format | rustfmt, on the crate and the fuzz targets | A file is not formatted. |
| clippy | clippy with every pedantic lint and warnings denied, on the crate with and without its Python binding, and on the fuzz targets, in the run's slot of the lasting cache `rust-target`, which cargo test and the hooks of `pre-commit` share and no other run writes meanwhile. The run first removes the repository's own crates from the slot, since cargo would count another worktree's build of them as current, so a run reuses only the registry's crates | Any warning. |
| cargo-test | cargo test, with 256 proptest cases per property, on four threads, in the run's slot of `rust-target`, cleaned of the repository's own crates | A failing test. |
| cargo-deny | cargo-deny, on the crate with the settings of `rust/deny.toml` and on the fuzz targets with those of `rust/fuzz/deny.toml`, each once its turn in the queue of `scripts/lib/advisories.sh` comes | A known flaw, a yanked version, a licence off its list, two versions of one crate, a database crate or an unknown source. The one skip is syn 2, a build-time macro crate that ed25519-dalek reads beside the syn 3 of PyO3, with its reason in each file. |
| cargo-mutants | cargo-mutants, on the lines of `rust/src` that the branch changed since main, committed or not | A mutant that no test catches. |
| stubtest | mypy's stubtest, on the built module `pacha_loops`, with a mypy cache of its own under `build/checks/`, since two mypy runs that open one cache at once can fail | A function whose stub differs from the module. |
| benchmarks | pytest-benchmark, which times a test over many rounds, alone and pinned to one hardware thread on each of four physical cores; a test marked `nightly` stays out | A benchmark test fails. |
| window-types | `tsc`, TypeScript's compiler, in strict mode on the main process, the page and the journeys | A type error. |
| window-eslint | ESLint 10 with typescript-eslint's strict and type-checked rules, react-hooks, the strict rules of jsx-a11y through its maintained fork `eslint-plugin-jsx-a11y-x`, and Storybook's rules. It keeps no cache: ESLint's cache reruns only changed files, while a type-checked rule reads the types of the files that a file imports, and typescript-eslint advises against it | Any message. |
| window-prettier | Prettier, the formatter of the window's files | A file is not formatted. |
| window-generated | `tools/openapi_document.py`, openapi-typescript and the token script, each with its check | The OpenAPI document, its TypeScript types or `tokens.css` differs from a fresh run. |
| window-tests | Vitest: the main process and the scripts under Node, the components under jsdom with Testing Library, every story in headless Chromium with axe, in its turn of the browser queue | A failing test, an axe violation in a story, or less than 80% of lines or branches. A test under Node or jsdom fails after 5 s and a story after 15 s, vitest's defaults, unless it names a longer limit with its reason, such as the 30 s of `addressOnLocalApi` ([D-1119](decisions.md#rules-of-the-code)). |
| storybook | Storybook's build | The catalogue fails to build. |
| journeys | Playwright, which builds the window and drives Electron on a virtual screen, with axe in both modes, alone after the other checks and in its turn of the browser queue. The check of a pull request and an own run choose the spec files that their change reaches, as [the section below](#a-pull-requests-check-and-an-own-run-choose-the-journeys-that-their-change-reaches) gives | A failing journey, or one that runs over its limit, 30 s or 120 s in `smoke.spec.ts`; the checks never retry one. |
| npm-audit | npm audit over the window's locked packages, then `tools/npm_audit_exceptions.py` over its two reports. A branch skips it unless it changes the window's `package-lock.json`, `package.json` or `audit-exceptions.json`, the filter or the two modules it imports, `scripts/lib/window.sh` or `scripts/check.sh`; a skip still prints the dated record of the exceptions | A known flaw of high or critical severity. A tool's advisory passes only while the four conditions listed below this table hold ([D-1114](decisions.md#how-the-coding-runs)). |
| npm-licences | license-checker-rseidelsohn, against the window's lists in `scripts/lib/window.sh`. A branch skips it on the inputs of npm-audit | A shipped package outside the shipped list, or a tool outside the tools' list. |
| vale, gitleaks, forbidden-paths, names, silenced-checks, docs-rules, scenario-flows, commitlint, commitlint-packages, pre-commit | The checks of prose, secrets, names and commits, the flaws and licences of commitlint's locked packages, and the hooks of `.pre-commit-config.yaml` on the files that the branch or the last merge changes | The fault that each row of [checks.md](checks.md) gives. |
| flow-coverage | `tools/flow_coverage.py`, with half the workers of the check `tests` rounded up and the same thread limits, over the use cases that the branch's commit messages or its pull request's body name; GitHub finds the body from the branch's last commit that is no merge. The scenario list prints above the summary | Pytest stops before it reports. A failing or pending scenario fails nothing here; the check `tests` already fails a failing one. |

A flaw passes the check pip-audit only while all three of the following conditions hold ([D-1114](decisions.md#how-the-coding-runs)):

1. The exceptions file, `audit-exceptions.json`, lists the advisory with its issue and with the reason why PACHA never reaches the flaw.
2. No fixed release exists: the advisory names none, and the package's latest release on PyPI still carries the flaw.
3. The day of the run lies between the entry's date and its lapse date, at most 30 days later.

No signed version carries an excepted flaw: the job `sign` of `.github/workflows/installers.yml` refuses a version while `audit-exceptions.json` lists any advisory ([contributing](contributing.md#the-release-key-signs-each-installers-version-record-at-a-release-tag)).

The first entry concerns Pillow. In every release up to 13.0.0, a division or a modulo of Pillow's `ImageMath` by -1 crashes the process on one pixel value. PACHA never calls `ImageMath`, and two guards keep that reason true for later changes. Ruff's rule TID251 refuses the import, and `tests/integration/installer/test_packed_core.py` fails when the packed core carries `_imagingmath`, the compiled module that holds the flaw.

A tool's advisory passes the check npm-audit only while all four of the following conditions hold ([D-1114](decisions.md#how-the-coding-runs)):

1. The exceptions file, `window/audit-exceptions.json`, lists the advisory with its reason and its issue.
2. No fixed release exists, or no package that requires the flagged install can take one: its latest release accepts none, or the packages above it keep it at its version.
3. The audit of the shipped packages alone finds no flaw of high or critical severity.
4. The day of the run lies between the entry's date and its lapse date, at most 30 days later.

A fixed release lies outside the advisory's range and is later than the flagged install, so a downgrade fixes nothing. The fix of plist's advisory GHSA-rwwr-mcmf-whxp, for example, exists only from plist 5.0.1. On 22 December 2026, the latest releases of the three packages that require plist accepted only plist 3, so the advisory passed.

An entry of either exceptions file that nears its lapse date is renewed only while the other conditions of its check still hold. The renewed entry takes the day of its renewal as its date, so the limit of 30 days counts from the last time that someone checked the advisory.

Condition 2 of npm-audit climbs from the flagged install through the packages that require it, because forcing a package outside a declared range breaks the package that declares it ([D-1114](decisions.md#how-the-coding-runs)). On 15 December 2026, node-gyp 13.2.0 accepted tar 8.0.2. Yet the latest @electron/rebuild and the arborist release that license-checker-rseidelsohn pins kept node-gyp at 12, whose releases accept only tar 7, so tar's advisories still passed.

The advisory fails when the requiring package's own range admits a fixed release; otherwise every package above the requiring package must hold it at its version. A package holds the one below it when neither its installed range nor its latest release admits a later release of that package. When only its latest release admits one, or drops the package, the climb goes on to the packages that require it; when its installed range admits one, the advisory fails. A chain that reaches the window's own package.json, a package that nothing requires or a package already on the chain fails the advisory too.

A package declares the one below it under the name of that package's folder, which an npm alias such as `"gyp": "npm:node-gyp@^12.2.0"` sets apart from the registry's name. The climb reads the range after the alias's package name, and an alias that names another package or no range fails the advisory. The filter finds the requirers of a flagged install by its folder's name, so a flagged package installed under an alias fails the advisory too.

The shipped list holds the exact names that the locked packages give for the MIT, BSD, Apache, Python Software Foundation and Mozilla Public License licences, such as `MIT License` and `BSD-3-Clause`. The tools' list adds `LGPL-2.1-or-later` and `GPL-2.0-or-later`, since the tools never ship. A whole name keeps out a licence given only as text, which a fragment such as «MIT» would match inside the word «permitted». Any other name fails until a person adds it with its reason, even for a licence that the Open Source Initiative approves, such as Zlib.

The tests follow the strategy's rules for parallel runs. `pytest -n $PACHA_CHECK_JOBS --dist worksteal` never retries a test, pytest-randomly prints the seed, Hypothesis runs its profile `pr`, and tests marked `network`, `private_data` or `nightly` stay out, because they run only in the nightly run. A `nightly` test is a benchmark whose budget the strategy checks at night, since the node's other work decides its timing in a pull-request check. In the nightly run, a `private_data` test skips unless `PACHA_PRIVATE_DATA` names the folder of real files ([D-1107](decisions.md#repository-release-and-documents)). The logs, the coverage report and the Allure page land in `build/checks/`.

The log of the check «tests» ends with its 30 slowest phases of setup, call and teardown. The tests that stay slow fall into the following groups, each kept for its reason:

- UC-14's and UC-15's scenarios and the contract tests, which belong to their authors ([D-1047](decisions.md#rules-of-the-code)). A scenario of a whole card took up to 186 s on 27 November 2026, in Media's own handling of records.
- Property-based tests, which keep the Hypothesis examples of the profile `pr` ([D-1119](decisions.md#rules-of-the-code)).
- `tests/integration/security/test_la_4.py`, which sends one real HTTP call per address and role.
- Tests whose slow step is what they check: a model's training, the build of the OpenAPI document, a pytest run in a child process, or a season of 16,412 photos.

On 27 November 2026, with 48 cores of affinity, a test worker held a median of 97 threads, though a test needs one, because several libraries started one thread per core. The check «tests» therefore limits each pool to one thread through its library's own setting, and a worker then held a median of 3 ([D-1119](decisions.md#rules-of-the-code)). Only FFmpeg's encoders keep their threads, as the table says. The benchmarks and `scripts/nightly.sh` keep each library's default, since QA-3 times ONNX Runtime on four cores. The following table gives each limit:

| Library | Its pool without the limit | The limit in the check «tests» |
| --- | --- | --- |
| OpenBLAS, behind NumPy | One thread per core, from the import | `OPENBLAS_NUM_THREADS=1` |
| OpenMP, behind PyTorch | One thread per core, from the first operation | `OMP_NUM_THREADS=1` |
| rayon, behind the media digests | One thread per core, from the first digest | `RAYON_NUM_THREADS=1`; the test of eight callers at once runs in a child process without it, so files still hash at the same moment. |
| ONNX Runtime | One thread per core for each session, from `usable_cores()` | The plugin `tests/support/one_thread.py` gives the worker's modules one core; the test of `usable_cores()` imports the function itself and keeps the real count. |
| DuckDB | 511 threads for each connection, for the node's 256 cores | The same plugin sets `threads` and `async_threads` to 1. |
| x265, behind pillow-heif | About 260 threads for each HEIC photo of `tests/support/media_samples.py`, for the node's 256 cores | The same plugin sets `x265:pools` to 1, which writes the same bytes. |
| FFmpeg's encoders of the invented clips | A few threads for each clip | None: one thread writes other bytes, 1,396 against 1,530 for an MPEG-4 clip of 64 × 48, and a helper of the tests keeps its samples. |

The check also sets `GIT_CONFIG_GLOBAL=/dev/null`. pytest-benchmark runs six git commands as each test worker starts, and git's reading of its configuration in the home folder took 30 to 75 s on the node. `tests/integration/checks/test_thread_limits.py` counts the threads that each limit leaves and runs pytest with the plugin, as the check does, to read the limits inside a test.

Right after `set -uo pipefail`, bash's builtin `ulimit` raises the script's soft limit of processes to the hard limit, before the `$(...)` of its `cd` starts a subshell. All agents on the node share one account, and Linux lets a process start a thread only while that account runs fewer threads than the process's soft limit, 4,096 on the node. rclone, a Go program, ends with code 2 at its start when it cannot make a thread, and the cloud store's tests then fail at setup, as four did in a pull request's checks on 26 November 2026. `tests/integration/checks/test_process_limit.py` keeps the lift first in this script and in `scripts/nightly.sh` ([D-1119](decisions.md#rules-of-the-code)).

Every cargo-deny of `scripts/check.sh` and `scripts/nightly.sh` waits for its turn in the queue of `scripts/lib/advisories.sh`. cargo-deny locks its advisory database for its whole check, and every worktree on the node shares that database in `$CARGO_HOME/advisory-dbs`. A run that waits 60 s for that lock fails, yet one cargo-deny on the loaded node took 94 s, and three check runs failed on the lock between 19:11 and 19:14 on 27 November 2026. The queue therefore holds a lock of its own, starts one cargo-deny at a time and lets a run wait up to 30 minutes, while each run still fetches the database and checks every crate ([D-1119](decisions.md#rules-of-the-code)). The check `pre-commit` runs the hook cargo-deny last and alone, in the queue. `tests/unit/architecture/test_check_script_advisory_queue.py` keeps every run inside the queue, and `tests/integration/checks/test_check_pre_commit.py` runs the check with a stand-in pre-commit on a branch's list and on the fallback to `--all-files`, so the tests fail when the check skips a hook or passes despite a failing hook.

Within its turn, `with_fetch_retries` runs a cargo-deny again after 30 s while its download of the advisory database fails, up to three attempts in all. Between 19:48 and 20:00 on 17 December 2026, four check runs, the check of main among them, failed cargo-deny because the node could not connect to github.com for that download. Only an output that names the failed download starts a new attempt, so a flaw, a yanked version or a banned crate still fails the check ([D-1119](decisions.md#rules-of-the-code)). `tests/integration/checks/test_advisory_fetch_retries.py` runs the retry with a stand-in cargo, and `tests/unit/architecture/test_check_script_advisory_queue.py` keeps every cargo-deny call inside it.

Every step of `scripts/check.sh` and `scripts/nightly.sh` that starts Chromium or Electron waits for its turn in the queue of `scripts/lib/browsers.sh`. On 3 December 2026, up to four node checks and the coders' own runs drove browsers at once on the node's 64 CPUs. window-tests or the journeys failed in 30 of 105 check runs that day, against 1 of 65 the day before, on waits that ran out in files the failing branches had not changed. The queue lets one run drive browsers at a time and changes no test, time limit or retry ([D-1119](decisions.md#rules-of-the-code)). The following table gives each browser step and its turn:

| Script | Browser step | When it takes its turn |
| --- | --- | --- |
| `scripts/check.sh` | window-tests | Every run. |
| `scripts/check.sh` | The hook vitest of the check `pre-commit`, which runs after the other hooks | When the run's files hold a TypeScript file, or under `--all-files`; pre-commit would skip it otherwise. |
| `scripts/check.sh` | journeys | Every run, after the other checks, except a check of a pull request or an own run whose change reaches no spec file. |
| `scripts/nightly.sh` | window-tests, the journeys and the installer, whose smoke journey starts the installed Electron | Every night. |

The lock file is `browser-queue.lock` in the folder of the lasting caches, which every worktree of the clone shares, so the program's checks of main and the nightly run take turns too. A turn holds the queue for one step, and the step runs without the lock's descriptor, so a browser that outlives its step never keeps the queue. Without flock, as on macOS and Windows, or without that folder, a step starts at once.

When the queue frees, a waiting run of the program takes the next turn before any waiting own run. The runs of the program gate each merge, yet flock hands a freed lock to any of its waiters. On 16 December 2026, the checks of pull requests waited 26,798 s for the browsers in 41 runs, 11 minutes a run, and the merge queue's check of one pull request waited 876 s for window-tests and 1,361 s for the journeys. Each run of the program therefore holds `browser-queue-program.lock` in shared mode from the start of its wait to the end of its turn. An own run tries every 5 s, or every `BROWSER_POLL_SECONDS`, to take that file in exclusive mode and then the queue, both without waiting, and lets go of the file once it holds the queue. No turn in progress is cut short, and flock still orders the runs of the program among themselves. The arbiter, the agent that rules on a point that a task cannot decide by itself, ruled this order and the own run's choice of journeys on 17 December 2026 under [D-1114](decisions.md#how-the-coding-runs).

Each wait has a limit, so a busy queue never keeps a run's steps past the program's limit: 240 minutes for a check run and 360 for the nightly run. In the check runs logged from 12 November to 4 December 2026, window-tests passed in 54 s at the median, 118 s at the 90th percentile and 259 s at most, and the journeys in 84 s, 283 s and 568 s. The hook vitest runs a part of window-tests' tests, so a run's three turns last about 3, 9 and 18 minutes, and a wait of 60 minutes leaves room for about 6 runs ahead at the 90th percentile. A check run whose hook vitest and journeys each wait the whole hour still ends within about 235 minutes. That sum holds 51 minutes for the slowest other hooks, 64 for the hook vitest's wait and turn, 44 for the hook cargo-deny's in the advisory queue with three failed downloads, 70 for the journeys' and 6 for the benchmarks.

The nightly run waits at most 30 minutes per turn, since [steps 2 to 8](#scriptsnightlysh-runs-the-slow-checks-on-main) in a row take about 75 minutes. Its three browser waits and the advisory wait of rust-audit may all run out. Steps 2 to 8 then still end within about 205 minutes, three failed downloads of rust-audit included, and print their lines, while mutmut beside them may run longer. `scripts/nightly.sh` sets this wait before it sources the queue, whose own default is an hour.

A wait that runs out fails its step with the line «the step did not start», apart from any test failure. Each step's log gives its wait, with the class of its run, and its run on lines of their own, such as `browser queue: the step waited 0 s for its turn, as an own run`. The queue times each wait and turn with bash's clock in microseconds, `EPOCHREALTIME`, and logs whole seconds rounded down, so a turn taken at once logs 0 s even when the clock's second changes during it. The summary of both scripts adds «waited N s for the browsers» to the step's time, so the node's logs measure what the queue costs.

Two tests keep the queue. `tests/unit/architecture/test_check_script_browser_queue.py` finds the browser steps from what starts a browser and fails when one of them runs outside the queue. `tests/integration/checks/test_browser_queue.py` runs the real queue: two runs started at once never overlap, and a run of the program that waits beside an own run takes the next turn first. An own run takes its turn once no run of the program waits, a turn in progress ends before a waiting run of the program starts, and a wait that runs out never starts the step. A wait or a run shorter than a second logs 0 s when the clock's second changes during it. A clock that the test sets proves that a wait rounds down at the whole second, under a decimal comma too, and that an own run's last try comes at its limit or within a second after it.

The benchmarks time their budgets on four physical cores, since the strategy's four pinned cores approach the reference laptop of [TC-4](quality-attributes.md#technical-constraints-fix-how-pacha-runs-and-stores-data) ([D-1119](decisions.md#rules-of-the-code)). Each core of the node runs two hardware threads, so `tools/benchmark_cores.py` groups the CPUs by physical core, as each CPU's `thread_siblings_list` file in `/sys/devices/system/cpu` names them. The benchmarks take the four cores with the highest CPU numbers, and the highest CPU of each, while the nightly run's mutmut takes every CPU of the other cores. For the CPUs that the nightly run of 27 November 2026 could use, 5, 6, 8 to 13, 133, 134 and 136 to 141, the rule gives the benchmarks 138 to 141 and mutmut 5, 6, 8, 9, 133, 134, 136 and 137, so no pinned step takes 10 to 13.

The rule pins nothing below 16 CPUs or eight physical cores. A CPU whose topology cannot be read joins the core of a readable sibling that lists it, and otherwise counts as a core of its own. When the rule fails, the check «benchmarks» fails and the nightly run stops before its first step, so no budget is timed on a CPU that the rule did not choose. The planner set this rule on 27 November 2026, reopenable under [D-1114](decisions.md#how-the-coding-runs). The program's sessions and check runs still use every CPU of the allocation, so a budget can still miss from the node's load.

When a signal such as Ctrl-C or `pkill -f scripts/check.sh` stops a run, the trap of `scripts/lib/stop.sh` names the signal in the log and stops the run's checks. The script then exits with 128 plus the signal's number, so the stopped run still fails ([D-1119](decisions.md#rules-of-the-code)). Without the trap, such a pkill left main's log empty on 17 November 2026 and its check «pre-commit» running alone.

A pkill by that pattern also kills the shell that runs each check, so the check's command loses its parent. A run that leads its process group, as the program and a terminal start it, still stops those commands through the group. A run started inside a non-interactive shell, such as an agent's Bash call, shares that shell's group, so its trap misses those commands and they run on. To stop such a run, send the signal to the script's own process id: its checks then still run below it, and the trap stops them all.

### A pull request's check and an own run choose the journeys that their change reaches

The program runs the check of a pull request with `PACHA_CHECK_KIND=pr`, and that check runs only the spec files that the change reaches ([D-1119](decisions.md#rules-of-the-code)). `tools/journey_scope.py` chooses them from the files changed since the branch left main, committed or not. On 15 December 2026, the journeys ran about 14 minutes in each turn of the browser queue, and a check waited up to 48 minutes for the browsers. The other runs of the program, the checks of main, the merge queue's check and the nightly run, run every journey, so the whole set still gates each merge. The log gives each spec file's choice and its reason, such as `run  e2e/surveys.spec.ts: it reads src/renderer/screens/surveys/Surveys.stories.tsx -> src/renderer/screens/surveys/Surveys.tsx`. A change that reaches no spec file takes no turn and ends «skipped».

An own run chooses its journeys in the same way, from its own change ([D-1114](decisions.md#how-the-coding-runs)). The own run measures that change from the merge base of origin/main and HEAD, also before the branch's first commit, when that merge base is HEAD itself and the change is the uncommitted and untracked files. An own run that changed no file runs every journey, as a check of main does, and so does any run whose base or choice fails. On 16 December 2026, about six coding sessions started an hour. At the turns measured in the merge queue's checks, 49 to 97 s for window-tests and 178 to 361 s for the journeys, their own runs asked the queue for roughly 23 to 46 minutes of each hour. A person who wants every journey on a branch sets `PACHA_CHECK_JOBS`, which also gives the run the program's turn.

A spec file reaches a file through the import graph of what it reads. The walk starts from the following roots:

- The spec file and its folder of screenshot baselines, `<spec>-snapshots/`.
- For a spec file that imports `e2e/storybook.ts`, every file of `.storybook/` and each story file whose ID prefix the spec names, such as `'screens-surveys--'` for the title «Screens/Surveys». A spec that names no story reads every story file, and every story spec reads a story file without a title of its own.
- For a spec file that drives Electron, the three entries of electron-vite, the window's build tool: `src/main/index.ts`, `src/preload/index.ts` and `src/renderer/index.html`. The page's public folder joins them, since Vite copies it without an import.

From each root, the walk follows the relative imports of scripts, style sheets and the page. The window's route table imports every screen, and every application frame loads the table, yet a frame renders only the screen that its address or a click opens. The walk therefore follows the table's import of a screen only into a screen that the spec opens, as the following table gives:

| Spec file | Screens that it opens through the window's route table |
| --- | --- |
| Drives Electron, such as `smoke.spec.ts` | Every screen, since a click in the real window's sidebar reaches any of them. |
| Opens stories, such as `import-card.spec.ts` | The screens in the folders of its story files, such as `src/renderer/screens/import-card/`. A screen's stories live in its folder, whether they import the screen or mount it through the table. |
| Neither | None. |

An import of the table counts as an import of a screen only when the table takes from that file nothing but components that its rows name as `Screen`. Every other import of the table is ordinary, since every frame shows it. `ROUTE_LABEL` of `src/renderer/screens/take-a-batch/texts.ts` names the sidebar's first entry, so a change to that file runs the 12 spec files that load the table. A change to the surveys screen runs `surveys.spec.ts` and the three Electron journeys.

Each changed file then decides as the following table gives:

| Changed file | Journeys that run |
| --- | --- |
| Outside `window/` | None. `signed-in-person.spec.ts` starts the core, and the checks of main run it when the core changes. |
| Reached by a spec file's walk, or a screenshot baseline of the spec | That spec file. |
| Unreached under `src/`, `e2e/` or `.storybook/` and still on the disk, such as a unit test | None. |
| Deleted under `src/`, `e2e/` or `.storybook/`, such as a story file | Every journey, since no walk can read which spec read the file. A deleted unit test or Markdown file runs none. |
| Unreached elsewhere in `window/`, such as `package.json` or `playwright.config.ts` | Every journey, since the build, Storybook or Playwright may read it. Markdown, unit tests and the files that only the lint, the format, vitest, the token generator, npm audit's filter, the installer or an unopened story read run none. |
| Any file, when the base or the choice fails | Every journey, since the tool cannot choose. |

`tests/unit/tools/test_journey_scope.py` tests each row on an invented window. On the repository's window, the test checks that the story specs reach every file of the screens, and that a change to the import-card screen, the first screen or the sidebar's label runs the journeys that open it. `tests/integration/checks/test_journeys_of_a_change.py` runs the check as `scripts/check.sh` starts it, on throwaway branches: as a run of the program with and without `PACHA_CHECK_KIND=pr`, and as an own run before and after its first commit. That test also checks that a moved file counts under both of its names.

## scripts/nightly.sh runs the slow checks on main

The program runs `bash scripts/nightly.sh` on main once a night, with twelve test workers. The script runs the following steps and exits 1 when any step fails or leaves no status:

1. mutmut over the consensus rule and the record checks, then `tools/mutation_score.py`. This step starts first and runs beside steps 2 to 8. The run writes its byte-code into `build/pycache/`, so no test step changes a file of `src/` or `tests/` while mutmut copies them at its start.
2. The Python tests twice, with two seeds, the network and `private_data` tests included and the Hypothesis profile `nightly`, so a flaky test shows.
3. The benchmarks, the `nightly` ones included, pinned as in the check benchmarks; mutmut runs only on the other physical cores, so neither thread of a timed core works for it.
4. pip-audit, for flaws published since the last change, judged by the same filter and conditions as the check pip-audit.
5. The Rust steps: cargo test with 4,096 proptest cases per property, cargo-fuzz on the three targets at once for 600 seconds each with two jobs, cargo-mutants over the whole crate with `tools/rust_mutation_score.py`, and cargo-deny's check for new flaws, in the queue of `scripts/lib/advisories.sh`.
6. The window's tests, whose fast-check properties draw from the first seed of step 2 ([rule 11 of the testing page](testing.md#rules-for-writing-a-test)), then its journeys with six workers and one retry, so Playwright marks a journey that passes only on its retry as flaky. Each waits for its turn in the browser queue.
7. npm audit, for flaws published since the last change, judged by the same filter and conditions as the check npm-audit.
8. The AppImage's build and tests, through `scripts/installer.sh`, in a turn of the browser queue, since its smoke journey starts the installed Electron. The script syncs the project's packages with `--inexact`, so mutmut stays installed beside it.
9. The Allure page, in `build/nightly/`, once mutmut has ended.

The program stops a nightly run after 360 minutes, as it has since the run of 3 December 2026 hit the earlier limit of 240 minutes. On 25 November 2026, under a limit of 150 minutes, the steps in a row passed it: mutmut alone timed the tests one after another for about an hour before its first mutant. With mutmut beside the other steps and the fuzz targets at once, the run lasts as long as the longer of mutmut and steps 2 to 8 together. Each step prints its line in the run's log as it ends, through `scripts/lib/steps.sh`, so a stopped run still shows which steps passed ([D-1119](decisions.md#rules-of-the-code)).

Right after `set -uo pipefail`, the script raises its soft limit of processes to the hard limit, as `scripts/check.sh` does and for the same reason: rclone ends at its start when the node's account may start no more threads.

cargo-fuzz needs Rust's nightly toolchain, pinned to the build of 10 November 2026. Each target keeps its corpus, the inputs that reached new code, in `rust/fuzz/corpus/`, which git ignores, so each night starts from the corpus of the night before. Each target runs from its own folder in `build/nightly/fuzz/`, where libFuzzer writes its job logs, beside the target's own log.

## Each module has a coverage floor, and the core rules a mutation score

The floors come from [D-1119](decisions.md#rules-of-the-code). A module's share counts its statements and branches together, as coverage.py does in branch mode. For example, a file of 18 statements with 7 run and both of its 2 branches taken reaches 9 of 20, or 45%. A statement that never ran therefore lowers the share even when every branch ran, and a module without code passes with «no code yet». The following table gives the floors:

| Packages | Floor |
| --- | --- |
| `shared_kernel`, `annotation`, `synchronisation` | 90% of statements and branches |
| `models`, `field_register`, `media`, `publication`, `local_api` | 85% of statements and branches |
| `desktop_shell` | 80% of statements and branches |

The core rules are the consensus rule and the record checks, whose silent errors would spread to every computer, and only they carry a mutation score ([D-1119](decisions.md#rules-of-the-code)). In Python, `source_paths` of `[tool.mutmut]` names the following code:

- the consensus rule's package, `src/pacha/annotation/consensus/`;
- the record checks, the modules of `src/pacha/synchronisation/` that check a record file at arrival and decide whether its records count: `arrival_check.py`, `incoming.py`, `stamps.py`, `file_parts.py`, `records.py`, `act_check.py` for each act's key, access and roles, and `key_trust.py` for the trust of each file's key.

`written_types.py`, the table of the operations that write each record type, also serves the check of acts, yet stays out: its one function runs while the module loads, before mutmut picks a mutant, so no mutant of it takes effect. mutmut leaves out the rest of Annotation and of Synchronisation and membership, so that the run ends within the program's limit.

The nightly run fails when the tests catch less than 80% of the mutants of the core rules, or less than 90% of the Rust mutants that compile. A mutant that makes a test hang counts as caught, and a Rust mutant that does not compile tests nothing, so it stays out of the share. In the pull-request checks, every Rust mutant on a changed line must be caught. mutmut writes one `.meta` file for each source file it reads, so a run without any fails, since mutmut never read the code; `.meta` files that list no function pass with «no mutants yet». When cargo test fails on cargo-mutants' copy of `rust/` before any mutant, no mutant runs, and the nightly run fails too.

mutmut runs the tests from its copy in `mutants/`, which holds `src/pacha/`, `src/pacha_worker/`, `tools/`, `tests/`, `pyproject.toml`, `uv.lock` and the fixtures of Rust's tests. mutmut stops at the first failing test, so one test that cannot pass in the copy leaves every mutant unchecked and the score at 0%. The mutation run therefore leaves out the tests that check the repository rather than a module's behaviour, which `[tool.mutmut]` in `pyproject.toml` lists:

- the hooks and scripts, in `tests/integration/checks/`;
- the tools, in `tests/unit/tools/` and `tests/integration/tools/`;
- the structure of the code, in `tests/unit/architecture/`;
- the Rust loops, in `tests/contracts/rust/`, which cargo-mutants scores;
- two tests that read the window's committed files, and one that reads every method of each service, beside which mutmut adds its mutants.

The pull-request checks and the nightly test runs still run each of these tests ([D-1119](decisions.md#rules-of-the-code)). Every pytest run of mutmut also skips the benchmarks, through `pytest_add_cli_args`. mutmut runs them without the four pinned cores of their nightly step and beside the node's other work, so their times would measure the node's load. The nightly step of the benchmarks still checks each budget alone. The same setting leaves out the tests marked `network`, which call no function of the core rules, since an outside service that does not answer would stop the run.

mutmut adds the mutants of each method to its service class as methods of their own, under names such as `xǁAnnotationǁ_own_record__mutmut_1`. The route table reads only the names that have the catalog's form, so these methods never become operations. A test module that builds the local API when it loads, such as `tests/integration/local_api/test_generated_inputs.py`, therefore runs in `mutants/`.

mutmut runs pytest twice in one process, its stats run and then its clean run, and the test modules stay loaded between the two. A method of a test class that carries Hypothesis's `@given` keeps its first instance, so Hypothesis fails its check «differing_executors» in the clean run, and no mutant runs. A property test is therefore a module function or a function nested inside a test, and `tests/unit/architecture/test_property_tests_outside_classes.py` fails on such a method.

## Three workflows run on GitHub's machines, none on a pull request

The node runs every check of a pull request ([D-1119](decisions.md#rules-of-the-code)), so GitHub's machines run the suite on Windows and macOS, which the node cannot run, and build the installers ([D-1047](decisions.md#rules-of-the-code), [D-1104](decisions.md#repository-release-and-documents)). In November 2026, while the repository was private, a job on GitHub's machines for each pull request spent about 8 of the 12 free dollars of the month. The repository has been public since 1 December 2026, so those runs cost nothing, yet no workflow starts on a pull request until the Python suite passes on Windows and on macOS ([ADR-0044](adr/0044-make-the-repository-public.md)). `tests/unit/architecture/test_workflows_leave_pull_requests_to_the_node.py` therefore fails when a workflow starts on a pull request or on a push to a branch, and lets a workflow start by hand, on a schedule or on a push of a version tag. The test reads the block under `on:` as text and refuses every form that it does not know, such as a flow mapping, so a new workflow writes its starts as plain keys. Two more tests in that file hold the starts of `installers.yml` and `systems.yml` exactly, so a change to when GitHub's machines run changes a test in the same pull request. Actions are pinned to the commit of their release, and no run is cancelled by a newer one, because the program reads a cancelled run as a failure. The following table gives the three workflows:

| Workflow | When it runs | What it runs |
| --- | --- | --- |
| `pull-request.yml` | By hand only | Ruff, mypy, import-linter and the unit tests on Ubuntu 24.04, steps that `scripts/check.sh` runs on every pull request. |
| `systems.yml` | Windows on days 1, 4, 7 and every third day after; macOS on days 1, 7, 13, 19, 25 and 31; either by hand | The Python suite without the `network` and `private_data` tests, on Windows Server 2025 and macOS 15. `uv sync` builds the Rust loops on each system, so the tests of `pacha_loops` run there too. Each job installs rclone v1.76.0 and skips the benchmarks, and the macOS job stops at 20 minutes. |
| `installers.yml` | A version tag such as `v1.0.0` or `v1.0.0-rc.1`; or by hand | `scripts/installer.sh` on Ubuntu 24.04, Windows Server 2025 and macOS 15 with Apple silicon: each installer, its install, the packed core's tests and the smoke journey ([contributing](contributing.md#a-version-tag-builds-the-three-installers-on-githubs-machines)). At a release tag, the job `sign` then signs one version record for each installer, unless `audit-exceptions.json` lists a flaw ([contributing](contributing.md#the-release-key-signs-each-installers-version-record-at-a-release-tag)). |

The node's own checks catch most faults that only Windows or macOS would show, so no task waits for a run on GitHub's machines to find them ([D-1119](decisions.md#rules-of-the-code)). The check `mypy` runs as each system, as the table of `scripts/check.sh` says. A function that reads a path that the system gives takes that system's pure path class, with this computer's as the default, so a test on Linux hands it `PureWindowsPath`. The following table gives each place and what its tests check:

| Place | What its tests check on the node |
| --- | --- |
| `src/pacha/shared_kernel/paths.py` | `joined` puts a store path such as `CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG` inside a folder of Windows, macOS or Linux; `inside` also refuses a path that leaves the folder on the folder's system, such as `..\notes.txt` or `D:notes.txt` on Windows. |
| `folder_label` and `card_named` in `src/pacha/shared_kernel/records.py`; `store_path` in `src/pacha/media/adapters.py` | A card folder on a Windows drive, on a Windows share or on a macOS volume names the same card, and a drive's or a share's root names none. |
| `_flush_folder` in `src/pacha/shared_kernel/record_files.py` | Linux and macOS flush the folder after a rename; Windows flushes none. |
| `read_clock` in `src/pacha/synchronisation/adapters/clock.py` | Windows refuses a counter of `clock_gettime`, which its time module lacks. |
| `problem` in `src/pacha/media/backup_destination.py` | A drive, a share and a macOS volume are folders whose disk decides, never rclone remotes. |
| `network_drives.py`, `disk_lock.py` and `system_language.py` in `src/pacha/synchronisation/adapters/` | Each takes the system's name, and its tests hold a Windows case and a macOS case. |

`tests/integration/checks/test_advisory_queue.py` and `test_stop_on_signal.py` test the node's shell scripts with what Windows lacks, such as `fcntl` and `signal.SIGKILL`. Each asserts that it runs elsewhere than on Windows, which tells mypy to skip it as Windows, and `tests/integration/checks/conftest.py` keeps pytest on Windows from importing them.

## Three test folders belong to their authors

The QA agent writes `tests/acceptance/features/`, and the foundation lead writes `tests/acceptance/steps/` and `tests/contracts/`, before the code. The program rejects a coder's pull request that changes them ([D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code)). Each folder appears with its author's first pull request. pytest-bdd reads the scenarios from `tests/acceptance/features/`, which `pyproject.toml` names. Each use case has one feature file there, in the folder of the module that owns most of its operations, such as `synchronisation/uc_46_found_the_organisation.feature`. The file holds one scenario for each flow, with invented people and places and the use case's own figures ([D-1082](decisions.md#repository-release-and-documents)).

## A later task adds its check in three places

A task that brings a new tool or package keeps the checks whole with the following steps:

1. Add the tool as a `start` line before the first `wait` of `scripts/check.sh`; a test fails on any other check after that `wait`, where only the journeys and the benchmarks run. In `scripts/nightly.sh`, add it as a `step` before `wait_beside`. Such a step runs beside mutmut, so a step that syncs the project's packages must keep mutmut installed, as `uv sync --inexact` does. A check of the window goes into `scripts/lib/window.sh` first. A tool that should also stop a commit needs a hook, which only a person adds to `.pre-commit-config.yaml`, so the pull request asks for it.
2. Add a new package of `pacha` to the layers contract and to `FLOORS` in `tools/coverage_floors.py`; a test fails until both hold it.
3. Add its row to this page in the same pull request (C31 of [D-1070](decisions.md#repository-release-and-documents)).

A test that reads a file outside mutmut's copy, such as a page of `docs/` or a file of `window/`, belongs in one of the folders that the mutation run leaves out, or on the list of `[tool.mutmut]`; elsewhere it stops the nightly mutation run. A new folder of tests named `tools` or `checks` joins that list, and a test fails until it does. A new package beside `pacha` in `src/` joins both `module-name` of `[tool.uv.build-backend]` and `also_copy` of `[tool.mutmut]`, and a test fails until the copy holds it.

A crate that a loop's task adds must carry a licence on the list of `rust/deny.toml`, and the pull request states the crate's last release date ([D-1051](decisions.md#technology-of-the-modules)).

A new module inside `src/pacha/annotation/consensus/` joins the mutation run by itself. A task that puts a rule of the record check into a new module of Synchronisation and membership adds the module to `source_paths` of `[tool.mutmut]` and to `_SCORED_CODE` in `tests/unit/tools/test_mutation_selection.py`. The tests of that file fail when the two lists differ or when a path names nothing ([D-1119](decisions.md#rules-of-the-code)).
