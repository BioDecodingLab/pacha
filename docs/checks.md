<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# Every pull request passes the checks of prose, secrets, names and commits

## Overview

This page lists the checks that `scripts/check.sh` runs on the repository itself for every pull request, and what fails each one; the checks of the code and its tests sit in [repository-layout.md](repository-layout.md). Vale checks the prose of `docs/` against the banned list of the writing directive ([D-1105](decisions.md#rules-of-the-code), C31 of [D-1070](decisions.md#repository-release-and-documents)). gitleaks and the forbidden paths keep secrets, databases, model weights and real media out of the files and the history (C22 and C23 of [D-1066](decisions.md#rules-of-the-code)). The names check compares digests, so no forbidden name ever appears in the repository ([D-1082](decisions.md#repository-release-and-documents)).

Three more checks of `tools/` require a reason on each silenced check, a Gherkin scenario for each flow of a use case, and the writing rules that a script decides in `docs/` and in the pull request's body ([D-1047](decisions.md#rules-of-the-code), [D-412](decisions.md#phase-2-requirements-september-to-november-2026), [D-1117](decisions.md#how-the-coding-runs)). A fourth check, `flow-coverage`, lists which scenarios of the branch's use cases pass and which wait, and fails none of them ([D-1119](decisions.md#rules-of-the-code)). commitlint, pinned in its own npm package, requires each commit of the branch to be a Conventional Commit (C6 of [D-1063](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules)). The check `commitlint-packages` holds that package's 71 locked packages to the window's rules for known flaws and licences ([D-1119](decisions.md#rules-of-the-code)). The hooks of `.pre-commit-config.yaml` run the same checks before each commit ([D-1103](decisions.md#repository-release-and-documents)). The check `pre-commit` therefore leaves out each hook that another check of the run covers, and the whole try of all hooks runs each night and whenever a file that starts them changes ([D-1114](decisions.md#rules-of-the-code)).

The check `window-texts` holds each screen text of the window to its English twin, since PACHA ships in Spanish and English ([D-466](decisions.md#phase-2-requirements-september-to-november-2026), [ADR-0046](adr/0046-put-an-english-twin-beside-each-text-file.md)).

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| the repository's files | The files that git tracks, plus the new files that `.gitignore` does not hide. | A new page of `docs/` counts before its first commit; `window/node_modules/` never counts. |
| hook and stage | A hook is a check that git runs at one moment, its stage: before a commit, on the commit message, or before a push. | The hook `commitlint` runs at the stage `commit-msg`. |
| pre-commit | The tool that installs the hooks and runs each one on the files that it concerns. | `uv run pre-commit run --all-files` runs the hooks of the first stage on every tracked file. |
| covered hook | A hook for which a check of `scripts/check.sh` reads at least the same files by the same rules. | The check `window-types` covers the hook `tsc`, because both run the window's npm script `typecheck`. |
| whole try | One run of all 22 hooks of the stage `pre-commit` on every tracked file. | A branch that changes `scripts/hooks/pylint.sh` gets a whole try in its check `pre-commit`. |
| Conventional Commit | A commit message whose first line reads `type(scope): summary` (C6 of [D-1063](decisions.md#rules-of-the-code)). | `build(repo): check prose, secrets, names and commits in check.sh` |
| merge base | The commit where a branch left main, which the commit checks read from. | A branch of one commit has one commit since its merge base. |
| base of a run | The commit whose files the check `pre-commit` compares with the files on disk: the merge base on a branch, and on main the first parent of the last merge. | After a merge, the program's check of main compares with main as it stood before that merge. |
| Vale style | A folder of rules for Vale, the prose checker; each rule names words or patterns and a level, error or warning. | `.vale/styles/PACHA/Hype.yml` flags `powerful`. |
| SHA-256 digest | A fixed-length fingerprint of a text; the same text always gives the same digest, and the digest cannot give the text back. | The digest of an invented name such as «Ana Ficticia» is 64 hexadecimal characters. |
| folding | The names check's way to compare texts: accents dropped, letters in lower case, and words split at spaces, punctuation, underscores and each change from lower to upper case. | «Fundación Ejemplo», `fundacion_ejemplo` and `FundacionEjemplo` fold to the same two words. |
| silenced check | A comment that turns a rule off for one line or one file. | A Ruff `noqa` comment on a line that prints a summary. |
| CRUDL use case and basic path | A CRUDL use case creates, retrieves, updates, deletes and lists one kind of thing. Its main flow splits into four basic paths, one each to create, retrieve, update and delete. | UC-12 Manage cameras keeps the basic paths Create, Retrieve, Update and Delete, and its feature file tags each path on its own. |
| flow tag | The tag of a Gherkin scenario that names its flow: `@flow-main` for the main flow, `@flow-main-create` for one basic path of it, or `@flow-V1` and `@flow-E2` for a variant and an exception. | A scenario of UC-14 V1 carries `@UC-14` and `@flow-V1`. |
| text file and twin | A text file holds the Spanish texts of one screen of the window. Its twin holds the same texts in English, in the same folder. | `opening-texts.en.ts` is the twin of `opening-texts.ts`. |
| sentence | The words up to a full stop, a question mark or an exclamation mark that a space and a letter follow. A stop after an abbreviation such as `e.g.` or `vs.`, a stop that closes a quote or a bracket before a lower-case word, and `etc.` before a lower-case word end nothing. | `Read the page. gitleaks scans it.` holds two sentences, and `See e.g. Ch. 3 here.` holds one. |
| written line | A line of a page that the branch adds or changes since the base of the run, committed or not. | A branch that edits one cell of a page writes that cell's line, and the check reads no other line of the page. |

## Each check fails on one kind of fault

The following table gives each check of `scripts/check.sh` that this page covers, what it reads and what fails it:

| Check | What it reads | Fails when |
| --- | --- | --- |
| vale | The pages of `docs/`, with the rules of `.vale/styles/PACHA/` | A rule of level error fires. |
| gitleaks | A copy of the repository's files, then every commit that HEAD holds | A secret, even one that a later commit deleted, because anyone can read the history of the public repository ([ADR-0044](adr/0044-make-the-repository-public.md)). `.gitleaks.toml` allows the generic rule on one file only, the golden record file of the Rust tests, whose `key` fields hold public-key fingerprints. |
| forbidden-paths | The repository's files, including one that `git add -f` stages past `.gitignore` | A file of a forbidden kind, such as `*.pem` or `*.sqlite`, or a file over 5 MiB. |
| names | The repository's files except the README, and the message of each commit since the merge base | A run of one to five words whose digest is on the list. |
| silenced-checks | The repository's files | A silenced check without three words of reason on its line. |
| docs-rules | The lines of `docs/` that the branch wrote, and the pull request's body when one carries the commit | A writing rule of the section below breaks on one of those lines, or the run has no base. |
| scenario-flows | The feature files and the use-case pages, with `--all` | A scenario without its use-case or flow tag, or a flow of a use case without its scenario. |
| flow-coverage | `tools/flow_coverage.py` over the use cases that the branch's commit messages or its pull request's body name; GitHub finds the body from the branch's last commit that is no merge. The scenario list prints above the summary ([testing.md](testing.md#acceptance-tests-come-from-the-scenarios-and-the-coding-agent-cannot-change-them)) | Only pytest stopping before it reports. A failing or pending scenario fails nothing. |
| window-texts | The TypeScript files of `window/src/` except tests, stories, fixtures and `main/texts.ts`, which holds both languages; the check reads the forms of one text together, such as singular and plural, so whoever reviews a twin compares each form. `window/scripts/texts-waiting.json` excuses the texts that had no English when the check reached main. | A text file has no twin, or the twin differs in an export, a key, a parameter or a value that the text shows ([a pair that passes](contributing.md#each-screen-text-has-an-english-twin-beside-its-spanish-file)). Spanish or a fixed Spanish locale outside a Spanish text file fails too, and so does a twin that takes either one from its Spanish file. |
| commitlint | Each commit since the merge base | A message that is not a Conventional Commit. |
| commitlint-packages | The 71 locked npm packages of `tools/commitlint/`. A branch skips the check unless it changes the `package.json` or `package-lock.json` of `tools/commitlint/` or of `window/`, which pins the licence checker, `scripts/lib/window.sh`, which lists the licences, `scripts/lib/advisories.sh` or `scripts/check.sh` | A known flaw of high or critical severity, or a licence outside the window's list for tools. |
| pre-commit | Each tracked file whose text on disk differs from the run's base, through the hooks that no other check covers. When a file that starts the hooks changes, a whole try reads every tracked file. | A hook fails, or the run has no base. |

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

The check `pre-commit` of `scripts/check.sh` leaves out each covered hook, so that no tool runs twice in one run ([D-1114](decisions.md#rules-of-the-code)). In seven checks of the merge queue on 24 December 2026, the check still ran every hook and took 460 to 1,241 s. The following table gives the 21 covered hooks:

| Hook | Check that covers it | What the check reads |
| --- | --- | --- |
| `ruff-lint`, `ruff-format` | `ruff-lint`, `ruff-format` | Every Python file, by the same rules. |
| `mypy` | `mypy` | The same folders, as each of the three systems. |
| `pylint` | `pylint` | The same files, by the hook's own script. |
| `bandit`, `import-linter`, `tsc` | `bandit`, `import-linter`, `window-types` | The same files, by the same command. |
| `prettier`, `eslint` | `window-prettier`, `window-eslint` | The whole of `window/`, with the same options. |
| `vitest` | `window-tests` | Every component test, with coverage, while the hook runs only those that the changed files reach. A coder's own run of `scripts/check.sh` and the check of a pull request skip a branch that changes [none of the step's inputs](repository-layout.md#an-own-run-and-a-pull-requests-check-skip-the-windows-tests-that-a-change-cannot-reach), which hold every file of the hook. |
| `rustfmt`, `cargo-deny` | `rust-format`, `cargo-deny` | Both Cargo projects, the loops and the fuzz crate. The check `cargo-deny` skips a branch only when the branch changes no file that its hook reads. |
| `clippy`, `clippy-default-features` | `clippy` | The loops with all features and with the default ones, and the fuzz crate, which has no feature. |
| `vale`, `markdownlint`, `actionlint` | `vale`, `markdownlint`, `actionlint` | Every page and every workflow, by the same rules. |
| `forbidden-paths`, `names`, `silenced-checks` | `forbidden-paths`, `names`, `silenced-checks` | Every file that the hook reads, and every new file that git does not ignore. |
| `scenario-flows` | `scenario-flows` | Every flow, with the stricter option `--all`. |

The table `COVERED_HOOKS` of `scripts/check.sh` holds the same pairs, and the check's log names each left-out hook with its check. The script sets `SKIP`, the variable in which pre-commit reads the hooks to leave out, so a value from the environment leaves no hook out.

`tests/unit/architecture/test_covered_hooks.py` holds a row for each pair, with the hook's settings and every command of its check from the `start` line on. The test fails when one of them changes, when the check may skip a branch that changes a file of the hook, or when git tracks a file that only the hook would read, such as a style sheet outside `window/`. A person then judges the pair again, and either the row takes the change or the pair leaves the table. The test reads one form of the hooks file: each setting stands with its whole value on one line, and a comment may stand anywhere. A line of any other form, such as an item of a list below its setting, fails the test.

Every other hook runs, so a hook that a person adds never drops out by itself. Only gitleaks has no pair today, because that hook alone reads the text that git has staged. `scripts/lib/base.sh` gives the base of the run. The following table gives the files that the other hooks read in each case:

| Run | Base | Files the other hooks read |
| --- | --- | --- |
| A branch | The merge base of origin/main and HEAD | Each tracked file that differs on disk from the base, committed or not. A file that git does not track stays out, as it did under `--all-files`. |
| Main, where origin/main holds HEAD | HEAD's first parent, main before the last merge | The files of the last merge. |
| No file differs from the base | Either of the two above | Every tracked file, through `--all-files`. |
| No origin/main, no commit shared with it, or main without a parent | None | No file: the check fails and names the reason. |

A file deleted since the base reaches no hook. The check hands the list over with `--files`, because pre-commit 4.7.0 stashes the changes that are not staged under `--from-ref` and `--to-ref`, which would hide them from the checks that run beside it.

The check makes a whole try when the run changes or deletes `.pre-commit-config.yaml`, a script of `scripts/hooks/` or `tools/run_in_project.py`, which starts eight of the hooks. The check does the same when git cannot compare these files with the base. Such a change can break a hook while its covering check still passes. The function `try_every_hook` of `scripts/lib/hooks.sh` first runs every hook but vitest and cargo-deny. Vitest follows in the queue of the browsers and cargo-deny in the queue of the advisories, which [repository-layout.md](repository-layout.md#scriptschecksh-runs-the-pull-request-checks-at-once-and-the-timed-ones-alone) describes. A failing hook fails the try after every hook ran. The last step of `scripts/nightly.sh` makes the same whole try every night.

A TypeScript or Rust hook runs in the folder of the nearest `package.json` or `Cargo.toml`, through `tools/run_in_project.py`. The hook `cargo-deny` therefore reads the fuzz crate when a commit changes its Cargo files or its `deny.toml`, and the check `cargo-deny` of `scripts/check.sh` reads both crates when a branch changes [one of its inputs](repository-layout.md#scriptschecksh-runs-the-pull-request-checks-at-once-and-the-timed-ones-alone). The nightly run reads both every night ([D-1114](decisions.md#rules-of-the-code)). The fuzz crate's `rust/fuzz/deny.toml` repeats every rule of `rust/deny.toml` and admits libFuzzer's NCSA licence and the loops' path dependency. pre-commit installs markdownlint-cli2 0.24.1 and commitlint 21.2.4 for its hooks, and Vale 3.26.0 and gitleaks 8.30.1 must be on the PATH. Each agent still runs `bash scripts/check.sh` before its pull request, and the program runs the script again on the node before a merge ([D-1103](decisions.md#repository-release-and-documents)).

pre-commit splits a hook's files into groups of at least four and runs the groups at once, one per core. Five hooks check a whole project: tsc, rustfmt, clippy, clippy-default-features and cargo-deny. Each of the five repeats its check once per group, so a commit that touches more than four of its files runs the same check several times at once. A commit runs each of the five once only after a person adds `require_serial: true` to its entry in `.pre-commit-config.yaml`.

The check `pre-commit` sets two variables for every hook that it runs, in a whole try too. `PRE_COMMIT_NO_CONCURRENCY=1` runs each hook once, so the check stays within six cores ([D-1119](decisions.md#rules-of-the-code)). `UV_NO_SYNC=1` keeps a hook from changing the installed packages while other checks read them ([D-1114](decisions.md#rules-of-the-code)).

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

## The writing rules of docs/ fail only on the lines that a branch writes

`tools/docs_rules.py` checks the pages of `docs/` and the body of the pull request against the rules of the writing directive that a script decides without judgement ([D-1105](decisions.md#rules-of-the-code), [D-1117](decisions.md#how-the-coding-runs)). The following table gives each rule, what fails it and the rule's source:

| Rule | Fails when | Source |
| --- | --- | --- |
| `decision-link` | A decision such as `D-1063` appears outside code without a link to `decisions.md`, or its link names no heading of that page, or a section that does not hold the decision. In `decisions.md`, the first cell of each row of a table headed «Decision» is that decision's own entry and links to nothing. | [D-1117](decisions.md#how-the-coding-runs) |
| `cell-sentences` | A table cell holds more than two sentences. | Channel 2, rule 20, in the [writing directive](contributing.md#every-text-a-person-reads-follows-channel-2-of-the-writing-directive) |
| `paragraph-sentences` | A paragraph holds more than seven sentences. | Channel 2, rule 5 |
| `heading-depth` | A heading goes below level 3. | Part G, rule 10 |
| `colon-introduction` | A list or a table does not follow a paragraph that ends in a colon, unless the list continues the list before it after a blank line. | Channel 2, rule 2 |
| `emoji`, `attribution-footer` | A pull request's body holds an emoji, or a line that starts a co-author or session trailer or reads «Generated with Claude». | [D-1112](decisions.md#repository-release-and-documents) |

A code span, a fenced block and an HTML comment are code, so no rule reads them. A block quote, a line that opens an HTML block, a reference definition and a thematic break are no paragraph, so the rule on paragraphs skips them. A decision in them still needs its link. A list or a table right after one of them fails `colon-introduction`, because the sentence that ends in a colon must stand right before it.

A table cell ends at every bar that no backslash escapes, a code span included, as GitHub splits it. A pull request's body meets the rules on decisions, emoji and footers only, because its template fills a form and the body is no page. A decision in a body links to the page by its path, such as `../blob/main/docs/decisions.md#rules-of-the-code`.

The check reads only the lines that the branch writes, because the pages held 238 table cells of more than two sentences, 567 lists and tables without a sentence that ends in a colon, and 24 paragraphs of more than seven sentences when the check began. A page keeps such a fault until a pull request edits its line. A paragraph fails when the branch writes any of its lines, and a list or a table without its sentence fails when the branch writes its first line or the last line of the block before it. A page that git does not track yet counts whole. `python -m tools.docs_rules docs` lists every fault of the pages, the older ones included.

The body comes from the first source that gives one:

1. The file that `PACHA_PR_BODY_FILE` names. A name without a file fails the check, so a mistake in the setting never reads as a missing pull request.
2. The open pull request of the current branch, which `gh` finds.
3. The open pull request whose head commit is HEAD, which serves the detached commit that the program checks. GitHub's search lists every pull request that holds the commit, so the lookup keeps the one whose head is HEAD.

`scripts/lib/pull_request.sh` holds the lookup. A branch that no pull request carries has no body, so the check reads the pages alone. A failure of `gh` fails the check, so a network error never reads as a body without faults. An agent checks its body before `gh pr create` with the following command, which reads the body alone:

```sh
uv run python -m tools.docs_rules --body build/pr-body.md
```

The check fails with status 2 when `docs/decisions.md` is missing or git cannot compare with the base. The check has no hook, because only a person may edit `.pre-commit-config.yaml`, and the nightly run leaves it out, because that run reads no branch.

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

A new check enters `scripts/check.sh` as the steps of [repository-layout.md](repository-layout.md) give them, and enters the hooks only when a person edits `.pre-commit-config.yaml`. When a hook and a check then run one tool, the hook gets its pair in `COVERED_HOOKS` and its row in `test_covered_hooks.py`; without them, the tool runs twice.
