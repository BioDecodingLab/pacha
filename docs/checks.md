<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# Every pull request passes the checks of prose, secrets, names and commits

## Overview

This page lists the checks that `scripts/check.sh` runs on the repository itself for every pull request, and what fails each one; the checks of the code and its tests sit in [repository-layout.md](repository-layout.md). Vale checks the prose of `docs/` against the banned list of the writing directive ([D-1105](decisions.md#rules-of-the-code), C31 of [D-1070](decisions.md#repository-release-and-documents)). gitleaks and the forbidden paths keep secrets, databases, model weights and real media out of the files and the history (C22 and C23 of [D-1066](decisions.md#rules-of-the-code)). The names check compares digests, so no forbidden name ever appears in the repository ([D-1082](decisions.md#repository-release-and-documents)). Two more checks of `tools/` require a reason on each silenced check and a Gherkin scenario for each flow of a use case ([D-1047](decisions.md#rules-of-the-code), [D-412](decisions.md#phase-2-requirements-september-to-november-2026)). A third check, `flow-coverage`, lists which scenarios of the branch's use cases pass and which wait, and fails none of them ([D-1119](decisions.md#rules-of-the-code)). commitlint, pinned in its own npm package, requires each commit of the branch to be a Conventional Commit (C6 of [D-1063](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules)). The check `commitlint-packages` holds that package's 71 locked packages to the window's rules for known flaws and licences ([D-1119](decisions.md#rules-of-the-code)). The hooks of `.pre-commit-config.yaml` run the same checks before each commit, and the check `pre-commit` gives those hooks only the files that the branch changes, or on main those that the last merge changed ([D-1103](decisions.md#repository-release-and-documents), [D-1119](decisions.md#rules-of-the-code)).

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| the repository's files | The files that git tracks, plus the new files that `.gitignore` does not hide. | A new page of `docs/` counts before its first commit; `window/node_modules/` never counts. |
| hook and stage | A hook is a check that git runs at one moment, its stage: before a commit, on the commit message, or before a push. | The hook `commitlint` runs at the stage `commit-msg`. |
| pre-commit | The tool that installs the hooks and runs each one on the files that it concerns. | `uv run pre-commit run --all-files` runs the hooks of the first stage on every tracked file. |
| Conventional Commit | A commit message whose first line reads `type(scope): summary` (C6 of [D-1063](decisions.md#rules-of-the-code)). | `build(repo): check prose, secrets, names and commits in check.sh` |
| merge base | The commit where a branch left main, which the commit checks read from. | A branch of one commit has one commit since its merge base. |
| base of a run | The commit whose files the check `pre-commit` compares with the files on disk: the merge base on a branch, and on main the first parent of the last merge. | After a merge, the program's check of main compares with main as it stood before that merge. |
| Vale style | A folder of rules for Vale, the prose checker; each rule names words or patterns and a level, error or warning. | `.vale/styles/PACHA/Hype.yml` flags `powerful`. |
| SHA-256 digest | A fixed-length fingerprint of a text; the same text always gives the same digest, and the digest cannot give the text back. | The digest of an invented name such as «Ana Ficticia» is 64 hexadecimal characters. |
| folding | The names check's way to compare texts: accents dropped, letters in lower case, and words split at spaces, punctuation, underscores and each change from lower to upper case. | «Fundación Ejemplo», `fundacion_ejemplo` and `FundacionEjemplo` fold to the same two words. |
| silenced check | A comment that turns a rule off for one line or one file. | A Ruff `noqa` comment on a line that prints a summary. |
| CRUDL use case and basic path | A CRUDL use case creates, retrieves, updates, deletes and lists one kind of thing. Its main flow splits into four basic paths, one each to create, retrieve, update and delete. | UC-12 Manage cameras keeps the basic paths Create, Retrieve, Update and Delete, and its feature file tags each path on its own. |
| flow tag | The tag of a Gherkin scenario that names its flow: `@flow-main` for the main flow, `@flow-main-create` for one basic path of it, or `@flow-V1` and `@flow-E2` for a variant and an exception. | A scenario of UC-14 V1 carries `@UC-14` and `@flow-V1`. |

## Each check fails on one kind of fault

The following table gives each check of `scripts/check.sh` that this page covers, what it reads and what fails it:

| Check | What it reads | Fails when |
| --- | --- | --- |
| vale | The pages of `docs/`, with the rules of `.vale/styles/PACHA/` | A rule of level error fires. |
| gitleaks | A copy of the repository's files, then every commit that HEAD holds | A secret, even one that a later commit deleted, because anyone can read the history of the public repository ([ADR-0044](adr/0044-make-the-repository-public.md)). `.gitleaks.toml` allows the generic rule on one file only, the golden record file of the Rust tests, whose `key` fields hold public-key fingerprints. |
| forbidden-paths | The repository's files, including one that `git add -f` stages past `.gitignore` | A file of a forbidden kind, such as `*.pem` or `*.sqlite`, or a file over 5 MiB. |
| names | The repository's files except the README, and the message of each commit since the merge base | A run of one to five words whose digest is on the list. |
| silenced-checks | The repository's files | A silenced check without three words of reason on its line. |
| scenario-flows | The feature files and the use-case pages, with `--all` | A scenario without its use-case or flow tag, or a flow of a use case without its scenario. |
| flow-coverage | `tools/flow_coverage.py` over the use cases that the branch's commit messages or its pull request's body name; GitHub finds the body from the branch's last commit that is no merge. The scenario list prints above the summary ([testing.md](testing.md#acceptance-tests-come-from-the-scenarios-and-the-coding-agent-cannot-change-them)) | Only pytest stopping before it reports. A failing or pending scenario fails nothing. |
| commitlint | Each commit since the merge base | A message that is not a Conventional Commit. |
| commitlint-packages | The 71 locked npm packages of `tools/commitlint/` | A known flaw of high or critical severity, or a licence outside the window's list for tools. |
| pre-commit | Each tracked file whose text on disk differs from the run's base: on a branch, what the branch changes; on main, the files of the last merge. Each hook of the stage `pre-commit` reads them, one hook process at a time, and the hooks vitest and cargo-deny run last, in that order, each in the queue that [repository-layout.md](repository-layout.md) describes. | A hook fails, or the run has no base. |

## The hooks run the same checks before each commit

`.pre-commit-config.yaml` holds 25 hooks at three stages. Only a person may change the file, because the agents' harness lets no agent write it. The following table gives the hooks by stage:

| Stage | Hooks |
| --- | --- |
| `pre-commit`, before each commit | Ruff, mypy, Pylint, Bandit, import-linter, Prettier, ESLint, tsc, vitest, rustfmt, clippy and cargo-deny; then Vale, markdownlint, actionlint, gitleaks, the forbidden paths, the names, the silenced checks and the scenario flows. |
| `commit-msg`, on the message | The names check of the message, and commitlint. |
| `pre-push`, before a push | A refusal of any push to main, which takes changes only through a pull request (C21 of [D-1066](decisions.md#rules-of-the-code), [D-1084](decisions.md#repository-release-and-documents)). |

The following command installs the three stages once per clone; the clone's worktrees share its hooks, so one install serves all of them:

```sh
uv run pre-commit install
```

The check `pre-commit` of `scripts/check.sh` gives the hooks only the files that changed, as a commit does, because the tool of each hook also runs as a check of its own over the whole repository ([D-1119](decisions.md#rules-of-the-code)). `scripts/lib/base.sh` gives the base of the run. The following table gives the files that the hooks read in each case:

| Run | Base | Files the hooks read |
| --- | --- | --- |
| A branch | The merge base of origin/main and HEAD | Each tracked file that differs on disk from the base, committed or not. A file that git does not track stays out, as it did under `--all-files`. |
| Main, where origin/main holds HEAD | HEAD's first parent, main before the last merge | The files of the last merge. |
| No file differs from the base | Either of the two above | Every tracked file, through `--all-files`. |
| No origin/main, no commit shared with it, or main without a parent | None | No file: the check fails and names the reason. |

A hook that reads a whole project, such as mypy, Pylint, tsc or clippy, runs whole once the list holds one of its files. A file deleted since the base reaches no hook. The hook vitest reads the same files after the other hooks, since it starts Chromium for the stories of the files it reads. Once they hold a TypeScript file, it runs alone, in its turn of the queue of `scripts/lib/browsers.sh`, so it never drives a browser beside another run's browser step. A pattern in `scripts/check.sh` repeats the hook's `files` line, and a test keeps the two equal. The hook cargo-deny reads the same files last: once they hold a Cargo file or a `deny.toml`, the hook runs alone, in the queue of `scripts/lib/advisories.sh`. The check hands the list over with `--files`, because pre-commit 4.7.0 stashes the changes that are not staged under `--from-ref` and `--to-ref`, which would hide them from the checks that run beside it.

A TypeScript or Rust hook runs in the folder of the nearest `package.json` or `Cargo.toml`, through `tools/run_in_project.py`. The hook `cargo-deny` therefore reads the fuzz crate when a commit changes its Cargo files or its `deny.toml`, and the check `cargo-deny` of `scripts/check.sh` reads it on every run. The fuzz crate's `rust/fuzz/deny.toml` repeats every rule of `rust/deny.toml` and admits libFuzzer's NCSA licence and the loops' path dependency. pre-commit installs markdownlint-cli2 0.24.1 and commitlint 21.2.4 for its hooks, and Vale 3.26.0 and gitleaks 8.30.1 must be on the PATH. Each agent still runs `bash scripts/check.sh` before its pull request, and the program runs the script again on the node before a merge ([D-1103](decisions.md#repository-release-and-documents)).

pre-commit splits a hook's files into groups of at least four and runs the groups at once, one per core. Five hooks check a whole project: tsc, rustfmt, clippy, clippy-default-features and cargo-deny. Each of the five repeats its check once per group, so a commit that touches more than four of its files runs the same check several times at once. The check `pre-commit` of `scripts/check.sh` sets `PRE_COMMIT_NO_CONCURRENCY=1`, so each hook runs once there and the check stays within six cores ([D-1119](decisions.md#rules-of-the-code)). A commit runs each of the five once only after a person adds `require_serial: true` to its entry in `.pre-commit-config.yaml`.

## The names check keeps the names outside the repository

A list of the forbidden names inside the repository would break [D-1082](decisions.md#repository-release-and-documents) by itself, so the list holds digests and lives outside. `tools/names_check.py` reads the file that `PACHA_NAMES_FILE` names, or `~/.config/pacha/forbidden-names.sha256` when the variable is unset, and fails when neither file exists. The check folds each text, hashes every run of one to five words and compares each digest with the list. A finding gives the file, the line and the number of words, never the name. A binary file, one whose first 8,000 bytes hold a NUL byte as git decides, keeps only its path checked, since its bytes would read as random words. The README is exempt, because [D-1082](decisions.md#repository-release-and-documents) keeps its authorship line.

`scripts/check.sh` writes each commit message of the branch to `build/checks/commit-messages/`, one file per commit, so a finding names the commit. The following command adds a name to the list without writing the name into any file of the repository:

```sh
printf '%s\n' 'Ana Ficticia' | uv run python -m tools.names_check --digest >> ~/.config/pacha/forbidden-names.sha256
```

## Vale fails a banned habit and warns on the rest

Each rule of `.vale/styles/PACHA/` cites the habit of the writing directive that it checks. The following table gives each rule and its level; an error fails the check, and a warning asks the writer to read the sentence again:

| Rule | Habit it flags | Level |
| --- | --- | --- |
| `Hype`, `Modifiers`, `Transitions`, `ThroatClearing`, `Coaching` | Banned habits 7, 15, 6, 4 and 16: hype words, empty modifiers, padding transitions, openers that delete with no loss, and a coaching tone. | Error |
| `WeakOpeners`, `Dashes`, `NotButY` | Banned habits 14, 10 and 11: a sentence that opens with `there is` or `it is`, more than one dash-bounded aside, and the `not X but Y` frame. | Error |
| `PlainWords`, `Headings`, `Placeholders`, `Corrida` | Channel 2, rules 10 and 14; a placeholder such as `TODO`; and the Spanish word that screen texts never use ([coding rules](contributing.md)). | Error |
| `BarePronoun`, `Settle` | Part G, rule 17, a sentence that opens with a bare `It`, `They` or `This`; and `settle`, where a field becomes Final. | Warning |
| `Rhetorical`, `Hedges`, `Nominalizations`, `Prepositions` | Banned habits 12, 3, 13 and 17, which a pattern only suggests. | Warning |

The heading rule stays off in `docs/adr/`, because an ADR ends with the section «Notes» of its template. `BarePronoun` warns, because 180 sentences of the existing pages opened with a bare pronoun on 12 November 2026. A docs task that rewrites them raises the rule to an error.

## A silenced check states its reason on the same line

The check `silenced-checks` reads the silencing comments of each language and fails when the rest of the line holds fewer than three words. Rule codes such as `T201` or `MD013` do not count as words. In Python, only real comments count, so a test may hold such a comment inside a string. The following lines pass:

```text
print(summary)  # noqa: T201 -- the summary of check.sh reads this output.
import subprocess  # nosec B404 # the helper runs the repository's own tools.
<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters -->
#[allow(clippy::cast_possible_truncation, reason = "points stay under 2^31")]
```

Bandit reads every word after `nosec` as a rule code, so its reason follows a second `#`.

## Each flow of a use case needs its scenario

`tools/scenario_flows.py` reads the flows of each page of `docs/use-cases/`: the main flow, or each basic path of a CRUDL use case, and each row or item of «Variants» and «Exceptions». Each scenario must carry one use-case tag, such as `@UC-14`, and a flow tag, as rule 4 of [testing.md](testing.md) gives them. A tag inherited from the feature, the rule or the examples counts, and `@flow-main-list` may tag the listing that leads to the basic paths. The check fails on the following faults:

- A scenario without its use-case tag, with two use-case tags, or without a flow tag.
- A tag that names a use case without a page, or a flow that the page does not list.
- A use case with a flow that no scenario tags.

`scripts/check.sh` runs the check with `--all`, so a use case without any scenario fails too, as the release gate requires one scenario per flow ([D-412](decisions.md#phase-2-requirements-september-to-november-2026)). Without `--all`, such a use case passes, which served while the QA agent wrote the scenarios one group of use cases at a time.

## The forbidden paths keep private files out

`tools/forbidden_paths.py` refuses a file by its name, in any case, and by its size. The following table gives each kind:

| Kind | Examples | Where it may sit |
| --- | --- | --- |
| Keys and passwords | `*.pem`, `*.key`, `.env`, `*_token`, `rclone.conf` | Nowhere; keys live in GitHub's encrypted secrets (C26 of [D-1066](decisions.md#rules-of-the-code)). |
| Databases | `*.sqlite`, `*.db`, `*.duckdb` and their logs | Nowhere; PACHA rebuilds each module's file from the record files. |
| Model weights | `*.onnx`, `*.pt`, `*.safetensors` | Nowhere; weights live in the shared folder (C23 of [D-1066](decisions.md#rules-of-the-code)). |
| Media and spreadsheets | `*.jpg`, `*.heic`, `*.mp4`, `*.xlsx` | Under `tests/fixtures/` only, at most 512 KiB each, since a camera's photo weighs several megabytes. |
| Word documents | `*.docx`, `*.doc` | Nowhere; `docs/` holds Markdown ([D-1070](decisions.md#repository-release-and-documents)). |
| The private folder | Any path through `private_data/` | Nowhere; tests read real files through `PACHA_PRIVATE_DATA` ([D-1107](decisions.md#repository-release-and-documents)). |

Any file over 5 MiB fails as well, which stops a real file whose suffix no rule names.

## commitlint runs from a pinned package

`tools/commitlint/` holds an npm package whose lock file pins commitlint 21.2.4 and its shared rules, `@commitlint/config-conventional` 21.2.4 ([D-1051](decisions.md#technology-of-the-modules)). `scripts/check.sh` installs the package with `npm ci` once per change of the lock file, and `scripts/commitlint.sh` runs it with the rules of `.commitlintrc.yml`. commitlint looks for the shared rules beside the rules file, at the root, where no `node_modules` folder exists, and then in npm's cache, which may hold any version. The script therefore points `NODE_PATH` at the pinned package. A test fails when the hook and the package pin different versions. The check `commitlint-packages` audits the package with npm audit. license-checker-rseidelsohn, which the window's packages hold, then compares each licence with the window's list for tools in `scripts/lib/window.sh`. The following command checks the branch's commits:

```sh
bash scripts/commitlint.sh --from origin/main --to HEAD
```

A new check enters `scripts/check.sh` as the steps of [repository-layout.md](repository-layout.md) give them, and enters the hooks only when a person edits `.pre-commit-config.yaml`.
