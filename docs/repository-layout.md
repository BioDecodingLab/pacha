<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# Repository layout and checks

## Overview

This page shows where each part of the repository lives and which checks every pull request must pass. The Python core is one uv project with one package per module, beside the shared kernel and the local API ([D-1039](decisions.md#technology-of-the-modules)). An import-linter contract lets a module import only the shared kernel, so modules read each other through read-only views ([D-1038](decisions.md#technology-of-the-modules), C14 of [D-1066](decisions.md#rules-of-the-code)). The hooks of `.pre-commit-config.yaml` run before each commit ([checks](checks.md)). `scripts/check.sh` runs those hooks and the other pull-request checks of the [test strategy](testing.md) in parallel, and `scripts/nightly.sh` runs its slow checks once a night ([D-1119](decisions.md#rules-of-the-code)). Two GitHub workflows repeat the fast checks on Linux and run the suite on Windows and macOS within the free minutes of a private repository ([D-1065](decisions.md#repository-release-and-documents)). Every tool has a release in the last twelve months, except pytest-xdist, which the test strategy keeps under watch ([D-1051](decisions.md#technology-of-the-modules)). httpx2 serves as FastAPI's test client, the role that [D-1051](decisions.md#technology-of-the-modules) gave httpx. Starlette 1.10's test client deprecates httpx, and pytest's strict warning filter turns that warning into a failure.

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
| worker and seed | A worker is one of several processes that run tests at once. A seed fixes the random order of the tests, so a run repeats exactly. | `pytest -n 6` starts six workers, and pytest-randomly prints `--randomly-seed=1794516621`. |
| Hypothesis and its profiles | Hypothesis generates many inputs for a property-based test, which states a rule for every input. A profile is a named set of its settings. | The profile `pr` runs the same examples each time, and `nightly` draws up to 1,000 per test. |
| Gherkin scenario | A scenario of a use case written as Given, When and Then steps in plain language ([test strategy](testing.md)). | pytest-bdd runs each scenario under `tests/acceptance/features/` as a test. |
| GitHub Actions workflow | A file under `.github/workflows/` that tells GitHub's machines which jobs to run and when. | `pull-request.yml` lints and tests a pull request on Linux. |
| Allure report | One web page that gathers the results of a run. | `build/checks/allure-report/index.html` after `scripts/check.sh`. |

## Each part of the repository has one folder

The Rust crate and the Electron window add their own rows when their scaffolds arrive. The following table lists the folders and files that hold code or checks:

| Path | What it holds | Decisions |
| --- | --- | --- |
| `pyproject.toml`, `uv.lock`, `.python-version` | The uv project of the core, Python 3.12, and the settings of every Python tool. | [D-1050](decisions.md#technology-of-the-modules), [D-1105](decisions.md#rules-of-the-code) |
| `src/pacha/annotation/` to `src/pacha/desktop_shell/` | The seven modules: `annotation`, `synchronisation`, `models`, `field_register`, `media`, `publication` and `desktop_shell`. Each holds a README that links its design page. | [D-1039](decisions.md#technology-of-the-modules); C10 of [D-1066](decisions.md#rules-of-the-code) |
| `src/pacha/shared_kernel/` | The contracts that cross module boundaries. | [D-1038](decisions.md#technology-of-the-modules) |
| `src/pacha/local_api/` | The application, the launch-key guard and the loopback socket. | [D-1049](decisions.md#technology-of-the-modules), S1 and S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `tools/` | The coverage-floor and mutation-score checks, the names check, the forbidden paths, the rule for silenced checks, the check of one scenario per flow, and the helper that runs a window or crate tool in its folder. None of them ships. | [D-1082](decisions.md#repository-release-and-documents), [D-1119](decisions.md#rules-of-the-code) |
| `.pre-commit-config.yaml`, `scripts/hooks/` | The hooks that run before each commit, on each commit message and before each push, and the scripts of three of them ([checks](checks.md)). | [D-1103](decisions.md#repository-release-and-documents), [D-1105](decisions.md#rules-of-the-code) |
| `.vale.ini`, `.vale/styles/PACHA/`, `.commitlintrc.yml` | Vale's rules of the writing directive for `docs/`, and the rules of Conventional Commits. | [D-1063](decisions.md#rules-of-the-code), [D-1105](decisions.md#rules-of-the-code) |
| `scripts/check.sh`, `scripts/nightly.sh` | The pull-request checks and the nightly run. | [D-1103](decisions.md#repository-release-and-documents), [D-1119](decisions.md#rules-of-the-code) |
| `tests/unit/`, `tests/integration/`, `tests/e2e/` | Unit tests, tests against real parts such as the network stack, and the end-to-end journeys. | [D-1047](decisions.md#rules-of-the-code) |
| `tests/acceptance/features/`, `tests/acceptance/steps/`, `tests/contracts/` | The protected folders: the Gherkin scenarios, their step definitions and the operation contract tests. | [D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code) |
| `.github/workflows/` | The two GitHub workflows. | [D-1047](decisions.md#rules-of-the-code), [D-1065](decisions.md#repository-release-and-documents) |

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

## The local API answers only this computer, and only with the launch key

`create_app(launch_key)` makes the application with no address of its own. FastAPI's documentation pages and its schema address stay off, since every address must be an operation of the catalog (S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)); scripts read the schema from `FastAPI.openapi()`. The following rules hold:

- **The key travels in one header.** Each request and each WebSocket opening carries `Authorization: Bearer <key>`. The design names the key without its form, so the HTTP standard's bearer scheme fills the gap.
- **The guard runs before routing.** A request without the key gets 401 and `WWW-Authenticate: Bearer`, at a known or an unknown address alike. A WebSocket opening without the key never completes its handshake: under the ASGI specification, the server answers it with HTTP 403, and a browser reports the failed opening as code 1006. Neither refusal lets a caller without the launch key reach the core (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).
- **The key resists guessing.** The core refuses a key shorter than 32 characters, and its comparison takes the same time wherever two keys differ. The key's printed form hides its value, because logs never hold a key ([QA-0](quality-attributes.md#qa-0-and-the-two-folders)).
- **The socket stays on the computer.** `bind_loopback_socket()` binds 127.0.0.1 on a port that the system chooses, so two launches or two tests never fight over one port ([D-1119](decisions.md#rules-of-the-code)).

## scripts/check.sh runs every pull-request check at once

The program on the node runs `bash scripts/check.sh` on every pull request, and every agent runs it before opening one ([D-1103](decisions.md#repository-release-and-documents)). `PACHA_CHECK_JOBS` sets the number of test workers, six by default, as the [test strategy](testing.md) gives each check run on the node. The script prints one line per check and exits 1 when any check fails or dies before it writes its status. The following table gives each check:

| Check | Tool | Fails when |
| --- | --- | --- |
| pre-commit | Every hook of `.pre-commit-config.yaml` on the whole repository ([checks](checks.md)): Ruff, the linter and formatter, with every rule but two, lines of 100 characters and a complexity of at most 10; mypy in strict mode with its plugin for Pydantic models; Pylint on the core, the tools and the tests; Bandit on the core and the tools; import-linter's layers contract; Vale, markdownlint and actionlint; gitleaks; and PACHA's own checks | A hook fails, such as a type error or a forbidden import (M3, M4). |
| commit-messages | The hooks of the stage `commit-msg`, commitlint and the names check, on each commit of the branch since main | A message that is not a Conventional Commit, or that holds a forbidden name. |
| tests | pytest with pytest-xdist for the workers, pytest-randomly for the seed, Hypothesis, pytest-bdd for the Gherkin scenarios, coverage.py and Allure; then `tools/coverage_floors.py` | A failing test, or a module under its floor. |
| pip-audit | pip-audit, which looks up known flaws, over every locked package | A known flaw. |
| pip-licenses | pip-licenses, which compares each licence name whole with the lists of `scripts/check.sh` | A shipped package whose licence name is not on the shipped list, or a tool whose licence name is not on the tools' list ([TC-2](quality-attributes.md#technical-constraints-fix-how-pacha-runs-and-stores-data)). |
| benchmarks | pytest-benchmark, which times a test over many rounds, alone and pinned to four cores | A benchmark test fails. |

The shipped list holds the exact names that the locked packages give for the MIT, BSD, Apache, Python Software Foundation and Mozilla Public License licences, such as `MIT License` and `BSD-3-Clause`. The tools' list adds `LGPL-2.1-or-later` and `GPL-2.0-or-later`, since the tools never ship. A whole name keeps out a licence given only as text, which a fragment such as «MIT» would match inside the word «permitted». Any other name fails until a person adds it with its reason, even for a licence that the Open Source Initiative approves, such as Zlib.

The tests follow the strategy's rules for parallel runs. `pytest -n $PACHA_CHECK_JOBS --dist worksteal` never retries a test, pytest-randomly prints the seed, Hypothesis runs its profile `pr`, and tests marked `network` or `private_data` stay out, because they run only in the nightly run. In the nightly run, a `private_data` test skips unless `PACHA_PRIVATE_DATA` names the folder of real files ([D-1107](decisions.md#repository-release-and-documents)). The logs, the coverage report and the Allure page land in `build/checks/`.

## scripts/nightly.sh runs the slow checks on main

The program runs `bash scripts/nightly.sh` on main once a night, with twelve test workers. The script runs the following steps and exits 1 when any step fails or leaves no status:

1. The Python tests twice, with two seeds, the network and `private_data` tests included and the Hypothesis profile `nightly`, so a flaky test shows.
2. The benchmarks, pinned to four cores.
3. mutmut over all of Annotation and of Synchronisation and membership, then `tools/mutation_score.py`.
4. pip-audit, for flaws published since the last change.
5. The Allure page, in `build/nightly/`.

## Each module has a coverage floor, and the core rules a mutation score

The floors come from [D-1119](decisions.md#rules-of-the-code). A module's share counts its statements and branches together, as coverage.py does in branch mode. For example, a file of 18 statements with 7 run and both of its 2 branches taken reaches 9 of 20, or 45%. A statement that never ran therefore lowers the share even when every branch ran, and a module without code passes with «no code yet». The following table gives the floors:

| Packages | Floor |
| --- | --- |
| `shared_kernel`, `annotation`, `synchronisation` | 90% of statements and branches |
| `models`, `field_register`, `media`, `publication`, `local_api` | 85% of statements and branches |
| `desktop_shell` | 80% of statements and branches |

The nightly run fails when the tests catch less than 80% of the mutants of the core rules. A mutant that makes a test hang counts as caught. mutmut writes one `.meta` file for each source file it reads, so a run without any fails, since mutmut never read the code; `.meta` files that list no function pass with «no mutants yet».

## Two workflows spend GitHub's free minutes sparingly

The node runs the full checks, so GitHub's machines repeat only the fast checks on Linux and run the suite on Windows and macOS, which the node cannot run ([D-1065](decisions.md#repository-release-and-documents)). Actions are pinned to the commit of their release, and no run is cancelled by a newer one, because the program reads a cancelled run as a failure. The following table gives the two workflows:

| Workflow | When it runs | What it runs |
| --- | --- | --- |
| `pull-request.yml` | A pull request to main that changes the Python code, its tests, its settings or the workflow; or by hand | Ruff, mypy, import-linter and the unit tests on Ubuntu 24.04. |
| `systems.yml` | Windows on days 1, 4, 7 and every third day after; macOS on days 1, 7, 13, 19, 25 and 31; either by hand | The Python suite without the `network` and `private_data` tests, on Windows Server 2025 and macOS 15. |

## Three test folders belong to their authors

The QA agent writes `tests/acceptance/features/`, and the foundation lead writes `tests/acceptance/steps/` and `tests/contracts/`, before the code. The program rejects a coder's pull request that changes them ([D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code)). Each folder appears with its author's first pull request. pytest-bdd reads the scenarios from `tests/acceptance/features/`, which `pyproject.toml` names.

## A later task adds its check in three places

A task that brings a new tool or package keeps the checks whole with the following steps:

1. Add a static tool as a hook in `.pre-commit-config.yaml`, which `scripts/check.sh` also runs; add a test suite as a `start` line in `scripts/check.sh`, or as a `step` in `scripts/nightly.sh`.
2. Add a new package of `pacha` to the layers contract and to `FLOORS` in `tools/coverage_floors.py`; a test fails until both hold it.
3. Add its row to this page in the same pull request (C31 of [D-1070](decisions.md#repository-release-and-documents)).

The task that creates the consensus rule's package also narrows Annotation's entry in `source_paths` of `[tool.mutmut]` to that package. The mutation score of [D-1119](decisions.md#rules-of-the-code) covers only the consensus rule in Annotation, because the module's orchestration code holds mutants that change no behaviour.
