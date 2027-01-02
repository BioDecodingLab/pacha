<!-- markdownlint-disable-file MD013 --> <!-- reason: a table row stays on one line, so the 80-character limit cannot apply to the tables -->

# Testing strategy

## Overview

This page states how PACHA is tested: the layers of the safety net, the tool of each layer, the operation contract tests ([D-1119](decisions.md#rules-of-the-code)), the shape of each module's suite, the tests that gate a release and the rule for real data. The scenarios of the expanded use cases are the basis of the test cases, so they become the acceptance tests ([D-1047](decisions.md#rules-of-the-code)). [D-1047](decisions.md#rules-of-the-code) sets the layers, drawn from Robust Python, Part IV, and from the test layers of Architecture Patterns with Python. [D-1051](decisions.md#technology-of-the-modules) swaps tools that lack a recent release, [D-1046](decisions.md#technology-of-the-modules) gives the Rust code its own tests, [D-1105](decisions.md#rules-of-the-code) fixes the static checks, and [D-1107](decisions.md#repository-release-and-documents) keeps real files out of the repository. The Gherkin files of the six use cases of the main journey exist, one scenario per flow, and tests run that journey through the local API on five computers and through the window on three ([D-1071](decisions.md#repository-release-and-documents)). Step definitions bind each scenario's steps to the operations they call, so a scenario reports pending until its operations have bodies ([D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code)). Contract tests under `tests/contracts/` check the boundaries between the window, the core, the models worker and the Rust loops, and fixtures under `tests/support/` give each test its own data, ports, random stream and clock ([D-1119](decisions.md#rules-of-the-code)).

The page also records the [exploratory sessions](#exploratory-sessions) of the main journey and of the first day, which looked for faults beyond the written flows ([D-1119](decisions.md#rules-of-the-code)). Each session followed one charter on invented data ([D-1082](decisions.md#repository-release-and-documents)). A finding of a session is an issue of its own on the project board ([D-1102](decisions.md#repository-release-and-documents)), so the coding takes it up like any task ([D-1114](decisions.md#how-the-coding-runs)).

## Background

The following table defines each term the page relies on. Tool and test names that the glossaries lack take their definition from the decision that adopts them.

| Term | Definition | Example |
| --- | --- | --- |
| operation contract test | A test that checks one operation of the catalog against its design contract: each exception fires when its condition holds, and each postcondition holds after success ([D-1119](decisions.md#rules-of-the-code)). | The test of `create_camera` expects `CameraIdentifierInUse` when another camera that is not deleted holds the identifier. |
| pending test | A test whose operation still has its [skeleton](code-layout.md#background) body: pytest skips it with a reason that starts with `pending:` and counts it apart from the passed, failed and skipped tests ([D-1114](decisions.md#how-the-coding-runs)). | Before any code, every test of `create_camera` and every scenario of UC-02 reports pending. |
| contract binding | The test code that builds the state each clause of one operation needs and reads whether the clause holds; the operation's coder writes it outside the protected folder. | `tests/contract_bindings/field_register/create_camera.py` arranges a camera that already holds the identifier. |
| testing pyramid, diamond and reversed pyramid | Three shapes of a test suite, which Learning Domain-Driven Design, Ch. 10, matches to the pattern of the business logic: mostly unit tests, mostly integration tests, or mostly end-to-end tests. | Annotation's tests form a pyramid, Media's a diamond and Publication and analysis's a reversed pyramid (QA-7). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | Models and datasets is a domain model: a dataset version's draw and a run's states are its units. |
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple. | Media keeps cards, media and sequences as active records and maps their rows with Peewee ([D-1087](decisions.md#design-points-fixed-before-the-code)). |
| transaction script | A pattern of business logic with one procedure for each operation. | Publication and analysis exports a package as one procedure. |
| expanded use case | A use case written out step by step as its main flow, variants and exceptions, each told as a scenario from which the acceptance tests are built. | UC-14, Import media. |
| scenario | One instance of a flow of a use case, told with a named person and concrete data, which illustrates the steps and is the starting point of that flow's system test. | In the scenario of UC-01 E8, two annotators take the last place of a batch at the same moment. |
| quality attribute | A property the system must have beyond its functions, such as privacy or performance; the workbook of architecturally significant requirements states each one with a code QA-n. | QA-4 is data integrity and durability. |
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives the state of each field from the answers with the consensus rule ([D-1050](decisions.md#technology-of-the-modules)). |
| ports and adapters | An architecture that keeps the domain model in the centre and puts storage and outside systems behind interfaces, the ports, each served by an adapter. | Models and datasets runs its models behind one port, and the model runtimes on a laptop serve that port as an adapter ([D-1050](decisions.md#technology-of-the-modules)). |
| technical constraint | A design decision fixed in advance about the technology or the way the software runs, which the architecture may not violate. | TC-4 fixes the reference laptop. |
| influential functional requirement | A class of functions that poses one architectural problem, recorded as a class instead of one function at a time. | IFR-1: ingesting 4 TB and more than 100,000 files and grouping them into sequences as they arrive. |
| reference laptop | The laptop configuration that every performance target measures against (TC-4): four CPU cores and 8 GB of memory. | A record file is checked in under 20 ms on it (QA-4). |
| record file | A JSON Lines file of records that a computer signs and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](decisions.md#records-and-trust)). | Tampering tests alter, forge and delete record files ([D-605](decisions.md#phase-2-requirements-september-to-november-2026)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | `FoundedCore.waiting` counts the records in it. |
| exchange | One run of the synchronisation with the cloud store: PACHA sends what waits, receives the record files of the other computers and hands the records to the modules. | An act that needs the store gets its answer in the middle of its exchange. |
| service layer | The layer between a module's screens and its records ([D-1050](decisions.md#technology-of-the-modules)). Acceptance tests run against it ([D-1047](decisions.md#rules-of-the-code)). | The Field register puts a service layer between its screens and its active records. |
| static analysis | The first layer of the safety net: mypy in strict mode, Ruff, Pylint, Bandit and import-linter for Python ([D-1047](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules), [D-1105](decisions.md#rules-of-the-code)). | mypy refuses a PersonId where a BatchId belongs (C7 of [D-1066](decisions.md#rules-of-the-code)). |
| pytest | The runner of the Python unit, integration and acceptance tests ([D-1047](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules)). | One pytest run covers the acceptance tests too, because pytest-bdd runs inside it ([D-1051](decisions.md#technology-of-the-modules)). |
| unit test | A test of one unit of a module's business logic; the units depend on the module's pattern. | In Models and datasets, an acceptance against its targets is a unit. |
| integration test | A test against the real SQLite, record files, rclone, media and models ([D-1047](decisions.md#rules-of-the-code)). | An import over folders on disk, stopped at its 90,000th file and resumed (IFR-1). |
| generative test | A test whose cases a tool generates: Hypothesis with its stateful tests, and Schemathesis ([D-1047](decisions.md#rules-of-the-code)). | Random histories on a simulated store check synchronisation ([D-585](decisions.md#records-and-trust)). |
| fast-check | The window's library of property-based tests: a property states a rule for every input, and fast-check draws its inputs, 100 per run by default, from a seed ([D-1119](decisions.md#rules-of-the-code)). | A property of `Data.test.tsx` draws two numbers and expects `shareOf` to give a share between 0 and 1. |
| seed and profile | A seed is the number that fixes the values a random test draws, so a run with the same seed repeats exactly. A profile is a named set of Hypothesis's settings, such as how many examples a test draws and whether every run draws the same ones. | The pull-request checks run Hypothesis's profile «pr», which draws the same examples on every run, and the window's fixed seed 1119. |
| Gherkin | The language of the acceptance tests: plain-text scenarios, written in the style Robust Python teaches ([D-1051](decisions.md#technology-of-the-modules)). | Each scenario carries its use case and flow as tags, such as `@UC-01 @flow-E8` ([D-1047](decisions.md#rules-of-the-code)). |
| Scenario Outline | A Gherkin scenario with a table of examples, which pytest-bdd runs once per row. | UC-01 E5 runs once with 1.1 GB free and once with 3.0 GB free. |
| pytest-bdd | The tool that runs the Gherkin files inside pytest, in place of behave ([D-1051](decisions.md#technology-of-the-modules)). | Mutation testing and coverage count the acceptance tests because of it ([D-1051](decisions.md#technology-of-the-modules)). |
| acceptance test | A Gherkin scenario written from a use case's scenario and run with pytest-bdd against the service layer ([D-1047](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules)). | Every scenario of UC-10 is a test ([D-585](decisions.md#records-and-trust)). |
| step definition | The Python function that pytest-bdd runs for one Gherkin step ([D-1119](decisions.md#rules-of-the-code)). | One definition per keyword serves every step and hands it to the use case's binding. |
| scenario binding | The module that performs a use case's steps on the service layer: it arranges each Given, calls each When and reads each Then. | `tests/scenario_bindings/annotation/uc_05.py` performs the steps of UC-05. |
| scenario list | The list that `tools/flow_coverage.py` prints for the use cases of a change: one line for each scenario with its state, and one line for each flow of the use case's page that no scenario tags ([D-1119](decisions.md#rules-of-the-code)). | A scenario of UC-05 V3 is pending while `hand_back_assignment` keeps its skeleton body. |
| end-to-end test | A test of a whole flow, one journey per feature ([D-1047](decisions.md#rules-of-the-code)); Playwright drives the Electron window ([D-1049](decisions.md#technology-of-the-modules)). | A power cut during an import shows the task interrupted and resumes it on «Reintentar» ([D-577](decisions.md#records-and-trust)). |
| Storybook and axe | Storybook is the catalogue where every component is arranged and seen in each of its states, with its accessibility add-on; axe checks every screen in the end-to-end tests ([D-1106](decisions.md#rules-of-the-code)). | @axe-core/playwright scans every screen of every journey. |
| jsdom | A model of a browser's page that runs in Node.js without drawing anything, so a component test renders React and presses keys in milliseconds. | `AnnotateSequence.test.tsx` renders the annotation canvas in jsdom and finds its photo by role and name. |
| browser context | Playwright's isolated browser session, with its own cache, cookies and storage; each test receives a fresh one. | `routeToBuild` sets the route to the built Storybook on each test's browser context, so every page of that test reads the build. |
| benchmark | A measured run that checks the number of a quality attribute, with pytest-benchmark ([D-1047](decisions.md#rules-of-the-code)). | pytest-benchmark measures the check of a record file against QA-4. |
| mutation testing and coverage | Checks of the tests themselves: mutmut for mutation testing and coverage.py for coverage, which serves as a floor only ([D-1047](decisions.md#rules-of-the-code)). | Both count the acceptance tests, since pytest-bdd runs inside pytest ([D-1051](decisions.md#technology-of-the-modules)). |
| Rust tests | The Rust code's own tests: cargo test, proptest, cargo-fuzz and cargo-mutants ([D-1046](decisions.md#technology-of-the-modules)). | They cover the record-file check, the consensus vote and the media digests. |
| Pydantic | Pydantic 2, in strict mode, checks the data at every boundary of PACHA ([D-1047](decisions.md#rules-of-the-code)). | The shared kernel holds the Pydantic models of the record envelope, the verdict and the typed identifiers ([D-1050](decisions.md#technology-of-the-modules)). |
| boundary contract test | A test of the messages or rules at a boundary between two parts that two tasks build apart, written before either part ([D-1119](decisions.md#rules-of-the-code)). | Each operation of the catalog must have exactly one address of the local API. |
| audit hook | A function that Python calls at each audited event, such as the opening of a SQLite file or the bind of a socket, before the event takes place. | A guard refuses a bind to port 8000 before the socket takes the port. |
| running core | The Python core of one computer, started as the window starts it, with its own data folder and launch key (S9 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The main journey starts five, one for each person. |
| fake | An object that stands in for an outside service behind the service's protocol and keeps a simpler inside (C12 of [D-1066](decisions.md#rules-of-the-code)). | `FakeClock` gives the time that the test sets. |
| CodeQL | GitHub's code scanning, which analyses the product's code and the tests on main and on every pull request. | Its first analysis of main reported a substring test of a URL and a bare SHA-256 of a password, both in tests. |
| exploratory testing | Testing that learns the application while it designs and runs tests beyond the written flows (Full Stack Testing, Ch. 2). | A session kills rclone under a running core, which no scenario does. |
| charter | A one-line mission of one time-boxed exploratory session ([D-1119](decisions.md#rules-of-the-code)). | «A volunteer's computer and exports, searched for an exact coordinate.» |
| walk | An exploration of the first day of a new organisation on an installed PACHA, the AppImage that `scripts/installer.sh` builds. The first day runs from the founding to the first exported package. | The walk of the founder starts from an empty computer and takes a coordinator towards her first batches. |
| finding | A fault, or a flow that no use case describes, which a session files as an issue of its own ([D-1114](decisions.md#how-the-coding-runs)). | Two people's boxes of one animal that PACHA never counts together. |

## Each layer checks one thing with its own tools

The following table lists the layers, the tools of each and the decision behind it.

| Layer | What it checks | Tools | Decision and reason |
| --- | --- | --- | --- |
| Static analysis | Types, lint, format, complexity, security faults and module boundaries. | Python: Ruff, mypy in strict mode, Pylint, Bandit, import-linter. TypeScript: `tsc --noEmit` in strict mode, ESLint, Prettier. Rust: rustfmt, clippy with warnings denied. | [D-1047](decisions.md#rules-of-the-code) sets this layer, and [D-1105](decisions.md#rules-of-the-code) lints and formats every file before it is committed. [D-1051](decisions.md#technology-of-the-modules) uses Ruff's complexity rule in place of mccabe, which has had no release since January 2022. |
| Unit | Aggregates and value objects of the domain models, and the units of the screens. | pytest with Hypothesis; vitest with @testing-library/react; cargo test | [D-1047](decisions.md#rules-of-the-code) draws the safety net from Robust Python, Part IV. |
| Generative | Many generated cases of one rule, and random histories. | Hypothesis with stateful tests, Schemathesis; proptest for Rust; fast-check for the window | [D-1047](decisions.md#rules-of-the-code) adds generative testing to the safety net. |
| Integration | The code against the real SQLite, record files, rclone, media and models. | pytest; FFmpeg and FFprobe 9.0, in a build under the GNU Lesser General Public License, and rclone on the container's PATH | [D-1047](decisions.md#rules-of-the-code). Under [D-1048](decisions.md#technology-of-the-modules), a new media format takes one reader, one sample file and its tests. |
| Acceptance | The scenarios of the expanded use cases, run against the service layer. | Gherkin files run by pytest-bdd | [D-1051](decisions.md#technology-of-the-modules) replaces behave, whose last release dates from 4 September 2025, with pytest-bdd, which runs inside pytest. |
| Component | Each component in each of its states, with an accessibility scan. | Storybook with its accessibility add-on (axe) | [D-1106](decisions.md#rules-of-the-code) requires the Web Content Accessibility Guidelines (WCAG) 2.2, level AA, on every screen. |
| End-to-end | One journey per feature in the Electron window, an axe scan of every screen and one keyboard-only path per journey. | Playwright with @axe-core/playwright | [D-1047](decisions.md#rules-of-the-code) and [D-1106](decisions.md#rules-of-the-code). |
| Rust loops | The record-file check, the consensus vote and the media digests. | cargo test, proptest, cargo-fuzz, cargo-mutants; cargo-llvm-cov for coverage | [D-1046](decisions.md#technology-of-the-modules) writes each rule once, in Rust, keeps no Python copy and gives the Rust code its own tests. |
| Benchmark | The numbers of the quality attributes. | pytest-benchmark | [D-1047](decisions.md#rules-of-the-code). |
| Quality of the tests | The tests themselves: mutmut scores the tests of the consensus rule and the record checks, and coverage serves as a floor only. | mutmut, coverage.py | [D-1047](decisions.md#rules-of-the-code) measures the tests as well as the code. [D-1119](decisions.md#rules-of-the-code) scores the mutants of the consensus rule and the record checks only, because their silent errors spread to every computer. |
| Dependencies | The vulnerabilities and licences of the dependencies. | pip-audit and pip-licenses for Python, cargo-deny for Rust | [D-1047](decisions.md#rules-of-the-code) adds these checks. [D-1051](decisions.md#technology-of-the-modules) also requires a release in the last twelve months from every dependency. |

Pydantic 2 in strict mode also checks the data at every boundary of PACHA ([D-1047](decisions.md#rules-of-the-code)). Allure Report shows every run, and pre-commit runs the static checks before each commit ([D-1047](decisions.md#rules-of-the-code)). [D-1047](decisions.md#rules-of-the-code) also named mccabe, which [D-1051](decisions.md#technology-of-the-modules) replaced with Ruff's complexity rule.

## Acceptance tests come from the scenarios, and the coding agent cannot change them

A quality-assurance (QA) agent that never sees the code writes the Gherkin files from the approved use cases, and the coding agent may not change them ([D-1047](decisions.md#rules-of-the-code)). The following diagram shows the path from a scenario to a measured test:

```mermaid
flowchart LR
    UC["Expanded use case:<br/>scenarios"] --> QA["QA agent writes<br/>the Gherkin files"]
    QA --> TAG["Each scenario carries<br/>its use case and flow as tags"]
    TAG --> RUN["pytest-bdd runs them<br/>against the service layer"]
    CODE["Coding agent<br/>builds the code"] --> RUN
    CODE -.->|"may not change the files"| QA
    RUN --> MEAS["mutmut and coverage.py<br/>measure the tests"]
```

The scenario list shows a coder and both reviewers which scenarios of a change pass and which still wait. `tools/flow_coverage.py` prints it for the use cases that the change names, such as `UC-05 UC-12`. The tool reads each use case's page in `docs/use-cases/` for its flows and for the feature files that the page links, and it runs the step module of each file. A page that links no existing feature file takes the file named `uc_NN_<title>.feature`. The scenario list has one line for each scenario, then one line for each flow of the page that no scenario tags ([D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code)).

The following table gives the three states of a line:

| State | When | What the line adds |
| --- | --- | --- |
| passing | Every test of the scenario passed. | Nothing. |
| failing | A test of the scenario failed in its setup, its call or its teardown. A Scenario Outline fails when one of its rows fails. | The first line of the failure. |
| pending | pytest skipped the scenario, as it does while an operation keeps its skeleton body, or no test ran it, or no scenario tags the flow. | The skip reason, such as the names of the waiting operations, or «no test ran this scenario», or «no scenario tags this flow». |

The following lines show the form for an invented use case, with the paths shortened:

```text
UC-91: 1 passing, 0 failing, 2 pending
  passing  UC-91  main         The coordinator opens the count (uc_91_count_tapirs.feature:12)
  pending  UC-91  V1           The count is empty (uc_91_count_tapirs.feature:21) - pending: UC-91 flow V1 waits for count_tapirs, still skeletons
  pending  UC-91  E1           no scenario tags this flow
```

`scripts/check.sh` runs the tool as the check `flow-coverage` for the use cases that the branch's commit messages or its pull request's body name, and prints the scenario list above its summary. The scenario list fails nothing. The tool exits 1 only when pytest stops before it reports, as when a step module cannot be imported. A test that no scenario made, such as a plain function in a step module, shows apart as «failing  outside any scenario» when it fails. The body of a pull request lists each scenario of its use cases from the scenario list, as passing or as pending with the task that will bind it.

The following command lists the scenarios of two use cases:

```sh
uv run python -m tools.flow_coverage UC-05 UC-12
```

## Operation contract tests exist before the code and report pending until their operation is built

Each operation of the catalog has one contract test, generated from its design contract before any code, so tests decide when a task is done ([D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code)). The file `tests/contracts/operations/<contracts file>/test_<operation>.py`, such as `bc4/test_update_camera.py`, holds the contract as data. Each name that the clauses use comes first, with its definition and the store or view it reads, such as `a_camera`, which is `cameras[camera]` in the module's own store. The clauses follow: each precondition, each exception with its class, each postcondition with its guard, and a query's result. A code of the conceptual model in their words becomes the name of its class or navigation in the core, so a reader needs no lookup: the concept C20 becomes `Organisation`, and the association A7 becomes `Batch.assignments`. One line turns those clauses into the following tests:

| Test | What fails it |
| --- | --- |
| `test_the_call_succeeds` | The call raises, returns another type than its signature declares, or, for a query, changes the module's state. |
| `test_each_precondition_holds_where_the_tests_call` | A state that another test of the contract arranges breaks the precondition. |
| `test_each_exception_fires_when_its_condition_holds` | The named class is not raised, a subclass of it is raised, or the refused call changes the module's state. |
| `test_each_postcondition_holds_after_success` | The postcondition is false after the call, under its guard where it has one. |
| `test_the_result_follows_its_definition` | A query's result breaks the contract's definition of its fields. |

A test reports pending while its operation's body still only raises `NotImplementedError`, so the suite starts green. Once a task fills the body, every test runs, and a missing contract binding fails the test with the path to write. The binding builds each state in the test's own folder and reads each clause in its formal notation, which the test file holds with every name it uses; the reviewers check the binding against that notation. The binding only arranges and reads: the test itself calls the operation's own function, and it fails when the binding hands it any object other than an instance of the contract's service class. One binding per operation lets the coders of one module work at once without editing the same file. The tests, the binding's interface and the generator stay in protected or shared files, and a coder's pull request changes nothing under `tests/contracts/` without the permission of the coordinator of the coding ([D-1047](decisions.md#rules-of-the-code)).

A built operation may gain a clause whose code belongs to a later task, and then only the tests of that clause report pending. Its binding hands the call `WaitingArguments` of `tests/support/waiting_clause.py`, and the harness still checks each precondition on the state that the binding arranged. The binding of `record_sequence_answers` arranges an ordinary answer, so the harness reads P7 and P8, the preconditions on an individual, on an answer that names none. The pending line names the clause and the task that writes it ([D-1114](decisions.md#how-the-coding-runs)). The task that writes the clause replaces `WaitingArguments` with the arguments themselves.

The generator `tools/contract_tests` writes the files of one contracts file and removes the test of an operation that the contracts no longer hold. The generator stops, and writes nothing, when a contract names an operation that the code lacks or when a formal clause or definition names a person ([D-1082](decisions.md#repository-release-and-documents)). An operation that joins the catalog after the foundation, such as `get_storage_client`, gets its test from the same generator, in a task that the coordinator of the coding allows to change `tests/contracts/` ([D-1114](decisions.md#how-the-coding-runs), [D-1119](decisions.md#rules-of-the-code)). The design stays outside the repository, so the command takes its folder: `python -m tools.contract_tests --design <design folder> --module BC1a`, with one `--module` per contracts file. The following table lists the modules whose contract tests exist:

| Contracts file | Folder | Operations | Tests |
| --- | --- | --- | --- |
| BC1a, Annotation | `tests/contracts/operations/bc1a/` | 132 | 864 |
| BC1b, Annotation | `tests/contracts/operations/bc1b/` | 100 | 774 |
| BC2, Synchronisation and membership | `tests/contracts/operations/bc2/` | 66 | 348 |
| BC3, Models and datasets | `tests/contracts/operations/bc3/` | 158 | 991 |
| BC4, Field register | `tests/contracts/operations/bc4/` | 98 | 813 |
| BC5, Media | `tests/contracts/operations/bc5/` | 85 | 470 |
| BC6, Publication and analysis | `tests/contracts/operations/bc6/` | 29 | 163 |
| BC7, Desktop shell | `tests/contracts/operations/bc7/` | 14 | 58 |

## The main journey's use cases have one scenario per flow

The QA agent wrote the Gherkin files of the main journey's six use cases before any code ([D-1071](decisions.md#repository-release-and-documents)). Each file sits under `tests/acceptance/features/`, in the folder of the module that owns most of the use case's operations. The following table gives each file and the flows it covers:

| Use case | File | Scenarios and flows |
| --- | --- | --- |
| UC-14 Import media | `media/uc_14_import_media.feature` | 34: the main flow, V1 to V15 and E2 to E19, since UC-14 has no E1 |
| UC-01 Take a batch | `annotation/uc_01_take_a_batch.feature` | 13: the main flow, V1 to V3 and E1 to E9 |
| UC-37 Configure the consensus rule | `annotation/uc_37_configure_the_consensus_rule.feature` | 9: the main flow, V1 to V3 and E1 to E5 |
| UC-16 Review sequence | `annotation/uc_16_review_sequence.feature` | 25: the main flow, V1 to V14 and E1 to E10 |
| UC-11 Export the dataset | `publication/uc_11_export_the_dataset.feature` | 14: the main flow, V1 to V5 and E1 to E8 |
| UC-10 Synchronise | `synchronisation/uc_10_synchronise.feature` | 39: the main flow, V1 to V8 and E1 to E30 |

Each scenario carries its use case and flow as tags in the form of rule 4 of [the rules for writing a test](#rules-for-writing-a-test), such as `@UC-10 @flow-E13`. None of the six use cases splits its main flow into paths, so each main flow takes `@flow-main`. pytest-bdd turns each tag into a pytest marker, so `pytest -m "UC-10 and flow-E13"` runs one flow. The step definitions register these markers, because `pyproject.toml` runs pytest with `--strict-markers`, which fails on an unknown marker.

A flow keeps every case that its use-case scenario tells, in one scenario. A Scenario Outline holds the cases that share their steps, such as the two amounts of free room of UC-01 E5. Any other case follows as further Given, When and Then steps, such as the forged stamp after the removed stamps of UC-10 E16. Every person, card, station, survey and backup drive is invented, every number comes from the use case, and the screen texts a use case quotes stay in Spanish ([D-1082](decisions.md#repository-release-and-documents)). An invented name differs from every name of the documents once its accents are dropped and its capitals ignored, because the names check of [Real data stays outside the repository](#real-data-stays-outside-the-repository) compares names in that form.

## Seven more use cases follow the same form, and two split their main flow into paths

The QA agent wrote the Gherkin files of UC-12, UC-13, UC-15 and UC-18 to UC-21 in the same form, one scenario per flow. The following table gives each file and the flows it covers:

| Use case | File | Scenarios and flows |
| --- | --- | --- |
| UC-12 Manage cameras | `field_register/uc_12_manage_cameras.feature` | 24: the four basic paths and the listing, V1 to V9 and E1 to E10 |
| UC-13 Manage deployments | `field_register/uc_13_manage_deployments.feature` | 37: the four basic paths and the listing, V1 to V17 and E1 to E15 |
| UC-15 Back up media | `media/uc_15_back_up_media.feature` | 18: the main flow, V1 to V9 and E1 to E8 |
| UC-18 Correct a final record | `annotation/uc_18_correct_a_final_record.feature` | 16: the main flow, V1 to V8 and E1 to E7 |
| UC-19 Escalate a sequence | `annotation/uc_19_escalate_a_sequence.feature` | 15: the main flow, V1 to V4 and E1 to E10 |
| UC-20 Prioritise sequences for annotation | `annotation/uc_20_prioritise_sequences_for_annotation.feature` | 10: the main flow, V1, V2, E1 to E4 and E6 to E8, since UC-20 has no E5 |
| UC-21 Analyse observations | `publication/uc_21_analyse_observations.feature` | 24: the main flow, V1 to V16 and E1 to E7 |

UC-12 and UC-13 are CRUDL use cases: each creates, retrieves, updates, deletes and lists one kind of thing, so its main flow splits into paths. Each keeps four basic paths with their own tags, `@flow-main-create`, `@flow-main-retrieve`, `@flow-main-update` and `@flow-main-delete`, as rule 4 asks. The list that leads to those four paths takes `@flow-main-list`, because the design's map from use-case steps to operations names it main.list.

## Six use cases of annotation and datasets follow the same form

The QA agent wrote the Gherkin files of UC-02 and UC-05 to UC-09 in the same form, one scenario per flow. None of the six splits its main flow into paths, so each main flow takes `@flow-main`. Models and datasets owns every operation of UC-08, so its file sits under `models/`; Annotation owns most operations of the other five. The following table gives each file and the flows it covers:

| Use case | File | Scenarios and flows |
| --- | --- | --- |
| UC-02 Annotate sequence | `annotation/uc_02_annotate_sequence.feature` | 36: the main flow, V1 to V20 and E1 to E15 |
| UC-05 Hand back a batch | `annotation/uc_05_hand_back_a_batch.feature` | 9: the main flow, V1 to V5 and E1 to E3 |
| UC-06 Partition sequences into batches | `annotation/uc_06_partition_sequences_into_batches.feature` | 18: the main flow, V1 to V11 and E1 to E6 |
| UC-07 Assign batch | `annotation/uc_07_assign_batch.feature` | 19: the main flow, V1 to V9 and E1 to E9 |
| UC-08 Generate dataset | `models/uc_08_generate_dataset.feature` | 14: the main flow, V1 to V5 and E1 to E8 |
| UC-09 Measure inter-observer agreement | `annotation/uc_09_measure_inter_observer_agreement.feature` | 6: the main flow, V1 to V3, E1 and E2 |

## Eight more use cases follow the same form, and UC-43 splits its main flow into paths

The QA agent wrote the Gherkin files of UC-38 to UC-45 in the same form, one scenario per flow. The following table gives each file and the flows it covers:

| Use case | File | Scenarios and flows |
| --- | --- | --- |
| UC-38 Report on dataset versions | `models/uc_38_report_on_dataset_versions.feature` | 4: the main flow, V2, V3 and E1, since UC-38 has no V1 |
| UC-39 Report on evaluations | `models/uc_39_report_on_evaluations.feature` | 6: the main flow, V1 to V3, E1 and E2 |
| UC-40 Report on inference runs | `models/uc_40_report_on_inference_runs.feature` | 4: the main flow, V1, E1 and E2 |
| UC-41 Free space | `media/uc_41_free_space.feature` | 10: the main flow, V1 and E1 to E8 |
| UC-42 Report on assignments | `annotation/uc_42_report_on_assignments.feature` | 4: the main flow, V2, E1 and E2, since UC-42 has no V1 |
| UC-43 Manage observation fields | `annotation/uc_43_manage_observation_fields.feature` | 21: the four basic paths and the listing, V1 to V5, V7, E1 to E4 and E7 to E12, since UC-43 has no V6, E5 or E6 |
| UC-44 Sign up | `synchronisation/uc_44_sign_up.feature` | 21: the main flow, V2 to V8, E1 to E7 and E10 to E15, since UC-44 has no V1, E8 or E9 |
| UC-45 Converse on a sequence | `annotation/uc_45_converse_on_a_sequence.feature` | 16: the main flow, V1 to V9 and E1 to E6 |

UC-43 is a CRUDL use case like UC-12 and UC-13, so its four basic paths and its listing take the tags `@flow-main-create` to `@flow-main-list`.

## Seven use cases of models, surveys and people follow the same form

The QA agent wrote the Gherkin files of UC-30 to UC-36 in the same form, one scenario per flow. Models and datasets owns most operations of UC-30 to UC-34, the Field register those of UC-35 and Synchronisation and membership those of UC-36, so each file sits in that module's folder. The following table gives each file and the flows it covers:

| Use case | File | Scenarios and flows |
| --- | --- | --- |
| UC-30 Read the training results | `models/uc_30_read_the_training_results.feature` | 8: the main flow, V1 to V4 and E1 to E3 |
| UC-31 Compare the training results | `models/uc_31_compare_the_training_results.feature` | 8: the main flow, V1 to V3 and E1 to E4 |
| UC-32 Run the evaluation | `models/uc_32_run_the_evaluation.feature` | 19: the main flow, V1 to V5, E1 to E7, E9 and E11 to E15, since UC-32 has no E8 or E10 |
| UC-33 Run inference | `models/uc_33_run_inference.feature` | 20: the main flow, V1 to V3, V5 to V7 and E1 to E13, since UC-33 has no V4 |
| UC-34 Trigger retraining | `models/uc_34_trigger_retraining.feature` | 7: the main flow, V1 to V3 and E1 to E3 |
| UC-35 Manage surveys | `field_register/uc_35_manage_surveys.feature` | 13: the four basic paths and the listing, V1 to V3 and E1 to E5 |
| UC-36 Manage people | `synchronisation/uc_36_manage_people.feature` | 28: the four basic paths and the listing, V1 to V12, E1 to E3, E5 to E9 and E11 to E13, since UC-36 has no E4 or E10 |

UC-35 and UC-36 are CRUDL use cases, so each splits its main flow into the four basic paths and the listing, tagged as UC-12 and UC-13 are. When a Then step speaks of a set, such as earlier answers or protected stations, a Given or a When of the same scenario creates one named member of it. The step checks that member by name, so that a wrong result fails it. For example, the Retrieve path of UC-35 protects station LOM21 in a Given, and its Then step checks that the expert's area places LOM21 at its generalised position of about 11 km.

## Step definitions bind each step to the operations it calls

Each feature file has a table beside its test module under `tests/acceptance/steps/`. A row names one Gherkin step, the use-case steps it realises, such as `main.3` or `UC-07 V5.1:discard_assignment_answers`, and the operations that the design's map names for those steps. A person writes which step realises which use-case step in `tools/scenario_steps/realises/uc_NN.json`. A step that performs an act of another use case realises that use case's step, such as `UC-16 main.3` for an expert's answer. The command `python -m tools.scenario_steps --design <design folder>` then writes each table and test module, and exits 1 on any input that breaks its rules.

The following rules hold for every step, in `tests/acceptance/steps/scenario.py` ([D-1047](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code)):

1. A scenario is a [pending test](#background) while an operation of its rows keeps its [skeleton body](code-layout.md#background). Any step that reaches a skeleton body reports pending too, whether it arranges, acts or reads ([D-1114](decisions.md#how-the-coding-runs)).
2. A step with a row calls each operation of its row through the module's service.
3. A Then step names queries only, holds, and leaves the state as it found it.
4. Each operation that the map names for a scenario's own flow is called by one of its steps, or its input states why the scenario never calls it.

The coder of a use case's operations writes its scenario binding, `tests/scenario_bindings/<package>/uc_NN.py`, with `open_world(folder)`. That function returns a context manager of a world with `given`, `when`, `then` and `snapshot`. The binding sits outside the protected folders, while the steps, their operations and the rules stay inside them. The following table gives each feature file with its rows and the binding its coders write:

| Use case | Feature file | Steps with a row | Binding to write |
| --- | --- | --- | --- |
| UC-01 Take a batch | `annotation/uc_01_take_a_batch.feature` | 32, calling 7 operations | `tests/scenario_bindings/annotation/uc_01.py` |
| UC-02 Annotate sequence | `annotation/uc_02_annotate_sequence.feature` | 123, calling 56 operations | `tests/scenario_bindings/annotation/uc_02.py` |
| UC-05 Hand back a batch | `annotation/uc_05_hand_back_a_batch.feature` | 36, calling 15 operations | `tests/scenario_bindings/annotation/uc_05.py` |
| UC-06 Partition sequences into batches | `annotation/uc_06_partition_sequences_into_batches.feature` | 91, calling 32 operations | `tests/scenario_bindings/annotation/uc_06.py` |
| UC-07 Assign batch | `annotation/uc_07_assign_batch.feature` | 56, calling 32 operations | `tests/scenario_bindings/annotation/uc_07.py` |
| UC-08 Generate dataset | `models/uc_08_generate_dataset.feature` | 61, calling 14 operations | `tests/scenario_bindings/models/uc_08.py` |
| UC-09 Measure inter-observer agreement | `annotation/uc_09_measure_inter_observer_agreement.feature` | 22, calling 6 operations | `tests/scenario_bindings/annotation/uc_09.py` |
| UC-10 Synchronise | `synchronisation/uc_10_synchronise.feature` | 127, calling 15 operations | `tests/scenario_bindings/synchronisation/uc_10.py` |
| UC-11 Export the dataset | `publication/uc_11_export_the_dataset.feature` | 39, calling 15 operations | `tests/scenario_bindings/publication/uc_11.py` |
| UC-12 Manage cameras | `field_register/uc_12_manage_cameras.feature` | 223, calling 36 operations | `tests/scenario_bindings/field_register/uc_12.py` |
| UC-13 Manage deployments | `field_register/uc_13_manage_deployments.feature` | 277, calling 52 operations | `tests/scenario_bindings/field_register/uc_13.py` |
| UC-14 Import media | `media/uc_14_import_media.feature` | 87, calling 44 operations | `tests/scenario_bindings/media/uc_14.py` |
| UC-15 Back up media | `media/uc_15_back_up_media.feature` | 154, calling 27 operations | `tests/scenario_bindings/media/uc_15.py` |
| UC-16 Review sequence | `annotation/uc_16_review_sequence.feature` | 61, calling 24 operations | `tests/scenario_bindings/annotation/uc_16.py` |
| UC-18 Correct a final record | `annotation/uc_18_correct_a_final_record.feature` | 117, calling 16 operations | `tests/scenario_bindings/annotation/uc_18.py` |
| UC-19 Escalate a sequence | `annotation/uc_19_escalate_a_sequence.feature` | 106, calling 21 operations | `tests/scenario_bindings/annotation/uc_19.py` |
| UC-20 Prioritise sequences for annotation | `annotation/uc_20_prioritise_sequences_for_annotation.feature` | 76, calling 9 operations | `tests/scenario_bindings/annotation/uc_20.py` |
| UC-21 Analyse observations | `publication/uc_21_analyse_observations.feature` | 150, calling 25 operations | `tests/scenario_bindings/publication/uc_21.py` |
| UC-22 Report sampling effort | `field_register/uc_22_report_sampling_effort.feature` | 17, calling 5 operations | `tests/scenario_bindings/field_register/uc_22.py` |
| UC-23 Compute detection rates | `publication/uc_23_compute_detection_rates.feature` | 21, calling 6 operations | `tests/scenario_bindings/publication/uc_23.py` |
| UC-24 Review the evaluation | `models/uc_24_review_the_evaluation.feature` | 23, calling 9 operations | `tests/scenario_bindings/models/uc_24.py` |
| UC-25 Accept the model | `models/uc_25_accept_the_model.feature` | 58, calling 22 operations | `tests/scenario_bindings/models/uc_25.py` |
| UC-26 Set the current model | `models/uc_26_set_the_current_model.feature` | 50, calling 17 operations | `tests/scenario_bindings/models/uc_26.py` |
| UC-27 Delete model weights | `models/uc_27_delete_model_weights.feature` | 25, calling 9 operations | `tests/scenario_bindings/models/uc_27.py` |
| UC-28 Import an external model | `models/uc_28_import_an_external_model.feature` | 49, calling 18 operations | `tests/scenario_bindings/models/uc_28.py` |
| UC-29 Train the model | `models/uc_29_train_the_model.feature` | 91, calling 30 operations | `tests/scenario_bindings/models/uc_29.py` |
| UC-30 Read the training results | `models/uc_30_read_the_training_results.feature` | 23, calling 5 operations | `tests/scenario_bindings/models/uc_30.py` |
| UC-31 Compare the training results | `models/uc_31_compare_the_training_results.feature` | 14, calling 7 operations | `tests/scenario_bindings/models/uc_31.py` |
| UC-32 Run the evaluation | `models/uc_32_run_the_evaluation.feature` | 63, calling 25 operations | `tests/scenario_bindings/models/uc_32.py` |
| UC-33 Run inference | `models/uc_33_run_inference.feature` | 55, calling 17 operations | `tests/scenario_bindings/models/uc_33.py` |
| UC-34 Trigger retraining | `models/uc_34_trigger_retraining.feature` | 17, calling 10 operations | `tests/scenario_bindings/models/uc_34.py` |
| UC-35 Manage surveys | `field_register/uc_35_manage_surveys.feature` | 45, calling 15 operations | `tests/scenario_bindings/field_register/uc_35.py` |
| UC-36 Manage people | `synchronisation/uc_36_manage_people.feature` | 83, calling 33 operations | `tests/scenario_bindings/synchronisation/uc_36.py` |
| UC-37 Configure the consensus rule | `annotation/uc_37_configure_the_consensus_rule.feature` | 40, calling 10 operations | `tests/scenario_bindings/annotation/uc_37.py` |
| UC-38 Report on dataset versions | `models/uc_38_report_on_dataset_versions.feature` | 6, calling 2 operations | `tests/scenario_bindings/models/uc_38.py` |
| UC-39 Report on evaluations | `models/uc_39_report_on_evaluations.feature` | 14, calling 7 operations | `tests/scenario_bindings/models/uc_39.py` |
| UC-40 Report on inference runs | `models/uc_40_report_on_inference_runs.feature` | 9, calling 4 operations | `tests/scenario_bindings/models/uc_40.py` |
| UC-41 Free space | `media/uc_41_free_space.feature` | 31, calling 5 operations | `tests/scenario_bindings/media/uc_41.py` |
| UC-42 Report on assignments | `annotation/uc_42_report_on_assignments.feature` | 8, calling 4 operations | `tests/scenario_bindings/annotation/uc_42.py` |
| UC-43 Manage observation fields | `annotation/uc_43_manage_observation_fields.feature` | 85, calling 26 operations | `tests/scenario_bindings/annotation/uc_43.py` |
| UC-44 Sign up | `synchronisation/uc_44_sign_up.feature` | 68, calling 21 operations | `tests/scenario_bindings/synchronisation/uc_44.py` |
| UC-45 Converse on a sequence | `annotation/uc_45_converse_on_a_sequence.feature` | 61, calling 24 operations | `tests/scenario_bindings/annotation/uc_45.py` |
| UC-46 Found the organisation | `synchronisation/uc_46_found_the_organisation.feature` | 66, calling 18 operations | `tests/scenario_bindings/synchronisation/uc_46.py` |
| UC-47 Calibrate the consensus rule | `annotation/uc_47_calibrate_the_consensus_rule.feature` | 91, calling 21 operations | `tests/scenario_bindings/annotation/uc_47.py` |
| UC-48 Identify an individual | `annotation/uc_48_identify_an_individual.feature` | 98, calling 28 operations | `tests/scenario_bindings/annotation/uc_48.py` |
| UC-49 Manage the catalogue of individuals | `annotation/uc_49_manage_the_catalogue_of_individuals.feature` | 69, calling 19 operations | `tests/scenario_bindings/annotation/uc_49.py` |
| UC-50 Follow background work | `desktop_shell/uc_50_follow_background_work.feature` | 73, calling 10 operations | `tests/scenario_bindings/desktop_shell/uc_50.py` |
| UC-51 Consult pending work | `desktop_shell/uc_51_consult_pending_work.feature` | 56, calling 10 operations | `tests/scenario_bindings/desktop_shell/uc_51.py` |
| UC-52 Consult sequences | `annotation/uc_52_consult_sequences.feature` | 58, calling 13 operations | `tests/scenario_bindings/annotation/uc_52.py` |

The design's map names operations only for each use case's own steps. The inputs of UC-22 to UC-29 treat three other kinds of step in the following way:

- A Given that tells the state left by another use case has no row, and its binding builds that state.
- A When that is the act of another use case carries that use case's code, so the scenario also waits for that operation. In UC-22 V2, the coordinator takes a deployment out of a survey through `UC-35 main-update.1`.
- An outside event with no operation in the catalog has no row, and the binding plays it through its fakes, such as the stamps that arrive in UC-27 E5.

A request that PACHA refuses before the call has no row either, because the call would break a precondition that the screen assures. In UC-29 V6, PACHA refuses Carla's job kit, so her request calls no `record_hpc_training_run`, and the Then step reads the refusal through `get_job_kit_refusal`.

The inputs of UC-38 to UC-45 add one convention, and UC-43's input uses the exception of rule 4:

- A command that another computer runs in answer to an act sits on the When step of that act, because a Then step calls queries only. In UC-44, the When step of a sign-up also calls `countersign_key_registration`, the stamp that a coordinator's computer puts on the new key.
- UC-43's input lists three operations under the key `unrealised`, each with the reason its scenario never calls it. Its V7 scenario stops at the warning before the coordinator lifts a mark, and its E2 scenario retires a value instead of deleting it.

## Each module's suite takes the shape of its pattern

Learning Domain-Driven Design, Ch. 10, matches the test shape to the pattern of the business logic. Domain models hold their rules in aggregates and value objects, so those are the units and the suite takes a pyramid. Active records spread their logic over the service and record layers, so integration tests weigh most and the suite takes a diamond. Transaction scripts are whole flows, so end-to-end tests weigh most and the suite takes a reversed pyramid. The following table gives the shape and the heaviest tests of each module:

| Module | Pattern | Shape | What weighs most |
| --- | --- | --- | --- |
| BC1 Annotation | Event-sourced domain model | Pyramid | Unit tests of aggregates (a field of a sequence, a batch, an assignment) and of value objects (a rule version). The three-computer digest test of QA-4 and the replay of the consensus rule sit at the top, and pytest-benchmark measures the replay (QA-8). |
| BC2 Synchronisation and membership | Event-sourced domain model | Pyramid | Many random histories on a simulated store with Hypothesis's stateful tests, the same cases through rclone on a local folder, and a small set on Google Drive and OneDrive folders ([D-585](decisions.md#records-and-trust)). pytest-benchmark measures the check of a record file against QA-4. |
| BC3 Models and datasets | Domain model with ports and adapters | Pyramid | Unit tests of a dataset version's draw, an acceptance against its targets and a run's states; integration tests against the real models; a few end-to-end runs on the reference laptop, which check QA-3. pytest-benchmark measures the 30,000 images a day of QA-3. [D-1045](decisions.md#phase-3-domain-modelling-november-2026) has PyTorch train and evaluate and ONNX Runtime run inference, so each accepted model's ONNX export is checked against its PyTorch result. |
| BC4 Field register | Active record | Diamond | Integration tests against the real SQLite and record files, such as an export of the field-register form that rebuilds the deployments of a station. Unit tests and Gherkin scenarios are fewer. |
| BC5 Media | Active record | Diamond | Integration tests of the import pipeline over folders on disk, with one sample file for each format ([D-1048](decisions.md#technology-of-the-modules)) and a season's import stopped at its 90,000th file and resumed (IFR-1). Unit tests and Gherkin scenarios are fewer, and the Rust digests have their own tests ([D-1046](decisions.md#technology-of-the-modules)). |
| BC6 Publication and analysis | Transaction script | Reversed pyramid | End-to-end tests that export a package and validate it (QA-7), and that scan every kind of export for exact coordinates (QA-0). Integration and unit tests are fewer. |
| BC7 Desktop shell | Transaction script | Reversed pyramid | Playwright end-to-end tests, such as a power cut during an import that shows the task interrupted and resumes it on «Reintentar» ([D-577](decisions.md#records-and-trust)). Storybook tests the components, axe their accessibility, and vitest with @testing-library/react the units. |

## Three suites gate every release

Three suites run before every release. Each case of the tampering suite plays one threat of the [threat model](security/threat-model.md) and checks that PACHA defeats it. The thresholds of QA-4 stay provisional until these release tests measure them ([D-605](decisions.md#phase-2-requirements-september-to-november-2026)). The coordinate scan of [QA-0](quality-attributes.md#qa-0-and-the-two-folders) lives in `tools/coordinate_scan.py` and reads the record files, weekly bundles, SQLite files and logs of a folder, such as the store that the synchronisation suite leaves. The following table gives the three suites:

| Suite | What it runs | Decision and reason |
| --- | --- | --- |
| Synchronisation | Three levels: random histories on a simulated store with offline spells, cuts, duplicates, reordering, late, altered and missing files, revoked keys, restored laptops and power cuts; the same cases through rclone on a local folder; a smaller set and a load test on Google Drive and OneDrive folders. Each run checks identical databases, nothing lost and nothing applied twice, on Windows, macOS and Linux. Every scenario of UC-10 is a test, and each failure stays as a regression test. | [D-585](decisions.md#records-and-trust) gates every release on them, so no release ships unless all pass. [D-412](decisions.md#phase-2-requirements-september-to-november-2026) opens every flow with a scenario, which gives each test its source. |
| Tampering | At least 1,000 altered, forged, deleted, reordered, resent and back-dated record files, among them files signed by an unknown or a revoked key. The target is zero tampered files accepted and zero untouched files rejected. Three simulated computers reach the same verdict on every file, and a clock shifted by up to 24 hours changes no verdict. | [D-605](decisions.md#phase-2-requirements-september-to-november-2026) adds the tampering scenario to QA-4, and [D-633](decisions.md#phase-2-requirements-september-to-november-2026) makes each case an exception flow of UC-10. |
| Old records | Files from every earlier release, read through the adapter for each old record-file format that Synchronisation and membership keeps, and through each module's adapters for the old versions of its own record types. | [D-1093](decisions.md#design-points-fixed-before-the-code) has PACHA read records written by an older version, so the release gate tests both levels. |

## The same tests run on three systems

[D-1047](decisions.md#rules-of-the-code) runs the same tests on Windows, macOS and Linux. The macOS tests run a few times a week instead of on every change, the pace that the private repository's 190 macOS minutes a month allowed ([D-1065](decisions.md#repository-release-and-documents)). The repository has been public since 1 December 2026, so these runs cost nothing, yet the pace stays until the Python suite passes on Windows and on macOS ([ADR-0044](adr/0044-make-the-repository-public.md)). [D-1104](decisions.md#repository-release-and-documents) builds every installer on GitHub's machines. A candidate tag's installers take about 65 minutes, 15 on Linux and 25 each on Windows and macOS.

The workflow `.github/workflows/systems.yml` runs the Python suite on Windows every third night and on macOS every sixth, and a person can start either by hand. Both jobs install rclone v1.76.0, the version of the node's container, through `tools/installer_parts.py`, which checks the archive's SHA-256. The tests of the cloud store run that program ([D-263](decisions.md#privacy-and-storage)). The tests of the network drive run on Windows as on Linux, with a test's folder under «C:\Users» as the drive. Neither job installs FFmpeg, because no test runs FFmpeg's programs and PyAV's wheel carries FFmpeg's libraries. Both jobs skip the benchmarks, since a shared machine's timings vary, and the node measures the budgets instead ([D-1119](decisions.md#rules-of-the-code)).

The macOS job stops at 20 minutes. Its run of 27 November 2026 took 12 minutes 35 seconds against a former limit of 15, and the suite grows with each task. The Windows job stops at 120 minutes, where it stopped at 30 before. The scheduled run of 1 December 2026 was cancelled at that limit, and a run of 3 December 2026 on four cores took 1 hour 2 minutes, since a test takes about six times as long there as on the node. A job that reaches its limit is cancelled: it spends its minutes and gives no result. The Windows run lists each test as it ends, so a cancelled run still names the failed tests, and a finished run prints one line for each failed test and the slowest 60 tests.

Every warning fails its test, with two exceptions that `filterwarnings` in `pyproject.toml` names. PyTorch warns once per process when a Mac's only graphics lack Metal 2.0, as GitHub's virtual Macs do. The worker never trains on Apple's graphics, so the suite ignores that warning, and `tests/unit/support/test_warning_filters.py` checks that a warning about another Metal version still fails. pytest warns «(rm_rf) error removing» when two runs on one computer delete the same old folder, and [repository-layout.md](repository-layout.md#scriptschecksh-runs-the-pull-request-checks-at-once-and-the-timed-ones-alone) says why the suite ignores that warning too.

A test passes on Windows when it avoids the following:

| A test avoids | Why it fails on Windows | What to write instead |
| --- | --- | --- |
| A Linux path in a comparison | `Path` writes «\\» between names, so a path of another system differs. | Give the pure path class of that system: `PurePosixPath("/data/pacha")` in `test_os_disk_lock.py`. Write a path in a message with `as_posix()`, as the scan of the worker's imports in `test_worker_messages.py` and the check for a missing decision history in `tools/docs_rules.py` do. |
| A backslash that a program reads as an escape | OpenSSL reads a backslash in its configuration as an escape, so the local notary in `tests/support/synchronisation.py` answered status 500. `shlex.split` drops a backslash from an unquoted command. | Write the path with `as_posix()` in the notary's configuration and join a command with `shlex.join`. |
| A name that Windows refuses | A folder cannot hold «?» or «:», and a folder named after a device, such as «NUL», never appears in a listing. | Keep the case that Windows holds, such as `data #%`, and skip only the other. A generated name leaves out the device names, as in `test_network_drive_rclone.py`. |
| A mode bit | Windows keeps no executable bit, and `chmod(0)` blocks nothing. | Test the executable bit off Windows, and deny a listing with `refusing_to_list` of `tests/support/closed_folders.py`, which calls `icacls` on Windows. |
| A call that Windows lacks | `signal.SIGHUP` and `fcntl` raise at import. | Assert the system at the top of the module and list the module in `collect_ignore` of its folder's `conftest.py`. |
| Paths sorted as `Path` objects | Windows compares two paths without regard to case, so `register.sqlite3` comes before `ST22.txt` there and after it elsewhere. | Sort by `path.parts`, as `tools/coordinate_scan.py` does. |
| A store at the root «/» | Windows reads «/» as the root of the current drive only, so rclone there reaches no path that starts with a drive, such as «C:/Users/…». | Compose `SignedInStore`, which calls rclone at the root of each drive, as `test_network_drive_rclone.py` does. |
| A program found by its bare name | Windows finds a program by the extension that PATHEXT lists. | Name the file `rclone.exe` there. |
| The system's own time-zone database | Windows holds none, so `st.timezones()` finds no «UTC». | The dev group installs `tzdata` through `hypothesis[zoneinfo]`. |

Skip a test on Windows only when Windows lacks what the test checks, and write the reason on the same line.

## Rules for writing a test

The following rules apply to every test:

1. Arrange, act, assert and clean up (C18 of [D-1066](decisions.md#rules-of-the-code), Robust Python, Ch. 21).
2. Give each outside service a protocol, so tests plug in fakes (C12 of [D-1066](decisions.md#rules-of-the-code)).
3. Write test names and Gherkin scenarios in channel 2 of the writing directive, because a person reads them ([D-1063](decisions.md#rules-of-the-code), the coding brief).
4. Give each scenario its use case and flow as tags, such as `@UC-46 @flow-E2`; each path of a main flow takes its own tag, such as `@flow-main-create` ([D-1047](decisions.md#rules-of-the-code)).
5. Silence no check without a reason in words on the same line (section 2 of the coding rules).
6. A test of the window waits for what an answer of the core shows, with `findBy…` or `waitFor` of Testing Library, and each of these waits looks again for up to 10 s (rule 10). No test uses a sleep, a retry or a longer limit written into the test itself ([D-1119](decisions.md#rules-of-the-code)). A component test calls none of vitest's own waits, `vi.waitFor`, `vi.waitUntil` and `expect.poll`, because vitest ends each of them after 1 s. ESLint refuses the three in the tests of `window/src/renderer`. The test `tests/unit/architecture/test_journeys_set_no_retry_and_no_sleep.py` fails when a journey file sets retries or calls `waitForTimeout`, or when `window/playwright.config.ts` stops setting zero retries. The following three longer limits hold, each in a named constant with its reason:
   - Rule 10 gives the whole of each component test and story 20 s, in `COMPONENT_TEST_LIMIT_MS` of `window/src/renderer/testing/time-limits.ts`.
   - A journey that starts the built window or the installed program may give that start a longer limit, because no condition there ends sooner. In `window/e2e/smoke.spec.ts`, `JOURNEY_LIMIT_MS` gives each journey 120 s, and each wait for its window the same. In `window/e2e/installed-app.spec.ts`, `CORE_START_MS` gives the installed core 60 s for its first answer, and the journey three times that, 180 s.
   - A journey that drives the window on a running core may give longer limits to its waits and to itself, because an act there may travel through rclone and two notaries. In `window/e2e/main-journey.spec.ts`, `CORE_WORK_MS` gives each wait for the core 120 s and `JOURNEY_LIMIT_MS` gives each journey 600 s, while `ANSWER_LIMIT_MS` of `journey-world.ts` gives each answer of its program 300 s. In `window/e2e/core-journey.spec.ts`, `CORE_WORK_MS` gives each wait for the core 120 s and `JOURNEY_LIMIT_MS` gives each journey 900 s. `REACHABLE_MS` of `window/e2e/hands.ts` gives a control 120 s to become enabled. In `window/e2e/keyboard-founding.ts`, `CORE_START_MS` and `FOUNDING_MS` give the core's start and the founding 120 s each, and `CORE_READY_MS` gives each wait for a screen of the core 30 s. `JOURNEY_LIMIT_MS` gives the journey of `signed-in-person.spec.ts` 240 s and the journey of `interrupted-work.spec.ts`, which starts PACHA twice, 360 s.

   A wait or a press that comes too early fails on a loaded computer. The following two rules prevent both ([D-1119](decisions.md#rules-of-the-code)):

   - A journey of `window/e2e/smoke.spec.ts` that reads the screen takes its page from `shownPage`, which waits until PACHA's window shows and the page holds its main region. The window can show before React has drawn anything, so each wait has the journey's 120 s. On 31 December 2026, the loaded node took more than 5 s to draw the navigation, and the first `expect` of a journey failed.
   - A [story](screens/design-system.md#background) whose control can show while it is disabled waits with `waitFor` until the control is enabled, and only then presses it, because a press on a disabled control does nothing. For example, «Aceptar la partición» shows before the proposal and stays disabled until the proposal arrives, so `accept` in `Batches.stories.tsx` waits in between. Until 1 January 2027, `accept` pressed at once, and a story such as «lapsed» never reached its state when that press came before the proposal.
7. A test that needs rclone's daemon running starts it with the product's limit of 30 s, so it fails where a person's start would fail; only a test of a failed start sets a limit of its own. The planner chose this rule, and may reopen it ([D-1114](decisions.md#how-the-coding-runs)).
8. Write each test so that CodeQL finds no alert in it, because CodeQL reads the tests as it reads the core. A test that checks a URL parses it and compares the host, as `test_storage_guide.py` does for the Azure pages. A fake that protects a password derives its form with PBKDF2, as `FakeBackupDestination.keep_password` in `tests/support/backup_places.py` does. The rule follows CodeQL's advice for its two queries: parse a URL before checking its host, and hash a password with a computationally expensive function.
9. When a fast-check property of the window fails on a branch that touched none of its code, report the failure and leave the code and the property as they are. The failure prints its seed and path, which `fc.assert(property, { seed, path })` replays. Name the property, its seed and its path in the pull request, so that the failure becomes an issue for the team of the property's module ([D-1119](decisions.md#rules-of-the-code)). The fix of that issue goes into the code, asserts the found input as an example and never narrows the drawn values. A property that looks wrong is reported in the same way and stays unchanged. Two faults of this kind, fixed under their own issue in December 2026, failed about one run of the window's tests in 700, while each run still drew a fresh seed: `shareOf` with two infinities and `coreOrigin` with port 80.
10. The whole of a component test or a story of the window may take 20 s, and each of its waits 10 s ([D-1119](decisions.md#rules-of-the-code)). `window/src/renderer/testing/time-limits.ts` holds both limits, `COMPONENT_TEST_LIMIT_MS` and `COMPONENT_WAIT_LIMIT_MS`, so a new test names none. A wait for something that must not show is the exception: it runs to its end in every run, so it names a short limit, such as 100 ms. `window/vitest.config.ts` gives the first to the projects `components` and `storybook`, and `window/vitest.setup.ts` and `window/.storybook/preview.tsx` give the second to Testing Library. `time-limits.test.ts`, beside the constants, and `window/scripts/story-limit.test.ts` fail when a limit changes. Only the property of `ChoiceChips` in `Forms.test.tsx` has a longer limit, 30 s, in a named constant with its reason. When a test times out, read that failure first: vitest starts the next test while the cut test still acts, and its late keys can fail the next test too.

    The whole test has 20 s because the node's parallel checks run a test from two to more than ten times slower than alone. On 24 December 2026, vitest's default of 5 s cut correct tests in at least eight runs of the checks. After the first cuts, seven files took a limit of 20 s of their own. The planner decided to set one limit for the whole project at the next cut, and may reopen the choice ([D-1114](decisions.md#how-the-coding-runs)). Three runs of that evening then cut four more tests, each of which takes less than 1 s alone. The run of 22:38 cut one in `Individuals.test.tsx`, the run of 23:21 one in `EndBatch.test.tsx` and one in `Home.test.tsx`, and the run of 23:45 one in `ReviewScreen.test.tsx`.

    Each wait has 10 s because Testing Library's default of 1 s failed correct tests on the loaded node. From 30 December 2026 to 1 January 2027, 16 runs of the coding agents lost a wait that way. Seven test files then ran four times at once on two processors: with 1 s, one file failed in two of its four runs, and with 10 s, none of the 28 runs failed. A wait ends as soon as its condition holds, so a correct test takes no longer. A wait that fails ends at half of the test's 20 s, so the report names what did not show. The cost is that a screen that became slow still passes these tests. The arbiter chose this limit and may reopen it ([D-1114](decisions.md#how-the-coding-runs)).

    Before the limit of 20 s, a file with a slow test named 20 s itself, in most files through a constant `WALK`. A file that still names its own 20 s needs no change, and a new group names no limit. Sixteen waits still name 4 to 12 s, twelve in `Proposals.test.tsx` and four in `Recompute.test.tsx`. Each of them waits for something that the canvas does on a timer, so rule 12 gives the repair, fake timers. Fifteen of the sixteen name less than 10 s, so they end earlier than a wait that names no limit.
11. Each fast-check property of the window draws from its run's seed, as Hypothesis's profiles set the core's draws ([D-1119](decisions.md#rules-of-the-code)). The pull-request checks leave `PACHA_FAST_CHECK_SEED` unset, so every property there draws from the fixed seed 1119, and a pull request's verdict depends on its change alone. The nightly run sets the variable to its first seed, so each night draws other values, and a failure prints that seed for rule 9. Only the seed changes, so no property runs fewer cases. `window/vitest.seed.ts` sets the seed before each test file of the projects `node` and `components` through `window/scripts/fast-check-seed.ts`, and it fails the run when the variable holds anything but a whole number. The planner chose these seeds and may reopen the choice ([D-1114](decisions.md#how-the-coding-runs)).
12. The function `renderWithAnswers`, from `window/src/renderer/testing/render-with-answers.ts`, opens a screen and ends once the fake core's answers are on screen. The function renders inside React's `act`, which has no time limit, so a test then reads the screen with `getBy…`, without a wait ([D-1119](decisions.md#rules-of-the-code)). A new file does not need the function to win time, because each wait has 10 s (rule 10).

    The files that use the function keep it. They date from the time when a wait had 1 s. A test file's first render of a screen costs about three to five times a later one, because Node.js loads the modules, the JavaScript engine compiles the code and jsdom builds its style and selector engines. On the node's parallel checks, that cost took the first wait past 1 s in files such as `Calibration.test.tsx` and `ReviewScreen.test.tsx`, and later openings failed too, such as those of `Batches.test.tsx`. Most of these files call the function in every test, and the first test that reads an answer uses `getBy…`, so that test fails if a timed opening returns. `ReviewDoubtfulField.test.tsx` calls it once in `beforeAll`.

    The function also takes a change in the middle of a test, after which the screen reads several operations and renders at each answer. Such a change is a click, for example the one that opens the canvas in `StartToAnnotate.test.tsx`, or an announcement, the core's message that one of its lists changed. With five runs to a processor, the wait after that click took up to 1.4 s, and a wait for the notice after an announcement in `Changes.test.tsx` took up to 1.7 s. There `announceNotices` announces a change of the list of notices inside `renderWithAnswers`. The first test that calls it reads the notice with `getBy…`, so it fails if a timed wait returns.

    A test that waits for a screen's heartbeat, a call that the screen repeats on a timer, runs on fake timers. A real heartbeat of 20 ms brings the next update before a loaded machine has rendered the last one, so `act` does not end and vitest cuts the test at its limit of 20 s. The tests of the lock's heartbeat in `Batches.test.tsx` and `Batches.rules.test.tsx` therefore call `vi.useFakeTimers({ shouldAdvanceTime: true })`, keep the application's heartbeat of 5 s and move the time on with their function `pass`. The arbiter, the agent that rules on a point that a task cannot decide by itself, chose this part of the rule and may reopen it ([D-1114](decisions.md#how-the-coding-runs)).
13. A test that runs a function of `scripts/check.sh` sets or removes each variable that configures the function, because a test inherits the variables of the run around it. For example, `_run` in `tests/integration/checks/test_check_docs_rules.py` removes `PACHA_PR_BODY_FILE` and sets it only for a case that names a body file. The arbiter chose this rule and may reopen it ([D-1114](decisions.md#how-the-coding-runs)).
14. A journey that sets the focus itself, such as to press the first Tab, first waits for the last move of the focus that the screen makes by itself. For example, the founder's journey in `window/e2e/signed-in-person.spec.ts` presses Tab only once the heading «Elige tu próximo lote» holds the focus. The screen moves the focus there when the core refuses the founder's list of batches, so that a screen reader announces the page ([D-1106](decisions.md#rules-of-the-code)). The arbiter chose this rule too and may reopen it ([D-1114](decisions.md#how-the-coding-runs)).
15. A Python test changes no value that outlives it, since a later run in the same process meets the changed value ([D-1119](decisions.md#rules-of-the-code)). pytest keeps the values of a parametrized case for the whole process, so give the case a tuple, or let the test work on a copy. On 23 December 2026, one test of `test_store_changes.py` emptied its case's list. mutmut then ran every test twice in one process, so the second run of that test failed, and the night tested no mutant.
16. After an answer of the core opens a card, a test of the window waits until the card's heading holds the focus, as `see` in `SignUp.test.tsx` does. Only then does the test read, type or press. React draws a card before it runs the card's effects, such as the move of the focus ([D-1106](decisions.md#rules-of-the-code)), and on a loaded machine `findBy…` ends in between. A wait also names something that only the awaited step brings ([D-1119](decisions.md#rules-of-the-code)). The test of the saved version in `DatasetVersions.test.tsx` therefore waits for the third read of the deployments, because the list and the preview made the first two. To find a test that goes on too early, load a script with `NODE_OPTIONS=--require` that stops the process for 2 ms after each timer of 0 ms that Testing Library sets. The arbiter chose this rule and may reopen it ([D-1114](decisions.md#how-the-coding-runs)).
17. An export, like other long work, runs on a thread of its own and hands each write back to the core's thread as a step ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A test that goes on after such a step learns from an answer of the local API that the step has ended ([D-1119](decisions.md#rules-of-the-code)). The core's thread runs one step or call at a time, so its answer comes after the whole step, while a module's file shows a write as soon as SQLite commits it. For example, an export learns of a cancel just after the shell's file counts the copied photo, so `_wait_for` in `test_core_export.py` asks the core with `list_background_tasks`. Until 25 December 2026, the test read the file instead, and on the loaded node the test sometimes let the export go on too early and failed.
18. A test that reads a module's file while a core runs reads it with `FoundedCore.rows` of `tests/support/founded_core.py`, or first asks the core with a query ([D-1119](decisions.md#rules-of-the-code)). An act's exchange goes on after the act's answer, and it hands each module once more the records that still wait for their stamps, each in a transaction of its own (C52 of [D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). For some milliseconds, the file therefore shows an earlier state, such as a camera without the comment that the act gave it. A query runs on the core's thread once the exchange has ended, so the file is complete when the answer comes. On 31 December 2026, a test of `test_core_undecided_acts.py` read the file in between and failed on the loaded node.

    Three methods of `FoundedCore` read at once. `waiting` and `undecided` count in the outbox, because a test checks with them what an act had left there when its answer came. `log` reads the exchange log, which a test also reads once the core has closed. The row of a running exchange counts no sent file yet, so a test that needs the row of an act's own exchange first ticks or asks the core.
19. A journey that takes the focus away before a picture first waits for the last move of the focus that the screen makes by itself ([D-1119](decisions.md#rules-of-the-code)). A closed dialog gives the focus back, and a new tab or heading takes the focus, some milliseconds after the text that proves the state shows. When the journey takes the focus away in between, the control receives the focus afterwards, and its focus ring stays in the picture. `LAST_FOCUS` in `window/e2e/card-media.spec.ts` therefore names the control that takes the focus last in each such state, and `rest` waits for that control. On 31 December 2026, such a ring of 606 pixels failed the state «moved» at 1024 px on the loaded node. The ring alone stays under the limit of 0.1%, but the [baseline](screens/design-system.md#background) still lacked the avatar of the icon rail, which made another 699 pixels.
20. A journey scans its page for accessibility with `scanAccessibility` of `window/e2e/axe-scan.ts`, never with the builder of @axe-core/playwright ([D-1106](decisions.md#rules-of-the-code), [D-1119](decisions.md#rules-of-the-code)). By default, the builder opens a second, blank page for axe's last step. On 31 December 2026, two scans of `conversation.spec.ts` on the loaded node never received that page's answer, so both journeys ran out of their 30 s. `scanAccessibility` checks the same rules and runs every step inside the scanned page. ESLint refuses an import of the builder in every other file of `window/e2e`.

    A scan inside the page leaves out an `iframe` of another origin, that is, a page from elsewhere shown inside the screen. No screen of PACHA holds an `iframe`. A screen that gains one from another origin needs a second scan, for that `iframe`.

## The boundaries between the parts have contract tests

The tests under `tests/contracts/` check each boundary that two tasks build apart, so a change on one side fails before the other side meets it. The following table gives each boundary, its file under `tests/contracts/` and what fails it:

| Boundary | File | What fails the test | Pending until | Decisions |
| --- | --- | --- | --- | --- |
| Window and local API | `interface/test_local_api_contract.py` | A committed OpenAPI document that differs from a fresh one; a path that the window's types lack; an address named after no operation. An operation without exactly one address, with one method and the operation's name as its `operationId`. | The local API serves its first operation, so the 684 address tests run together. | S1 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1050](decisions.md#technology-of-the-modules) |
| Core and models worker | `worker/test_worker_messages.py` | A job sheet, or an argument or answer of `WorkerPort`, that reads back different from strict JSON. A database library that any module of the worker's package imports, `__main__.py` and imports inside functions included, or that loading those modules brings in. | The package `pacha_worker` exists, for the database test only. | [D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1050](decisions.md#technology-of-the-modules), S3 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Core and Rust loops | `rust/test_rust_loops_contract.py` | A loop of `rust/pacha_loops.pyi` that takes anything but bytes, numbers and their sequences, or returns anything but a list or tuple of them. A database crate in a lock file or missing from cargo-deny's bans. | Never pending. | [D-1046](decisions.md#technology-of-the-modules) |
| Modules and shared kernel | `architecture/test_import_contracts.py` | A layers contract other than the local API over the seven independent modules over the kernel, an ignored import, or an import that breaks the contract. | Never pending. | C14 of [D-1066](decisions.md#rules-of-the-code), [D-1038](decisions.md#technology-of-the-modules) |
| Each module's SQLite file | `architecture/test_database_openings.py`, `architecture/guards.py` | A database library outside the modules and the kernel. A view that opens a file without a literal `mode=ro` URI and `uri=True`, or that reaches a driver or its `connect` under another name. A guard's refusal in any test, which the paragraph below lists. | Never pending. | [D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1038](decisions.md#technology-of-the-modules) |

The guards in `architecture/guards.py` act in every test, because `tests/conftest.py` loads them as a plugin. A guard raises PermissionError at the line that breaks one of the following rules:

- A view opens a file so that it could write it, itself or through a kernel helper that it calls.
- A second module opens for writing a file that another module writes.
- A module reads another module's file without the views.
- Any code binds a port other than 0, since two parallel tests could want the same port ([D-1119](decisions.md#rules-of-the-code)).

Python's audit hooks report each socket bind and each opening of a SQLite file, those of SQLCipher and Peewee included. APSW opens files without that report, so `tests/unit/architecture/test_one_place_opens_sqlite.py` refuses its import. The same test refuses every other opening outside the lock ([D-880](decisions.md#phase-2-requirements-september-to-november-2026)), and every alias or derived class that would hide one. No guard sees a file that DuckDB opens, so the test lets `shared_kernel/copied_tables.py` alone import DuckDB. The session of that file works in memory, and DuckDB refuses it every file of the computer.

The design leaves three points of these boundaries open. The following choices decide them, and the planner may reopen each ([D-1114](decisions.md#how-the-coding-runs)):

- The models worker's Python package is `pacha_worker`, so that the database test finds it.
- An address ends with its operation's name, under any prefix, and its `operationId` is that name, so the window's generated types name each operation as the catalog does.
- A worker message travels as Pydantic's strict JSON, which has no NaN or infinity, so its numbers are finite, inside its maps and sequences too.

## Each test owns its folder, ports, random stream and clock

The fixtures in `tests/support/fixtures.py` keep parallel tests apart, and `tests/conftest.py` loads them for every test ([D-1119](decisions.md#rules-of-the-code)). The following table gives each fixture:

| Fixture | What the test receives |
| --- | --- |
| `data_folder` | An empty folder inside the test's own folder, which `PACHA_DATA_DIR` names. |
| `sqlite_file` | A maker of empty SQLite files in WAL mode, such as `sqlite_file("media")`. |
| `module_files` | A helper that creates a module's file in `data_folder` through the module's own opener and writes rows into it, such as `arrange(Module.MEDIA, "card", {"id": "card-1"})`. Its `owner_file(Module.MEDIA)` gives the file as the views read it. |
| `temporary_folders_unlocked` | No value: it unlocks every file under the temporary folders of the test's worker, with a key from a fake secure store ([D-880](decisions.md#phase-2-requirements-september-to-november-2026)). Every test uses it by itself. |
| `own_secure_store` | No value: it gives every test an empty keyring in memory, in place of the computer's own. A core that starts inside the test keeps the key of its files there. |
| `loopback_socket` | A socket bound on 127.0.0.1, at a port that the system chose. |
| `seeded_random` | A private random stream that repeats with pytest-randomly's seed and the test's identifier. |
| `fake_clock` | A `FakeClock` behind the `TrustedClock` protocol, at an invented instant in UTC, which moves only when the test calls `advance`. Its `mark` sets the mark that `marked_now` gives, Checked by default, and `checks` counts each call of `check`. |
| `computer_key_store`, `client_secret_store` | In-memory fakes behind the `SecretStore` protocols of Synchronisation and membership and of the Field register. |

A test reaches the files of a running core under PACHA's own lock with the following helpers:

- `core_files_unlocked` of `tests/support/core_lock.py` opens the data folder of a core that the test starts, whose key `tests/support/file_keyring.py` keeps in a file beside that folder.
- `contents_in_the_clear` of `tests/support/plain_copies.py` reads every file of a folder with its key. A test that a text never reaches the disk searches there, because the raw bytes of a locked file show no text at all.

`tests/support/` lies outside the protected folders, so a task that needs another fake adds it there, with its unit test in `tests/unit/support/`. `tests/support/media.py` holds `FakeSourceFolder` and `FakeMediaStore`, which keep card folders in memory, and `tests/support/media_samples.py` makes one invented sample of each media format. `MediaWorld.snapshot` digests the rows of Media's file again when SQLite's counts show a change or a transaction is already open, and otherwise gives the digest that `KeptDigest` of `tests/support/kept_digest.py` kept. `tests/support/synchronisation.py` holds the fakes of the outside services of Synchronisation and membership, an in-memory keyring backend, and a notary and a time server on the loopback address, for which `serve_http` of `tests/support/web_server.py` runs the web server; its tests need `rclone` and `openssl` on the PATH. `tests/support/mounted_store.py` lets two computers of a test reach one fake store at two paths, and refuses every path outside a computer's own ([UC-10](use-cases/UC-10.md) E22). A worker message whose constructor refuses some values, such as an empty subject, takes a strategy for the message or for its checked fields in `tests/support/worker_messages.py`, which the contract test draws from first (C9 of [D-1066](decisions.md#rules-of-the-code)).

A test of the event bus takes its fakes from `tests/support/bus.py`: `History` and `Waiting` stand in for the arrived and the waiting records, and the handler `Ledger` writes one row per record with its rank among the arrivals, which `replay` predicts for one replay in arrival order. `UnrankedLedger` stands for a later version of that handler, which keeps no rank, so a test of a changed declaration sees a row that no replay rebuilt. `ListRun` lists each run in the table `work` of `WORK_STATEMENT`, which also holds rows that no record gives, as the Desktop shell's background work does. A test that needs records draws them from `tests/support/records.py`, whose strategy keeps every rule of the envelope, and signs with `signer_for_test`, a fresh Ed25519 key that no secure store holds ([D-580](decisions.md#records-and-trust)).

A test of the Desktop shell opens its file through `shell_in` of `tests/support/desktop_shell.py`, which wires the service and `ShellWork` to a fake clock, a fake disk lock and `FakeReadings`; the contract bindings of the shell use it too. A test of the models worker writes a tiny ONNX detector with `tiny_detector` of `tests/support/detectors.py`, and a module that sends job sheets plugs in `FakeWorker` of `tests/support/worker.py`. The nightly tests read a public detector through `tests/support/public_detector.py`, which downloads it once into `build/public-models` and checks its digest. A test that checks a record file calls the Rust check through `tests/support/record_check.py`, which decodes the check's entries and rebuilds the golden file that the Rust tests read from `rust/tests/fixtures` ([D-1046](decisions.md#technology-of-the-modules)).

The sign-in to Google Drive or OneDrive is the one exception to a port of its own, because every rclone opens its page at port 53682. A test that signs in through a real rclone therefore takes its turn with `alone_at_rclone_page` of `tests/support/web_sign_in.py`, which locks one file in the system's temporary folder. The lock holds between pytest's workers and between two runs on one computer ([D-1119](decisions.md#rules-of-the-code)), and a test waits up to ten minutes for its turn. Up to 16 runs share the page, so a test that starts several cores takes a turn around each sign-in and not for its whole length.

The lock binds the tests alone, while any program can come to hold the port. When a program connects to another one on the same computer, at 127.0.0.1, its connection gets a port of its own from the system. Linux takes that port from 32768 to 60999 by default, and 53682 lies in that range. While the connection has the port, rclone opens no page, and Linux may keep the port for one more minute after the connection closed. With the port held in this way, the same ten sign-in tests failed that had failed once on main on 27 December 2026.

A turn therefore starts only once rclone has opened its page and closed a visit to it. For one minute after that visit, Linux gives the port to no outgoing connection, so the port stays free for the test's own sign-in. A turn waits up to four minutes for rclone's page and then fails, with the error of rclone's last try as the cause. rclone itself tries the port, because the guards in `architecture/guards.py` refuse a test that binds a fixed port ([D-1119](decisions.md#rules-of-the-code)).

`tests/support/web_sign_in.py` also holds `SignInWorld`, a fake rclone, person and storage for the tests that need no real one, and `StorageServers`, which answers `requests` in the storages' place.

`tests/support/rclones.py` notes each rclone that PACHA starts during a test, so that a test can end one and count the starts. A test ends an rclone only through the handle that this module keeps, and never by the program's name, because other runs of the tests start rclone on the same computer.

The [packed core](contributing.md#background) may carry no library under the GPL ([TC-2](quality-attributes.md#technical-constraints-fix-how-pacha-runs-and-stores-data)), so `tests/integration/installer/test_packed_core.py` searches its folder for the file name of one. That test runs only inside `scripts/installer.sh`. The rule for the names therefore lies in `names_gpl_library` of `tests/support/packed_core.py`, and `tests/unit/support/test_packed_core_names.py` checks the rule on every pull request. The rule finds `libpostproc.so.58`, `postproc-58.dll` and `libx264.so.164`. It passes a name in which a letter follows the library's name, such as `postprocess.cpython-312-x86_64-linux-gnu.so`, a module of chardet under the 0BSD licence.

A journey that opens a [story](screens/design-system.md#background) reads the built Storybook through a Playwright route, so no request of the story reaches the network ([D-1119](decisions.md#rules-of-the-code)). Chromium fails every request in flight with `ERR_NETWORK_CHANGED` when a network interface of the computer appears or goes away. On the node, other jobs' containers add or remove a network interface about once a minute. A story served from 127.0.0.1 then lost a file, and its journey waited out its limit of 30 s. `routeToBuild` in `window/e2e/storybook.ts` sets the route on the browser context of each test and answers each request from the build's folder. `window/e2e/storybook-route.spec.ts` checks the route: a story reaches no server, and no path outside the build gets a file.

`window/e2e/english-shell.spec.ts` also opens each story titled `Shell/` in English at 1024 px, through `window/e2e/english.ts` ([the arbiter's ruling of 30 December 2026](decisions.md#how-the-coding-runs)). A story fails when English cuts a text that Spanish shows whole, when the page scrolls sideways, when its play stops early or when it does not render. The width and the height count apart, so a screen that scrolls down in both languages still fails when it scrolls sideways in English alone. A cut placeholder of a one-line field passes, so a reviewer looks for one by eye. A spec may name a story file whose plays may stop early, with its reason.

When a screen leaves a state by itself, a test of the window that reads this state holds the answer that ends it ([D-1119](decisions.md#rules-of-the-code)). For example, while the cloud store has not confirmed a take, a banner says so above the list of batches, and the screen reads the result again after a wait ([UC-01](use-cases/UC-01.md) E9). Two tests set that wait to 5 ms, and on the loaded node the next answer removed the banner before the tests had read it. Both tests now call `holdLastTakeResult` of `BatchesCore`, the screen's fake core, and release the answer once they have read the banner. To find such a test, load a script with `NODE_OPTIONS=--require` that makes each 0 ms timer of Testing Library 10 ms late.

## A test or a journey gives the running core its drive, notaries and time

The core that `serve` starts reaches four outside services through `OutsideServices` in `src/pacha/local_api/outside.py`, and the pull-request checks reach no network ([D-1119](decisions.md#rules-of-the-code)). The following table gives how a test that calls `serve` and a journey that starts `python -m pacha.local_api` replace each service:

| Service | A test that calls `serve` | A journey |
| --- | --- | --- |
| Network drive | `PACHA_NETWORK_DRIVES` names folders of the test, which `SystemNetworkDrives` lists instead of the system's mounts. | The same variable. |
| Notaries | `OutsideServices.notaries` lists the notaries that `local_notary` runs with OpenSSL. A record file needs two stamps, so the test runs two. | `PACHA_TEST_SERVICES` names a JSON file whose `notaries` give each notary's name, address and root certificate file. |
| Time source | `OutsideServices.time` holds a `FakeServerTime` or a time server of `ntp_server`. | The same file's `time_servers`, each written «host:port». |
| rclone | `OutsideServices.rclone` names the program on the PATH; `NO_OUTSIDE` gives none, and every call to the store then fails. | `PACHA_RCLONE` names the program, or the PATH gives it. |

A journey's file looks like `{"notaries": [{"name": "Test notary A", "address": "http://127.0.0.1:41234/", "root": "a/root.pem"}], "time_servers": ["127.0.0.1:41235"]}`, and a service that the file leaves out keeps the release's value. Only a core that runs from the source reads the file: the installers carry the packed core alone (C46 to C48 of [D-1075](decisions.md#repository-release-and-documents)), and PyInstaller marks it as frozen, so no setting of an installed PACHA replaces a notary or a time source. `served_core` in `tests/support/outside.py` runs `serve` on a thread and gives the core's address, and `tests/integration/local_api/test_running_core.py` founds, synchronises and restarts through it. `test_running_core.py` also starts the core with a bundled rclone that is missing, that may not run or that ends at once, and the core still answers.

A journey of the window that needs a running core starts `python -m tests.support.journey_core <folder>` in place of the window's own start. The program starts a network drive, two notaries and a time server that states the present, all in the journey's folder. The program names them in the variables above and gives the core the keyring of `tests/support/file_keyring.py`. That keyring keeps the keys in a file beside the core's data folder, so they outlive a restart of the core, as in a computer's secure store. The program then runs the core's own entry, so the journey writes the launch key on the standard input and reads the port from the standard output.

Electron starts no core outside an installation, so `e2e/running-core.ts` replaces the handler of the bridge's channel in the main process with a relay that sends each call to that core with the key. `e2e/signed-in-person.spec.ts`, `e2e/interrupted-work.spec.ts`, the main journey and the core journey share that relay. Between its two openings, `e2e/interrupted-work.spec.ts` runs `python -m tests.support.interrupted_import <folder> <person>`, which lists a card import as under way, as a power cut leaves it. `tests/integration/local_api/test_journey_core.py` checks the services, the time server and a founding through the program. Each of these journeys skips where `uv`, `rclone` or `openssl` is missing.

## One test runs the main journey on five computers

`tests/integration/local_api/test_main_journey.py` runs the main journey of [D-1071](decisions.md#repository-release-and-documents) through the local API. A founder, three annotators and one expert each work at a running core of their own. The cores share one drive that rclone serves as a local remote, two notaries and one time server. Every act calls an operation of the catalog, so the test writes no record itself and each rule exists once ([D-1047](decisions.md#rules-of-the-code)).

The test follows these steps:

1. The founder founds an invented organisation on a network drive ([UC-44](use-cases/UC-44.md)).
2. Each member signs up, and the founder countersigns each key and grants each role ([UC-36](use-cases/UC-36.md)).
3. The founder registers a survey, a camera, a deployment and a visit ([UC-13](use-cases/UC-13.md)). The founder then imports an invented card ([UC-14](use-cases/UC-14.md)).
4. The founder cuts one batch, and each annotator takes it and answers its three sequences ([UC-06](use-cases/UC-06.md), [UC-01](use-cases/UC-01.md), [UC-02](use-cases/UC-02.md)).
5. The expert takes the review batch of the flagged field and makes it Final ([UC-16](use-cases/UC-16.md)).
6. The founder exports the Camtrap DP package of the Final fields, which `frictionless` validates without the network ([UC-11](use-cases/UC-11.md)).

`tests/support/running_cores.py` plays the computers. `playing(folder)` opens the shared services, `start(name)` starts a core with its own data folder and launch key, and `call` calls an operation by its catalog name. `finished_work` reads the list of background work until every task ended, because an export runs apart from the call. The test lists each notary 20 times, since a core rests each listed notary for 15 seconds after it asks it.

At the end, each member's computer must give the same digest as the founder's for every module's file (QA-4). `tests/support/derived_state.py` names the parts that the comparison leaves out, and it compares every other table. The following table gives those parts:

| Module's file | Left out | Why the record files give it to some computers only |
| --- | --- | --- |
| Every module | `arrived` of `subscriber_checkpoint` | The column counts the records that arrived. Only a coordinator's computer receives those of the coordinators' folder ([D-354](decisions.md#privacy-and-storage)). |
| Every module | `subscriber_waiting` | Each computer keeps the lines of its own records that it applied while they waited ([D-370](decisions.md#records-and-trust)). |
| Annotation | `last_batch_size` | A coordinator's computer keeps the size that the coordinator used last ([D-498](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Synchronisation and membership | `clock_error`, `exchange_log`, `listing_mark`, `received_file`, `store_room`, `store_silence`, `uploaded_medium`, `failed_upload` | Each computer measures its own clock and notes its own exchanges, listings, downloads, store counts, silent stores, uploads and failed checks. |
| Annotation | `field_state_change` | Each computer notes what its own exchanges changed. |
| Synchronisation and membership | `brought_file` | Each computer names its own exchange that brought each file. |
| Synchronisation and membership | The rows of `listed_item`, `record` and `refused_act` that came through the coordinators' folder | Only a coordinator's computer reads that folder ([D-354](decisions.md#privacy-and-storage)). |
| Synchronisation and membership | `organisation_folder` | A computer that signs up keeps the founder's first key there ([UC-44](use-cases/UC-44.md)). |
| Synchronisation and membership | `full_name`, `contact`, `names_version` and `contact_version` of `person` | No record carries them. Each computer reads the two texts from the person files that its person may open, and keeps the version of each file that it read ([D-770](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Field register | `location_name` and `position` of `station` | Only a coordinator's computer holds a station's exact place (QA-0, [D-354](decisions.md#privacy-and-storage)). |
| Models and datasets | `classification_owed`, `fill_owed` | Each computer lists the work that it still owes the models. |
| Desktop shell | `background_task`, `notice`, `progress_record`, `task_works_on` | The background work and the notices belong to one computer ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |

## The window walks the main journey on three computers

`window/e2e/main-journey.spec.ts` walks the journey of [D-1071](decisions.md#repository-release-and-documents) in the built window: import a card, take a batch, answer it, review a field and export the dataset ([UC-14](use-cases/UC-14.md), [UC-01](use-cases/UC-01.md), [UC-02](use-cases/UC-02.md), [UC-16](use-cases/UC-16.md), [UC-11](use-cases/UC-11.md)). The window works in turn on the coordinator's running core, on one annotator's and on the expert's, and each window keeps its own data folder. Each person receives the others' work with «Sincronizar ahora» ([UC-10](use-cases/UC-10.md)). The journey runs twice, once with the pointer and once with the keyboard alone ([D-1106](decisions.md#rules-of-the-code)), and axe checks each screen that it passes.

The pointer run also compares 15 screens with their visual baselines at 1440 px, on Linux only. The journey dates its survey, deployment, visit and card from one fixed day, and each window takes the day after it as today, so no date moves with the day of the run ([D-1119](decisions.md#rules-of-the-code)). Before a picture, a fixed text takes the place of each batch code, free space and export folder, which differ between runs. The pill of the background work also takes the text of its idle state, because the core's own exchange may run when a window reads that list. The pictures mask the export's folder field and, on the import screen, the synchronisation pill, and they leave out the rows of the sidebar, so the row of a new screen changes none of them ([D-1114](decisions.md#rules-of-the-code)).

`tests/support/journey_world.py` runs a core for each of five members and takes the steps that the window does not. The program shares those steps with the test of the five computers through `tests/support/main_journey.py`. The following table gives each step:

| Step of the program | What it does |
| --- | --- |
| Before the first window | The program founds the organisation, signs up its members, registers the visit and writes the card. |
| `cut-annotation-batch` | The coordinator's core exchanges, which starts the upload of the card's photos, and the step waits until the shared folder holds them all. The step then cuts the batch ([UC-06](use-cases/UC-06.md)). |
| `place-boxes` | Another annotator takes the batch and boxes each sequence, since the journey draws no box. A box also answers the observation type, so a sequence that the window's annotator boxed would count as answered. |
| `send-the-annotator-records`, `send-the-expert-records` | Each step starts the exchange of a returned connection, which sends at once. A person's request sends at most once a minute ([D-583](decisions.md#phase-2-requirements-september-to-november-2026), [D-589](decisions.md#phase-2-requirements-september-to-november-2026)), so «Sincronizar ahora» right after the take would only receive. |
| `answer-for-the-others` | Two other annotators answer, so one field gets a doubt and one a split vote. |
| `cut-review-batch` | The step cuts the flagged field into a review batch ([UC-06](use-cases/UC-06.md)). |
| `check-export` | The step validates the exported package with `frictionless` and the copies of Camtrap DP that PACHA carries, so the check needs no network. The step also reads the package's title and observations. |

One limit of PACHA shapes the journey: an open screen does not read again after an exchange, so the journey leaves the screen and opens it once more. The journey leaves through «Inicio», as the core journey does, and goes on once the greeting there shows. «Anotar» and «Revisar» may open a dialog for a person who holds a batch, which takes the focus while the keyboard walks on ([D-1119](decisions.md#rules-of-the-code)).

The core names each change of the background work ([D-1059](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and the journey's relay hands each name to the window, as the installed PACHA does. The open window therefore moves from the export's writing page to «Paquete listo» by itself and lists the export as ended in the dialog of the background work. The step `check-export` then checks the package through the program.

## The core journey founds the organisation and answers each field

`window/e2e/core-journey.spec.ts` walks the core journey of version 0.1.0 in the built window ([D-1071](decisions.md#repository-release-and-documents)). The founder founds the organisation, imports a card, cuts it into batches with «Partir en lotes», answers one, reviews a doubtful field and exports the package ([UC-46](use-cases/UC-46.md), [UC-14](use-cases/UC-14.md), [UC-06](use-cases/UC-06.md), [UC-01](use-cases/UC-01.md), [UC-02](use-cases/UC-02.md), [UC-16](use-cases/UC-16.md), [UC-11](use-cases/UC-11.md)). The journey runs once with the pointer and once with the keyboard alone, with the hands of `e2e/hands.ts` that the main journey also uses. Axe scans every screen that the journey passes ([D-1106](decisions.md#rules-of-the-code)).

`tests/support/core_journey_world.py` runs the founder's core, which belongs to no organisation yet, and takes the steps that the window does not. The program shares those steps with the main journey through `tests/support/organisation_members.py` and `tests/support/main_journey.py`, and `e2e/journey-world.ts` drives both programs. The following table gives each step:

| Step of the program | What it does | Why the window does not take it |
| --- | --- | --- |
| `register-the-fieldwork` | The step adds the species, registers a survey, a camera, a deployment and the card's visit, and makes the founder an annotator and an expert. | The screens of people, campaigns and cameras have journeys of their own. |
| `sign-up-the-annotators` | The step waits for the upload of the card's photos, then signs up two annotators on computers of their own. | The two have no window in this journey. |
| `box-the-founders-batch` | One of the two takes the founder's batch and boxes each sequence. | The journeys of the annotation screen test the drawing tools, and no detector runs. |
| `answer-for-the-others` | Both answer that batch, and one of them takes the other batch and flags a field. | The two have no window. |
| `cut-review-batch` | The step cuts the flagged field into a review batch. | `BatchList.test.tsx` covers the partition of a review batch. |
| `check-export` | The step validates the package with `frictionless` and reads the species of its observations. | The window says only that the package is written. |

The exported species proves the consensus rule of the founding ([UC-37](use-cases/UC-37.md)). The export holds Final fields only, and three people give the same answers on both sequences of the founder's batch. `check-export` therefore expects the species twice, once for each of those sequences. The exchanges of the cores carry the answers, and the journey ends on the notices that they raised ([UC-10](use-cases/UC-10.md)).

The pointer run compares 30 pictures at 1440 px, on Linux only. Each picture holds the main region, or an open dialog alone, so a new row of the sidebar changes none ([D-1114](decisions.md#rules-of-the-code)). The guide of the first time covers the whole window, so its picture holds its card alone. The picture of the partition holds only its sentence, because the running core does not yet answer which sequences hold an unverified medium (row QR12 of the [design of Media](design/media.md)). The notices take no picture, since their count follows how many exchanges ran while a person waited for a role.

A fixed text takes the place of each date, time, batch code, recovery code, freed size and folder that a screen writes ([D-1119](decisions.md#rules-of-the-code)). Masks cover what no text reaches: the folders typed into fields and the lists of fields, which each founding orders anew. Masks also cover the photos that follow the order of a batch's sequences, which differs in each run.

## A journey fails on a part that a later version brings

The window hides each part that a later version brings ([application frame](screens/application-frame.md#the-window-hides-each-part-that-a-later-version-brings), [D-1114](decisions.md#how-the-coding-runs)). The journeys on a running core find a control that the window forgot to hide. The relay of `e2e/running-core.ts` keeps each answer of 500 or more with its address, and each journey ends with a check of those answers. The check excuses only a 501 at an address of the list `KNOWN_UNBUILT`, which names the issues that build each address. Delete an address once its issues merge.

Once the main journey ends, its pointer run opens the window of the coordinator, of the annotator and of the expert. The helper `e2e/every-screen.ts` opens each screen of the sidebar on each window and presses its enabled buttons, tabs and links once with Enter. It also opens each tab again and presses the controls of the tab's panel. A control of the top bar counts once, a screen's control once per screen, and controls that read alike count one by one. The helper fails on an unknown answer of 500 or 501 and on the text «todavía no está construida», and it names the press or the opening screen that brought it.

The helper leaves out the controls inside a dialog or a menu that a press opens, and those of a page that a button or a link opens inside a screen. It stops a screen after 80 presses. It also leaves out the controls of `SKIPPED`, each with its reason.

To skip a control, add its name and the reason in words to `SKIPPED`. Today the list holds «Imprimir el código», which opens the print dialog of the system. `e2e/every-screen.spec.ts` checks the helper on invented pages.

## Exploratory sessions

The sessions of the main journey ran on 24 December 2026, one for each charter of the test strategy ([D-1119](decisions.md#rules-of-the-code)). The sessions applied the frameworks of Full Stack Testing, Ch. 2, such as boundary values and state transitions, to invented data ([D-1082](decisions.md#repository-release-and-documents)). Charter 4 ran in the built window, and the other charters ran there and through the local API of running cores. No session changed code or a test, and each finding became an issue labelled «finding» with its team's label.

Two walks of the first day run before the last walk, [#1145](https://github.com/BioDecodingLab/pacha/issues/1145) ([D-1114](decisions.md#how-the-coding-runs)). The walk of the founder takes what a coordinator does alone on one computer, and the walk of [#1189](https://github.com/BioDecodingLab/pacha/issues/1189) adds the people who join her. A walk merges with its faults open, and the last walk waits for their repairs.

The following table gives each session:

| Charter | Length | What the session explored | Issues it opened |
| --- | --- | --- | --- |
| 1. A second import of the same card ([UC-14](use-cases/UC-14.md) V1), with boundary values around the grouping interval of 30 seconds ([D-260](decisions.md#phase-2-requirements-september-to-november-2026)). | About 19 minutes | Gaps of 29, 30 and 31 seconds, intervals of 0 and -5, added, cut-short and unreadable photos, a renamed card folder and a second import in the window. A gap equal to the interval opened a new sequence, and added photos joined no two sequences, as the [design](design/media.md) states. | [#1066](https://github.com/BioDecodingLab/pacha/issues/1066), [#1067](https://github.com/BioDecodingLab/pacha/issues/1067), [#1068](https://github.com/BioDecodingLab/pacha/issues/1068), [#1086](https://github.com/BioDecodingLab/pacha/issues/1086), [#1087](https://github.com/BioDecodingLab/pacha/issues/1087) |
| 2. Two computers that answer the same sequence while one of them is offline, with state transitions (QA-2, TC-12). | About 12 minutes | Answers and revisions through the local API, and answers in the window while the computer could not reach the shared folder. On a track that the people shared, every computer derived the same state after the exchange, but the tracks that two people drew for one animal never joined. | [#1070](https://github.com/BioDecodingLab/pacha/issues/1070), [#1090](https://github.com/BioDecodingLab/pacha/issues/1090), [#1091](https://github.com/BioDecodingLab/pacha/issues/1091) |
| 3. Failures: rclone stopped, no notary answering (TC-16), and free space at 2 GB and at 500 MB ([D-593](decisions.md#phase-2-requirements-september-to-november-2026)). | About 12 minutes | A killed rclone, two silent notaries, free space on each side of both limits, and the window's screens under each. The screens named a lack of room and a lost connection, but said nothing of the time stamps that record files await while no notary answers. | [#1069](https://github.com/BioDecodingLab/pacha/issues/1069), [#1071](https://github.com/BioDecodingLab/pacha/issues/1071), [#1088](https://github.com/BioDecodingLab/pacha/issues/1088), [#1089](https://github.com/BioDecodingLab/pacha/issues/1089) |
| 4. Look and feel at 1440, 1024 and 640 px wide and in dark mode ([D-402](decisions.md#phase-2-requirements-september-to-november-2026), [D-403](decisions.md#phase-2-requirements-september-to-november-2026)). | About 7 minutes | The 15 screens that the main journey pictures, at three widths in light and dark mode. Their axe scans found no violation. | [#1072](https://github.com/BioDecodingLab/pacha/issues/1072), [#1073](https://github.com/BioDecodingLab/pacha/issues/1073), [#1074](https://github.com/BioDecodingLab/pacha/issues/1074) |
| 5. A volunteer's computer and exports, searched for an exact coordinate (QA-0). | About 8 minutes | An annotator's computer and window, the shared folder, a publication package and an internal package without exact places, after an import of photos with GPS tags. The exact position lay only in the coordinators' folder and on the coordinator's computer. | None |
| The walk of the founder: a founder starts with an empty computer and an empty shared drive, and reaches her first batches with nothing but what the window shows ([D-1114](decisions.md#how-the-coding-runs)). | About 15 minutes | On 31 December 2026, one coordinator on one computer with a network drive went from the founding to the partition, which failed in the window and ran by request. [UC-46](use-cases/UC-46.md), [UC-13](use-cases/UC-13.md) and [UC-14](use-cases/UC-14.md) worked, [UC-44](use-cases/UC-44.md), [UC-36](use-cases/UC-36.md) and [UC-06](use-cases/UC-06.md) stopped, and the other five use cases of the first day were not tried. | [#1213](https://github.com/BioDecodingLab/pacha/issues/1213), [#1214](https://github.com/BioDecodingLab/pacha/issues/1214), [#1215](https://github.com/BioDecodingLab/pacha/issues/1215), [#1216](https://github.com/BioDecodingLab/pacha/issues/1216), [#1217](https://github.com/BioDecodingLab/pacha/issues/1217), [#1218](https://github.com/BioDecodingLab/pacha/issues/1218), [#1219](https://github.com/BioDecodingLab/pacha/issues/1219), [#1221](https://github.com/BioDecodingLab/pacha/issues/1221), [#1222](https://github.com/BioDecodingLab/pacha/issues/1222), [#1223](https://github.com/BioDecodingLab/pacha/issues/1223), [#1228](https://github.com/BioDecodingLab/pacha/issues/1228). Comments went to [#1142](https://github.com/BioDecodingLab/pacha/issues/1142), [#1037](https://github.com/BioDecodingLab/pacha/issues/1037), [#996](https://github.com/BioDecodingLab/pacha/issues/996), [#1186](https://github.com/BioDecodingLab/pacha/issues/1186). |
| The walk with newcomers: an annotator and an expert join on computers of their own, and the first batch goes towards the export with nothing but what each window shows ([D-1114](decisions.md#how-the-coding-runs)). | About an hour | On 31 December 2026, a coordinator, an annotator and an expert used three computers with one network drive, and [UC-46](use-cases/UC-46.md), [UC-44](use-cases/UC-44.md), [UC-13](use-cases/UC-13.md), [UC-14](use-cases/UC-14.md), [UC-06](use-cases/UC-06.md) and [UC-01](use-cases/UC-01.md) worked. The other five use cases of the first day, [UC-36](use-cases/UC-36.md), [UC-02](use-cases/UC-02.md), [UC-10](use-cases/UC-10.md), [UC-16](use-cases/UC-16.md) and [UC-11](use-cases/UC-11.md), stopped. | [#1265](https://github.com/BioDecodingLab/pacha/issues/1265), [#1266](https://github.com/BioDecodingLab/pacha/issues/1266), [#1267](https://github.com/BioDecodingLab/pacha/issues/1267), [#1268](https://github.com/BioDecodingLab/pacha/issues/1268), [#1269](https://github.com/BioDecodingLab/pacha/issues/1269). Comments went to [#274](https://github.com/BioDecodingLab/pacha/issues/274), [#787](https://github.com/BioDecodingLab/pacha/issues/787), [#1009](https://github.com/BioDecodingLab/pacha/issues/1009), [#1029](https://github.com/BioDecodingLab/pacha/issues/1029), [#1150](https://github.com/BioDecodingLab/pacha/issues/1150). |

The following parts of the charters wait for a later task or could not be run:

- Charter 1: the window lists neither the files to copy again nor the changed sequences until [#483](https://github.com/BioDecodingLab/pacha/issues/483). «Volver a dar la tarjeta» needs a copy that stops midway, and an unreadable photo refused the whole import instead ([#1087](https://github.com/BioDecodingLab/pacha/issues/1087)).
- Charter 2: the window draws no box until [#267](https://github.com/BioDecodingLab/pacha/issues/267) and offers no revision until [#629](https://github.com/BioDecodingLab/pacha/issues/629). Boxes and revisions ran through the local API.
- Charter 3: no screen says that record files wait for their stamps ([UC-10](use-cases/UC-10.md) E11) until [#493](https://github.com/BioDecodingLab/pacha/issues/493).
- Charter 5: PACHA writes neither the files for R nor the files of a dataset version yet ([#1035](https://github.com/BioDecodingLab/pacha/issues/1035), [#1016](https://github.com/BioDecodingLab/pacha/issues/1016)).
- The walk of the founder: the window cut no batch ([#1213](https://github.com/BioDecodingLab/pacha/issues/1213)), so the session cut two by request. The joining of other people waited for the walk with newcomers.
- The walk with newcomers: the annotator's answers counted on no other computer ([#1150](https://github.com/BioDecodingLab/pacha/issues/1150)), so the coordinator took the annotator and expert roles and sent a doubt of her own. The doubt stayed on the coordinators' list ([#1268](https://github.com/BioDecodingLab/pacha/issues/1268)), so the expert received no doubtful field to review ([UC-16](use-cases/UC-16.md)). No species can be named ([#274](https://github.com/BioDecodingLab/pacha/issues/274)), so no export held an observation ([UC-11](use-cases/UC-11.md)).
- The two walks of the first day: neither tried the import of a field register ([UC-13](use-cases/UC-13.md) V6), a slow drive or one that goes away, a newcomer's mistakes, or the guide to the organisation's client. The last walk, [#1145](https://github.com/BioDecodingLab/pacha/issues/1145), takes these. Both walks used a network drive, as the last one will, so a person tries Google Drive or OneDrive with the release checklist that the last walk writes.

A finding gets the label `blocks-release`, beside «finding» and the label of its team, when one of the following happens ([D-1114](decisions.md#how-the-coding-runs)):

- PACHA loses, damages or mixes data, or counts it wrongly.
- A person cannot finish a step, or cannot find the next one, with what the window shows.
- A screen or a message says something false, or shows text that is no sentence for a person, such as a code or an error in English.
- A person sees, does or exports what her role does not allow.

In doubt, the issue gets the label and says why. An issue with the label must be repaired before version 0.1.0, and the last walk, [#1145](https://github.com/BioDecodingLab/pacha/issues/1145), cannot end while one is open. Every other fault keeps «finding» alone, and the notes of version 0.1.0 name it.

## Real data stays outside the repository

The repository holds invented test data only. The organisation's camera cards, field-register form, script and spreadsheet sit in a private folder outside the repository, and nothing from it is committed, quoted or copied into a test file ([D-1107](decisions.md#repository-release-and-documents)).

A test that needs real files reads that folder through the environment variable `PACHA_PRIVATE_DATA` and skips when the variable is unset (section 4 of the coding rules). A contributor without the folder sees these tests skipped, never failed. The rule that finds the arrival photo of an import ships only after a test on real cards ([D-1094](decisions.md#design-points-fixed-before-the-code)), and that test reads the folder this way.

Four rules guard this boundary. Each one rests on a decision:

- Nothing private enters: a secret scanner and a list of forbidden paths run before every commit and in continuous integration (CI), the checks on GitHub (C22 of [D-1066](decisions.md#rules-of-the-code)).
- No model weights or real media enter the repository (C23 of [D-1066](decisions.md#rules-of-the-code)).
- The software is agnostic of any organisation, so its tests name no organisation and no university, and a names check compares hashed tokens so the forbidden names never appear in the repository ([D-1082](decisions.md#repository-release-and-documents)).
- An agent that lacks a file stops and names it instead of guessing ([D-1107](decisions.md#repository-release-and-documents)).
