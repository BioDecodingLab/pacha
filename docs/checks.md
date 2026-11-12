<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# Every commit meets the checks of its pull request

## Overview

This page lists the hooks that run before each commit, on each commit message and before each push, and says what fails each one. pre-commit runs them from `.pre-commit-config.yaml`, and `scripts/check.sh` runs the same hooks on the whole repository for every pull request ([D-1103](decisions.md#repository-release-and-documents), [D-1105](decisions.md#rules-of-the-code)). Four checks are PACHA's own, in `tools/`: the names check compares digests, so the forbidden names never appear in the repository ([D-1082](decisions.md#repository-release-and-documents)); the forbidden paths keep keys, databases, weights and real media out (C22 and C23 of [D-1066](decisions.md#rules-of-the-code)); a silenced check must state its reason on the same line; and each flow of a use case needs its Gherkin scenario ([D-1047](decisions.md#rules-of-the-code), [D-412](decisions.md#phase-2-requirements-september-to-november-2026)). Vale checks `docs/` against the banned list of the writing directive ([D-1063](decisions.md#rules-of-the-code)).

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| hook and stage | A hook is a check that git runs at one moment, its stage: before a commit, on the commit message, or before a push. | The hook `commitlint` runs at the stage `commit-msg`. |
| pre-commit | The tool that installs the hooks and runs each one on the files that it concerns. | `uv run pre-commit run --all-files` runs every hook on the whole repository. |
| Conventional Commit | A commit message whose first line reads `type(scope): summary` (C6 of [D-1063](decisions.md#rules-of-the-code)). | `build(repo): add the checks before each commit` |
| Vale style | A folder of rules for Vale, the prose checker; each rule names words or patterns and a level, error or warning. | `.vale/styles/PACHA/Hype.yml` flags `powerful`. |
| SHA-256 digest | A fixed-length fingerprint of a text; the same text always gives the same digest, and the digest cannot give the text back. | The digest of an invented name such as «Ana Ficticia» is 64 hexadecimal characters. |
| folding | The names check's way to compare texts: accents dropped, letters in lower case, and words split at spaces, punctuation, underscores and each change from lower to upper case. | «Fundación Ejemplo», `fundacion_ejemplo` and `FundacionEjemplo` fold to the same two words. |
| silenced check | A comment that turns a rule off for one line or one file. | A Ruff `noqa` comment on a line that prints a summary. |
| flow tag | The tag of a Gherkin scenario that names its flow: `@main` for the main flow, or a code such as `@V1` or `@E2`. | A scenario of UC-14 V1 carries `@UC-14` and `@V1`. |

## Install the hooks once per clone

The following command installs the three stages, as `default_install_hook_types` in `.pre-commit-config.yaml` lists them:

```sh
uv run pre-commit install
```

The Python tools run from `uv.lock`, so a hook and the pull-request checks use one version of each tool ([D-1051](decisions.md#technology-of-the-modules)). Vale 3.26.0 and gitleaks 8.30.1 must be on the PATH, as the node's container holds them. pre-commit installs markdownlint-cli2 0.24.1 and commitlint 21.2.4 by itself.

## Each hook fails on one kind of fault

The following table gives each hook, its stage and what fails it. A TypeScript or Rust hook runs in the folder of the nearest `package.json` or `Cargo.toml`, so it applies once the window or the crate exists:

| Hook | Stage and files | Fails when |
| --- | --- | --- |
| ruff-lint, ruff-format | Commit; Python files | A rule of Ruff breaks, or a file is not formatted. |
| mypy, pylint, bandit, import-linter | Commit; Python files and `pyproject.toml`, the whole core at once | A type error, a Pylint message, a security finding, or a forbidden import. |
| prettier, eslint, tsc, vitest | Commit; TypeScript, JavaScript and CSS files | A file is not formatted, a rule of ESLint or jsx-a11y breaks, a type error, or a component test of a changed file fails ([D-1106](decisions.md#rules-of-the-code)). |
| rustfmt, clippy, cargo-deny | Commit; Rust files and `Cargo.toml` | A file is not formatted, clippy warns, or a crate breaks the crate rules ([D-1046](decisions.md#technology-of-the-modules)). |
| vale | Commit; `docs/` | A rule of level error fires. |
| markdownlint, actionlint | Commit; Markdown under `docs/`, `src/` and `tests/`, and the workflows | A Markdown error, or an invalid workflow. |
| gitleaks | Commit; the staged change and every commit of HEAD | A secret, even one that a later commit deleted, because the history goes public with the preprint ([D-1065](decisions.md#repository-release-and-documents)). |
| forbidden-paths | Commit; every file | A file of a forbidden kind, such as `*.pem` or `*.sqlite`, or a file over 5 MiB. |
| names, names-in-message | Commit and commit message; every text file except the README | A run of one to five words whose digest is on the list. |
| silenced-checks | Commit; every text file | A silenced check without three words of reason on its line. |
| scenario-flows | Commit; feature files and use-case pages | A scenario without its use-case or flow tag, or a flow of a written use case without its scenario. |
| commitlint | Commit message | A message that is not a Conventional Commit. |
| no-push-to-main | Push | The push updates main, which takes changes only through a pull request (C21 of [D-1066](decisions.md#rules-of-the-code), [D-1084](decisions.md#repository-release-and-documents)). |

## The names check keeps the names outside the repository

A list of the forbidden names inside the repository would break [D-1082](decisions.md#repository-release-and-documents) by itself, so the list holds digests and lives outside. `tools/names_check.py` reads the file that `PACHA_NAMES_FILE` names, or `~/.config/pacha/forbidden-names.sha256` when the variable is unset, and stops the commit when neither file exists. The check folds each text, hashes every run of one to five words and compares each digest with the list. A finding gives the file, the line and the number of words, never the name. The README is exempt, because [D-1082](decisions.md#repository-release-and-documents) keeps its authorship line.

The following command adds a name to the list without writing the name into any file of the repository:

```sh
echo "Ana Ficticia" | uv run python -m tools.names_check --digest >> ~/.config/pacha/forbidden-names.sha256
```

## Vale fails a banned habit and warns on the rest

Each rule of `.vale/styles/PACHA/` cites the habit of the writing directive that it checks. The following table gives each rule and its level; an error fails the commit, and a warning asks the writer to read the sentence again:

| Rule | Habit it flags | Level |
| --- | --- | --- |
| `Hype`, `Modifiers`, `Transitions`, `ThroatClearing`, `Coaching` | Banned habits 7, 15, 6, 4 and 16: hype words, empty modifiers, padding transitions, openers that delete with no loss, and a coaching tone. | Error |
| `WeakOpeners`, `Dashes`, `NotButY` | Banned habits 14, 10 and 11: a sentence that opens with `there is` or `it is`, more than one dash-bounded aside, and the `not X but Y` frame. | Error |
| `PlainWords`, `Headings`, `Placeholders`, `Corrida` | Channel 2, rules 10 and 14; a placeholder such as `TODO`; and the Spanish word that screen texts never use ([coding rules](contributing.md)). | Error |
| `BarePronoun`, `Settle` | Part G, rule 17, a sentence that opens with a bare `It`, `They` or `This`; and `settle`, where a field becomes Final. | Warning |
| `Rhetorical`, `Hedges`, `Nominalizations`, `Prepositions` | Banned habits 12, 3, 13 and 17, which a pattern only suggests. | Warning |

The heading rule stays off in `docs/adr/`, because an ADR ends with the section «Notes» of its template. `BarePronoun` warns, because on 12 November 2026 180 sentences of the existing pages open with a bare pronoun. A docs task that rewrites them raises the rule to an error.

## A silenced check states its reason on the same line

The hook `silenced-checks` reads the silencing comments of each language and fails when the rest of the line holds fewer than three words. Rule codes such as `T201` or `MD013` do not count as words. In Python, only real comments count, so a test may hold such a comment inside a string. The following lines pass:

```text
print(summary)  # noqa: T201 -- the summary of check.sh reads this output.
import subprocess  # nosec B404 # the helper runs the repository's own tools.
<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters -->
#[allow(clippy::cast_possible_truncation, reason = "points stay under 2^31")]
```

Bandit reads every word after `nosec` as a rule code, so its reason follows a second `#`.

## Each flow of a written use case needs its scenario

`tools/scenario_flows.py` reads the flows of each page of `docs/use-cases/`: the main flow, and each row or item of «Variants» and «Exceptions». Each scenario must carry one use-case tag, such as `@UC-14`, and a flow tag: `@main`, a basic path such as `@main-create`, as `ssd/op_map.json` names them, or `@V1` and `@E2`. A tag inherited from the feature, the rule or the examples counts. The check fails on the following faults:

- A scenario without its use-case tag, with two use-case tags, or without a flow tag.
- A tag that names a use case without a page, or a flow that the page does not list. UC-51 and UC-52 have no page yet, so their scenarios fail until their pages arrive.
- A use case with scenarios whose page lists a flow that no scenario tags.

A use case without any scenario passes, because the QA agent writes the scenarios one group of use cases at a time. `python -m tools.scenario_flows --all` also fails for such a use case, as the release gate requires one scenario per flow ([D-412](decisions.md#phase-2-requirements-september-to-november-2026)).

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

## scripts/check.sh runs the same hooks

The check `pre-commit` of `scripts/check.sh` runs `pre-commit run --all-files`, so a pull request meets every rule that its commits met. The check `commit-messages` runs the hooks of the stage `commit-msg` on each commit of the branch since main. A new static tool therefore enters as a hook in `.pre-commit-config.yaml`, and both places run it ([repository layout](repository-layout.md)).
