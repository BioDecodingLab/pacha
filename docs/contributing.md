<!-- markdownlint-disable-file MD013 --> <!-- reason: a table row stays on one line, so the 80-character limit cannot apply to the tables -->

# Guide for contributors

## Overview

This guide tells a contributor how a change enters PACHA. The change goes on its own branch, through a pull request, past the tools of [D-1105](decisions.md#rules-of-the-code). Its text follows channel 2, its page of `docs/` changes with it, and it keeps to the points C1 to C26. [D-1084](decisions.md#repository-release-and-documents) puts every change on a branch and keeps every branch, because the branches are the project's history. [D-1105](decisions.md#rules-of-the-code) lints and formats every file before it is committed. [D-1063](decisions.md#rules-of-the-code) makes channel 2 of the writing directive mandatory and has every comment state its reason, so a developer who reads only the code understands why it does what it does. [D-1063](decisions.md#rules-of-the-code) sets C1 to C6 and [D-1066](decisions.md#rules-of-the-code) sets C7 to C26, each point of [D-1066](decisions.md#rules-of-the-code) reopenable by its number. A version tag builds the three systems' installers on GitHub's machines ([D-1104](decisions.md#repository-release-and-documents)). Until 1 June 2027, only the repository's collaborators take part, under the code of conduct and the security policy at the repository's root (C25 of [D-1066](decisions.md#rules-of-the-code)). A release tag also signs each installer's version record with PACHA's release key, as [the section on the release key](#the-release-key-signs-each-installers-version-record-at-a-release-tag) says. The testing strategy has its own page: [testing.md](testing.md).

PACHA ships in Spanish and English ([D-466](decisions.md#phase-2-requirements-september-to-november-2026)), so each new screen text comes with its English in the same pull request. [The section on the twins](#each-screen-text-has-an-english-twin-beside-its-spanish-file) shows how.

## Background

The following table defines each term the guide relies on. Tool and practice names that the glossaries lack take their definition from the decision that adopts them.

| Term | Definition | Example |
| --- | --- | --- |
| code of conduct and security policy | The code of conduct says how people behave in the project's spaces and how to report a breach. The security policy says how to report a vulnerability without making it public. | `SECURITY.md` sends a reader to the Security tab's button «Report a vulnerability». |
| issue and pull request templates | Files in `.github/` whose text GitHub puts into a new issue or pull request, so that each starts with the project's headings. | `.github/pull_request_template.md` starts a body with «What the change does». |
| pull request | The only way a change reaches main; the reviewer agent reviews it and the coordinating agent merges it ([D-1084](decisions.md#repository-release-and-documents)). | A task's pull request closes its issue with «Closes #n» ([D-1102](decisions.md#repository-release-and-documents)). |
| merge commit | The kind of merge that the coordinating agent uses, and the only one that the repository offers; no merge uses the delete-branch option ([D-1084](decisions.md#repository-release-and-documents), [ADR-0044](adr/0044-make-the-repository-public.md)). | The branch of a merged change stays as history. |
| ruleset | A named set of GitHub rules on branches or tags that no account may bypass ([ADR-0044](adr/0044-make-the-repository-public.md)). | The ruleset on main refuses a merge without the status pacha/checks. |
| coordinating agent | The agent that plans the queue, reviews through the reviewer agent and merges (coding brief). | It alone merges, so no contributor merges a pull request. |
| Conventional Commit | A commit message whose first line reads `type(scope): summary`, the format that commitlint checks (C6 of [D-1063](decisions.md#rules-of-the-code), C21 of [D-1066](decisions.md#rules-of-the-code)). | `docs(contributing): condense the testing strategy and the guide for contributors` |
| trunk-based development | Short branches, merged by pull request when every check passes (C20 of [D-1066](decisions.md#rules-of-the-code)). | A change to one page lives on one short branch. |
| Semantic Versioning | The numbering of releases; a version tag builds the installers and a release (C24 of [D-1066](decisions.md#rules-of-the-code)). | A version tag builds the installers on GitHub's machines ([D-1104](decisions.md#repository-release-and-documents)). |
| release candidate | A version that may become a release once its installers pass; its tag carries a pre-release part after a hyphen. | `v1.0.0-rc.1` builds the three installers without the release gate. |
| Ed25519 signature | A digital signature that a private key makes and that anyone who holds the public key can check; it fails if any signed byte changes ([architecture](architecture.md#background)). | The release key signs a version record's text, and the public half checks it. |
| DER form | The compact binary form in which a key is written, under the distinguished encoding rules ([synchronisation and membership](design/synchronisation-and-membership.md#background) defines DER). | `openssl pkey -pubout -outform DER` writes the public half in DER form, and `PUBLIC_HALF` holds it as base64 text. |
| PEM form | The text form of a key: its DER bytes in base64, between a line that says BEGIN and a line that says END, so that a text file or a secret can hold it. | `release.pem` holds the private half in PEM form, and the secret `RELEASE_SIGNING_KEY` holds the same text. |
| release key | The Ed25519 key pair that signs each version record. Its private half lives only in GitHub's encrypted secrets, and PACHA carries the public half (C26 of [D-1066](decisions.md#rules-of-the-code), C50 of [D-1075](decisions.md#repository-release-and-documents)). | PACHA installs a version only when the public half checks its record's signature. |
| version record | The signed JSON file that names one installer by its file name, size and SHA-256, with the version and its notes ([D-1097](decisions.md#design-points-fixed-before-the-code)). | `PACHA-1.0.0-x64.exe.version-record.json` |
| SQLCipher | A version of SQLite that encrypts each file. The core opens every local file with it, so the installer carries it inside the core ([D-880](decisions.md#phase-2-requirements-september-to-november-2026)). | Without the key, a file of the data folder is no database. |
| packed core | The Python core that PyInstaller packs into one folder with its libraries, so that it runs without an installed Python ([architecture](architecture.md#where-each-part-runs)). | `resources/core/pacha-core` inside an installed PACHA. |
| smoke journey | A short end-to-end journey that touches every part of PACHA, run where the full set of journeys costs too much. | `window/e2e/installed-app.spec.ts` starts the installed PACHA, gets an answer from its core, closes the window into the tray and quits. |
| AppImage, disk image and ad hoc signature | An AppImage is a Linux program in one file that runs without an install. A disk image is the file through which macOS hands out a program; an ad hoc signature signs it with no paid Apple identity. | `PACHA-1.0.0-arm64.dmg` holds `PACHA.app`, which a person drags out and approves once in System Settings. |
| architecture decision record (ADR) | A short record of one decision of the architecture, with its context, the decision and its consequences. | Every comment in PACHA's code states its reason in words and cites the ADR that keeps the decision ([D-1063](decisions.md#rules-of-the-code)). |
| docstring in Google's format | The docstring that every public module, class and function carries (C4 of [D-1063](decisions.md#rules-of-the-code)). | A docstring that restates the signature fails review. |
| text file and twin | A text file holds the Spanish texts of one screen of the window. Its twin holds the same texts in English, in the same folder ([ADR-0046](adr/0046-put-an-english-twin-beside-each-text-file.md)). | `home/texts.ts` is a text file, and `home/texts.en.ts` is the name of its twin. |
| page of the window | The document that the Electron window loads. It keeps one language until it loads again, and an English page shows the English texts. | The address of an English page says `?language=en`. |
| NewType | A Python type that gives a base type a new name, so a type checker refuses one kind of identifier where another belongs (Robust Python, Ch. 4). | BatchId = NewType("BatchId", str) keeps a batch's identifier out of a parameter that takes a PersonId. |
| enumeration | A type whose values form a closed list, written in Python as an Enum (Robust Python, Ch. 8). | DeploymentState holds the four states of a deployment: Active, Ended, Ingested and Archived. |
| data class | A Python class, marked @dataclass, that holds a record of named fields (Robust Python, Ch. 9). | DatasetRequest holds the dataset request that get_dataset_preview receives. |
| protocol | The interface that a module declares for each outside service it uses, so that tests plug in fakes (C12 of [D-1066](decisions.md#rules-of-the-code)). | A protocol for the cloud store lets a test plug in a fake. |
| composition over inheritance | Building a class from the objects it holds, instead of inheriting from a parent; inheritance stays for where the child can replace its parent everywhere (C11 of [D-1066](decisions.md#rules-of-the-code)). | A class that needs the cloud store holds a protocol for it (C11, C12 of [D-1066](decisions.md#rules-of-the-code)). |
| Strategy and Template Method | Two patterns: Strategy for what varies, Template Method for fixed sequences (C17 of [D-1066](decisions.md#rules-of-the-code)). | C17 allows no outside code loaded at run time to supply the varying part. |
| event bus | A component that hands each new event to the parts that subscribe to its type, so the part that writes the event does not know who listens. | When Media writes that a card was imported, the event bus hands the record to Models and datasets ([D-833](decisions.md#phase-2-requirements-september-to-november-2026), [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| modular monolith | One program whose code is split into modules by domain that talk only through public interfaces. | PACHA's seven modules live in one Python core, and import-linter refuses any import across them ([D-1039](decisions.md#technology-of-the-modules)). |
| Ruff | The linter and formatter of the Python code; its complexity rule replaces mccabe ([D-1051](decisions.md#technology-of-the-modules)). | mccabe has had no release since January 2022. |
| mypy in strict mode | The type checker of the Python code; it fails on any value without a declared type (C3 of [D-1063](decisions.md#rules-of-the-code)). | A function without annotations fails the check. |
| import-linter | The checker of the allowed directions between modules (C14 of [D-1066](decisions.md#rules-of-the-code)). | It checks the seven modules of the Python core ([D-1039](decisions.md#technology-of-the-modules)). |
| Pydantic | Pydantic 2, in strict mode, checks the data at every boundary of PACHA ([D-1047](decisions.md#rules-of-the-code)). | The shared kernel holds the Pydantic models of the record envelope and the typed identifiers ([D-1050](decisions.md#technology-of-the-modules)). |
| tsc, ESLint and Prettier | The type checker, the linter and the formatter of the TypeScript code: `tsc --noEmit` in strict mode, ESLint with typescript-eslint, react-hooks and jsx-a11y, and Prettier ([D-1105](decisions.md#rules-of-the-code)). | jsx-a11y runs while a screen is written. |
| rustfmt and clippy | The formatter and the linter of the Rust code; clippy runs with warnings denied ([D-1105](decisions.md#rules-of-the-code)). | The Rust crate holds the three loops of [D-1046](decisions.md#technology-of-the-modules). |
| Vale and markdownlint | Vale is the prose checker of `docs/`, with rules taken from the banned list of the writing directive; markdownlint checks the Markdown ([D-1105](decisions.md#rules-of-the-code), C31 of [D-1070](decisions.md#repository-release-and-documents)). | A page that breaks the directive fails review as a failing test does ([D-1105](decisions.md#rules-of-the-code)). |
| commitlint | The checker of Conventional Commits ([D-1105](decisions.md#rules-of-the-code)). | It checks the Conventional Commit of every pull request (C21 of [D-1066](decisions.md#rules-of-the-code)). |
| gitleaks | The scanner that guards against secrets, with the list of forbidden paths ([D-1105](decisions.md#rules-of-the-code), C22 of [D-1066](decisions.md#rules-of-the-code)). | gitleaks runs before every commit, and `scripts/check.sh` runs it again on the files and the whole history ([checks.md](checks.md)). |
| continuous integration (CI) | The checks on GitHub that a pull request must pass before the coordinating agent merges it ([D-1103](decisions.md#repository-release-and-documents)). | CI runs the secret scanner again after the local hooks (C22 of [D-1066](decisions.md#rules-of-the-code)). |
| pre-commit | The tool that runs the hooks of `.pre-commit-config.yaml` before each commit, on each commit message and before each push ([D-1047](decisions.md#rules-of-the-code), [D-1103](decisions.md#repository-release-and-documents)). | `uv run pre-commit install` installs the hooks once per clone, the first protection of main ([checks.md](checks.md)). |
| channel 2 | The part of the writing directive for technical writing: documentation, READMEs, design documents, code explanation, commit messages and API references. | Every comment, docstring and commit message follows it ([D-1063](decisions.md#rules-of-the-code)). |
| Paramedic Method | A way to cut a heavy sentence: circle prepositions and "is" forms, find the action, put it in a simple active verb, start fast, cut. | "There is a need for the initialization of the cache to be performed at startup" becomes "Initialize the cache at startup." |
| nominalization | An action noun in -tion, -ment or -ance where a verb would do. | "The initialization of the cache" becomes "initialize the cache". |
| Mermaid | The text format in which `docs/` draws its diagrams, next to draw.io ([D-1069](decisions.md#repository-release-and-documents)). | The diagram below is Mermaid. |
| pair format | A review table with one row per pair of related elements, giving the pair's small drawing, its elements, the decisions behind it, how each side reads it and a Review flag ([D-1080](decisions.md#the-model-and-how-it-is-reviewed)). | A page that shows how parts relate uses it ([D-1108](decisions.md#repository-release-and-documents)). |

## A change reaches main on its own branch, through a pull request

The following diagram shows the path of one change:

```mermaid
flowchart LR
    ISSUE["Task: an issue<br/>on the project board"] --> BRANCH["Own branch"]
    BRANCH --> EDIT["Code, tests and<br/>the page of docs/"]
    EDIT --> HOOKS["Commit: pre-commit<br/>hooks run"]
    HOOKS --> PR["Pull request:<br/>Closes #n"]
    PR --> CI["Checks on GitHub"]
    CI --> REVIEW["Reviewer agent<br/>reviews"]
    REVIEW -->|"rejects"| EDIT
    REVIEW --> MERGE["Coordinating agent merges<br/>with a merge commit"]
    MERGE --> MAIN["main"]
```

The following rules govern the path. Each carries its reason:

| Rule | Reason or source |
| --- | --- |
| Work on a branch of your own. A change reaches main only through a pull request. | The branches are the project's history ([D-1084](decisions.md#repository-release-and-documents)). |
| Never delete a branch, on GitHub or locally, and never merge with the delete-branch option. | The branches are the project's history ([D-1084](decisions.md#repository-release-and-documents)). |
| Never push to main, never merge, never skip a hook with `--no-verify`. | The project's own checks protect main: the coordinating agent alone merges, and a hook stops pushes to main ([D-1103](decisions.md#repository-release-and-documents), [D-1078](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). From 1 December 2026, a ruleset on main also refuses, for every account, any change that is not a merge commit of a pull request with the status pacha/checks ([ADR-0044](adr/0044-make-the-repository-public.md)). |
| Make one Conventional Commit per pull request. | C21 of [D-1066](decisions.md#rules-of-the-code) sets the rule, and commitlint checks the format (C6 of [D-1063](decisions.md#rules-of-the-code), [D-1105](decisions.md#rules-of-the-code)). |
| End the commit message with a Co-Authored-By line that names your model. Put no emoji and no attribution footer in the pull request title or body. | The commit's co-author line is the attribution. The check `docs-rules` fails a body that holds either ([checks.md](checks.md)). |
| Write the pull request's body under the headings of `.github/pull_request_template.md`, and a new issue under those of its template in `.github/ISSUE_TEMPLATE/`. | The templates keep the form that the project's tasks and pull requests already take, so a reviewer finds each part under its heading (C25 of [D-1066](decisions.md#rules-of-the-code)). |
| Pick up a task from its issue, and close the issue with «Closes #n» in the pull request. | GitHub holds the work, and the project board moves each issue from the backlog to done ([D-1102](decisions.md#repository-release-and-documents)). |
| Keep the branch short, and merge it when every check passes. | Trunk-based development (C20 of [D-1066](decisions.md#rules-of-the-code)). |
| Update the page of `docs/` that your change touches, in the same pull request. | The reviewer rejects a pull request that leaves its page stale ([D-1108](decisions.md#repository-release-and-documents), C31 of [D-1070](decisions.md#repository-release-and-documents)). |
| State the date of the last release of any new dependency in the pull request. | Every dependency must be well maintained, with a release in the last twelve months ([D-1051](decisions.md#technology-of-the-modules)). |
| Where the design is silent, follow the book and say so in the pull request. | The design is the authority, and the coding brief asks that nothing be invented. |

## Only collaborators take part until 1 June 2027

PACHA takes no outside contributions before its first release. Until 1 June 2027, only the repository's collaborators can open issues or pull requests, or comment, and the workflows of a pull request from outside the repository wait for a maintainer's approval ([ADR-0044](adr/0044-make-the-repository-public.md)). C25 of [D-1066](decisions.md#rules-of-the-code) asks for the files of a serious open-source project without naming them, so the following table gives the four files that GitHub's community standards list beside `README.md`, `LICENSE` and a guide for contributors:

| File | What it holds |
| --- | --- |
| `CODE_OF_CONDUCT.md` | How people behave in the project's spaces, adapted from the Contributor Covenant 3.0 under its licence CC BY-SA 4.0, and the two channels for reporting a breach. |
| `SECURITY.md` | How to report a vulnerability privately, through the Security tab, and the guards that already run on the code. |
| `.github/ISSUE_TEMPLATE/` | The templates of a task and of a fault, and a link from the chooser of new issues to the private report of a vulnerability. |
| `.github/pull_request_template.md` | The headings of a pull request's body, from «What the change does» to «Closes #n». |

The code of conduct and the security policy name the maintainers of the repository on GitHub as their contact, and none of the four files names a person, an e-mail address or an institution of the project ([D-1082](decisions.md#repository-release-and-documents), C22 of [D-1066](decisions.md#rules-of-the-code)).

## Every change passes the tools of [D-1105](decisions.md#rules-of-the-code)

[D-1105](decisions.md#rules-of-the-code) lints and formats every file before it is committed. The hooks of pre-commit run the checks before each commit, `scripts/check.sh` runs them again for each pull request, and a reviewer rejects any failure (section 2 of the coding rules, [checks.md](checks.md)). The following table lists the tools by area:

| Area | Tools | What they guard |
| --- | --- | --- |
| Python | Ruff for lint and format; mypy in strict mode; import-linter | Style and complexity; declared types; the allowed directions between modules (C14 of [D-1066](decisions.md#rules-of-the-code)) |
| TypeScript and React | `tsc --noEmit` in strict mode; ESLint with typescript-eslint (strict, type-checked), react-hooks and jsx-a11y (strict); Prettier | Types, style and accessibility faults while a screen is written ([D-1105](decisions.md#rules-of-the-code)) |
| Rust | rustfmt; clippy with warnings denied | Format and lint of the three loops ([D-1046](decisions.md#technology-of-the-modules)) |
| Text and history | Vale and markdownlint for `docs/`; the writing rules of `tools/docs_rules.py`; commitlint | The writing directive, the Markdown, the decision links and Conventional Commits |
| Secrets and names | gitleaks and the list of forbidden paths; a names check that compares hashed tokens | Nothing private enters (C22 of [D-1066](decisions.md#rules-of-the-code)); no forbidden name appears in the repository ([D-1082](decisions.md#repository-release-and-documents)) |

The test tools have their own page: [testing.md](testing.md). Three more rules apply:

- Silence no check without a reason in words on the same line. A bare `# noqa`, `# type: ignore`, `// eslint-disable` or `#[allow(...)]` fails review.
- Pass every local check before you open the pull request: `bash scripts/check.sh` runs them in parallel and prints one line per check ([repository-layout.md](repository-layout.md)).
- Follow the Robust Python practices C7 to C18 of [D-1066](decisions.md#rules-of-the-code), which [D-1105](decisions.md#rules-of-the-code) makes mandatory.

## A version tag builds the three installers on GitHub's machines

A version tag, such as `v1.0.0`, starts `.github/workflows/installers.yml`, which builds every installer on GitHub's machines ([D-1104](decisions.md#repository-release-and-documents), C24 of [D-1066](decisions.md#rules-of-the-code)). A tag with a pre-release part, such as `v1.0.0-rc.1`, marks a release candidate, and the installers take the tag's version without its `v`. Each job runs `bash scripts/installer.sh`, which builds the installer, installs it, tests the packed core and runs the smoke journey on the installed PACHA. The packed core runs only on the system and the processor that built it, so each installer has a machine of its own. The following table gives the three jobs:

| Job | Machine | Installer | How the job installs it |
| --- | --- | --- | --- |
| Linux AppImage | Ubuntu 24.04 | `PACHA-<version>-x86_64.AppImage` | Not at all: an AppImage runs where it lies (C48 of [D-1075](decisions.md#repository-release-and-documents)). |
| Windows installer | Windows Server 2025 | `PACHA-<version>-x64.exe`, unsigned | A silent install for the person alone, into a folder of the job's own (C46 of [D-1075](decisions.md#repository-release-and-documents)). |
| macOS for Apple silicon | macOS 15 | `PACHA-<version>-arm64.dmg`, signed ad hoc, which macOS refuses to open before macOS 14 | `PACHA.app` copied out of the disk image, as a person drags it (C47 of [D-1075](decisions.md#repository-release-and-documents)). |

The following rules govern the build:

- Linux and Windows fetch FFmpeg 9.0.2 under the LGPL from the builds that the FFmpeg-Builds project publishes on GitHub. The project deletes each daily build after 14 days and keeps each month's last build, so `tools/installer_parts.py` pins a month's last build. That project builds no macOS libraries, so the macOS machine builds FFmpeg 9.0.2 from its signed source under the LGPL, version 3, with no outside library except macOS's own zlib.
- An installer's name must carry its version, so a build that lost the tag's version fails before any test runs.
- The core asks the operating system's secure store for the key of its files at every start ([D-880](decisions.md#phase-2-requirements-september-to-november-2026)), and a build machine may have no such store. `scripts/installer.sh` therefore writes keyring's own configuration file, which names the tests' store in a file, and removes it at the end. The script stops when a person already wrote such a file.
- Intel Macs get no disk image yet, although C47 of [D-1075](decisions.md#repository-release-and-documents) asks for one. ONNX Runtime's last wheel for them, 1.23.2, dates from October 2025 and fails the twelve-month rule of [D-1051](decisions.md#technology-of-the-modules).
- The installers carry no code-signing certificate, so Windows warns before it installs one ([D-1065](decisions.md#repository-release-and-documents)). Making the repository public on 1 December 2026 bought no certificate ([ADR-0044](adr/0044-make-the-repository-public.md)). The release key signs each installer's version record instead, as the next section says.
- The installers stay one day among the run's files, for a person to try and for a coordinator to copy, as the next section says ([D-1074](decisions.md#repository-release-and-documents)). GitHub counts that storage by the hour against the account's 500 MB: one day of the three installers, about 900 MB, uses about 22 of the month's 372 GB-hours.
- No push and no pull request starts the workflow, a rule set while the private repository had few free minutes ([ADR-0028](adr/0028-private-repository-until-the-preprint-superseded.md)). Its runs have cost nothing since the repository went public, yet the workflow keeps its starts ([ADR-0044](adr/0044-make-the-repository-public.md)). A person may start it by hand. A ruleset refuses every version tag until the coordinator opens it for the release, and a task never pushes one.
- The test strategy estimates a candidate tag at about 65 minutes ([testing](testing.md#the-same-tests-run-on-three-systems)). The last test run on the three systems took 4 minutes on Linux, 7 on Windows and 7 on macOS, and such runs have cost nothing since the repository went public ([ADR-0044](adr/0044-make-the-repository-public.md)).

## The release key signs each installer's version record at a release tag

A release tag, such as `v1.0.0`, starts the job `sign` of `.github/workflows/installers.yml` once the three installers exist. The job writes one version record for each installer and signs it with PACHA's own release key ([D-1097](decisions.md#design-points-fixed-before-the-code), C50 of [D-1075](decisions.md#repository-release-and-documents)). A record names its installer by file name, size and SHA-256, so the signature covers the installer too. PACHA checks that signature before it offers or installs a version ([D-592](decisions.md#phase-2-requirements-september-to-november-2026)). A candidate tag, such as `v1.0.0-rc.1`, gets no record, because a version with a suffix is no version that PACHA offers (C24 of [D-1066](decisions.md#rules-of-the-code), the row «Version numbers» of [the Desktop shell's design](design/desktop-shell.md#what-the-code-keeps-beyond-the-design)).

The following table says where each half of the key lives:

| Half | Where it lives | Who reads it |
| --- | --- | --- |
| Private | GitHub's encrypted secret `RELEASE_SIGNING_KEY`, in PEM form (C26 of [D-1066](decisions.md#rules-of-the-code)). | The step «Write and sign one version record for each installer», through its environment and nowhere else. |
| Public | `PUBLIC_HALF` in `src/pacha/desktop_shell/release_key.py`, as the base64 text of the key's DER form. | `scripts/installer.sh` writes it into the installer, and the window hands it to the core. A core given an empty half, or started by no window, reads the constant itself and refuses every version record while the constant is empty; `tools/release_sign.py` refuses a private half that does not match the constant. |

A person with admin rights makes the key once, on a computer that nobody else uses. The following steps make it, and no agent runs them:

1. Make the key in a new empty folder: `openssl genpkey -algorithm ed25519 -out release.pem`.
2. Store the private half as the secret: `gh secret set RELEASE_SIGNING_KEY < release.pem`.
3. Print the public half: `openssl pkey -in release.pem -pubout -outform DER | base64 -w0`. Put its output between the quotes of `PUBLIC_HALF` in a pull request of its own.
4. Delete `release.pem`. GitHub's secret is then the only copy of the private half.

An installed PACHA accepts only versions that its own public half checks. A new key therefore reaches a computer only through an installation by hand, and a lost private half strands every installed PACHA in the same way.

The following rules govern the job:

- The job refuses every version while `audit-exceptions.json` lists a flaw that pip-audit may pass, so no signed version carries one ([D-1114](decisions.md#how-the-coding-runs)). Lock the fixed release and remove the entry before the release tag.
- Only one step reads the secret, and it reads it through an environment variable, so no argument or log line holds it. The tool prints no part of the key, and a test runs it over invented keys to show that.
- The tool refuses to sign when the secret is not the key whose public half the repository holds, so a wrong secret fails the job before any record exists.
- The tool reads each record back as PACHA reads it and checks the signature with the public half, so a record that PACHA would refuse never leaves the job.
- The notes of a record come from the section of `CHANGELOG.md` headed with the tag's version, such as `## 1.0.0`. The job fails when the section is missing or empty.
- `--store-needs` in the workflow names the oldest version that reads every record file once the release is out ([D-592](decisions.md#phase-2-requirements-september-to-november-2026)). Raise it in the pull request of a release that writes a new format of record file.
- The records stay one day among the run's files as `version records`, beside the installers. A coordinator of each organisation copies both into its folder of releases within that day, as the following steps say.
- The job installs only the group `release` of `pyproject.toml`, which holds cryptography and pydantic, and keeps no cache, so no other package runs beside the key.

A coordinator of each organisation puts a release into the organisation's folder of releases. The release run holds no credential of any organisation's cloud store, and only the coordinator of the repository changes its secrets (C26 of [D-1066](decisions.md#rules-of-the-code); [D-1074](decisions.md#repository-release-and-documents); the planner's point under [D-1114](decisions.md#how-the-coding-runs)). The following steps do it, within the day that GitHub keeps the run's files:

1. Sign in to GitHub, open the run of the version's tag in GitHub Actions, and download its four artifacts: one for each installer and `version records`.
2. Unpack the four ZIP files that GitHub gives, since PACHA reads no ZIP file. They hold three installers and three version records.
3. Open the organisation's folder «PACHA · name», then its folder `shared`, and make the folder `releases` there if it is missing.
4. Copy the three installers into `releases`, and then the three version records, with their names unchanged and no subfolder. Each record then lies beside its installer, such as `PACHA-1.0.0-x64.exe.version-record.json` beside `PACHA-1.0.0-x64.exe`.

The installers go first because each computer looks once a day at its own time. A look that finds a record without its whole installer ends the download Failed, and that computer looks again a day later or at PACHA's next start.

PACHA offers the newest version whose record the release key signed, so the files of older versions may stay.

## Every text a person reads follows channel 2 of the writing directive

The directive covers comments, docstrings, `docs/`, ADRs, commit messages, pull request titles and bodies, test names, Gherkin scenarios, error messages and screen texts ([D-1063](decisions.md#rules-of-the-code), the coding brief). A text that breaks it fails review as a failing test does ([D-1105](decisions.md#rules-of-the-code)). Screen texts are in Spanish, in sentence case, and never use the word `corrida`: use «ejecución» (section 3 of the coding rules).

Every comment states its reason in words and cites its ADR, because a developer who reads only the code needs the reason, and the ADR keeps the history of the decision ([D-1063](decisions.md#rules-of-the-code)). A comment that repeats what the code does fails review. For example:

> Votes add whole millionths, so every computer reaches the same total (ADR-014).

A reference alone, such as "(ADR-014)", never replaces the reason ([D-1063](decisions.md#rules-of-the-code)).

The following table gives the 20 rules of channel 2, numbered as in the directive:

| Group | Rules |
| --- | --- |
| Terms and lists | 1 Define new terms on first use, and link if the term already exists. 2 Introduce every list and table with a sentence that ends in a colon; prefer "following". 3 Convert embedded "or" and "and" lists into bulleted or numbered lists. 4 Use numbered lists for ordered steps and bulleted lists for unordered sets. |
| Paragraphs | 5 Write 3 to 5 sentences, never more than about 7, and avoid strings of one-sentence paragraphs. 6 State the topic in the lead sentence. 7 Keep one topic per paragraph, and do not foreshadow or rehash. |
| Reader | 8 Define the audience and what it already knows before writing. 9 Name the step that experts skip. 14 Write for the reader who skims, with meaningful headings and front-loaded information: a heading says "Why the loader retries twice", and "Notes" fails. |
| Words | 10 Prefer short, common words: `use`, not `utilize` or `leverage`; `create`, not `instantiate`. 12 Repeat the noun if a pronoun sits more than 5 words from it or another noun intervenes. 13 Distinguish "that" (restrictive) from "which" (non-restrictive). |
| Sentences | 11 Give each sentence one clause of logic. 17 Apply the Paramedic Method to every heavy sentence. 18 Begin with familiar information and end with the new. 19 Put the emphasis at the sentence's end. |
| Examples, cuts and tables | 15 Illustrate with a minimal, concrete example. 16 Draft, then cut 30% or more. 20 Use tables for anything with parallel structure, label every column, and keep each cell to two sentences. |
| Also from the chat channel | Answer first. Use characters as subjects and actions as verbs. Kill nominalizations. Prefer the active voice. Give one idea to each sentence. State uncertainty once. Allow one parenthetical per sentence. Use one term per concept, repeated exactly. |

The directive bans the habits in the following table. A habit fails review when it appears:

| Group | Banned habits |
| --- | --- |
| Padding | Verbosity: the passage survives a 30% cut. Throat-clearing openers such as `It's worth noting that`. Restating the question. Padding transitions such as `Furthermore`, `Moreover` and `As we can see`. Meaningless modifiers: `actually`, `basically`, `really`, `quite`, `very`, `generally`. |
| Tone | Hype adjectives: `powerful`, `seamless`, `game-changing`, `revolutionary`, `cutting-edge`. Second-person coaching such as `let's dive in`. Rhetorical questions. Argumentative framing when informing. False balance. Unsolicited caveats. Two or more hedges in one clause. |
| Structure | More than one dash-bounded aside in a sentence. `Not X but Y` constructions. Nominalizations. Weak `there is`, `there are` and `it is` openers. Strings of three or more prepositional phrases. |

The directive sets the following targets:

| Measure | Target |
| --- | --- |
| Average sentence | 15 to 20 words in technical prose; 15 to 22 in documents, with a cap near 40 |
| Paragraph | 3 to 5 sentences, with a ceiling of about 7 |
| Passive voice | Under one sentence in three |
| Hedges | Near zero per 100 words |
| Cut from a first draft | A third or more |

Pages of `docs/` also follow Part G of the directive, which governs documents. Put the main message in the first two lines, and give headings that state the finding or the action. Keep to three heading levels and about five items per list. Put conditional or comparative content in a table, bold only navigation labels or warnings, give every number a baseline, a comparison or a magnitude, and define every acronym.

Before you commit, run the following checklist over every sentence you wrote:

1. Point first.
2. Characters as subjects, actions as verbs.
3. Old before new, emphasis at the end.
4. Paramedic pass done.
5. A third cut.
6. Claim strength calibrated.
7. Banned list scanned.
8. Lists and tables introduced and parallel, terms consistent, pronouns clear.
9. Grammar and spelling checked.

## Each screen text has an English twin beside its Spanish file

The texts of a screen stand in a text file, and their English stands in its twin ([ADR-0046](adr/0046-put-an-english-twin-beside-each-text-file.md)). The following invented text file holds a title and two texts that show a number:

```ts
// window/src/renderer/screens/example/texts.ts
export const WORK = {
  title: 'Trabajo pendiente',
  progress: (done: number, total: number) => `${String(done)} de ${String(total)} secuencias`,
  others: (count: number, feminine: boolean) =>
    `${feminine ? 'las otras' : 'los otros'} ${String(count)}`,
} as const;
```

The following twin gives the same texts in English:

```ts
// window/src/renderer/screens/example/texts.en.ts
/**
 * The English twin of `texts.ts`: an English page shows these texts in place of the Spanish
 * ones, and the two files stand side by side so that a change of one shows the other (D-466).
 */

import type { TwinOf } from '../../text/text-twin.ts';
import type * as Spanish from './texts.ts';

export const WORK: TwinOf<typeof Spanish.WORK> = {
  title: 'Pending work',
  progress: (done, total) => `${String(done)} of ${String(total)} sequences`,
  others: (count, _feminine) => `the other ${String(count)}`,
};
```

A component imports `./texts.ts` and never names the twin. The plugin of `window/scripts/text-twins.ts` answers that import with the English texts on an English page and with the Spanish ones otherwise. `window/src/renderer/language.ts` alone reads the language from the address. Node scripts and Playwright specs run without the plugin, so they read the Spanish texts.

The main process has no page, so the plugin never runs there, and its texts stand in `window/src/main/texts.ts`, with both languages side by side ([the arbiter's ruling of 30 December 2026](decisions.md#how-the-coding-runs)). The type of that file asks for each text in each language, so `tsc` refuses a missing one, and `texts:check` asks no twin of it. The main process shows the Spanish texts until the switch of the language arrives ([UC-44](use-cases/UC-44.md)).

A new text needs the following steps, all in one pull request:

1. Write the Spanish text in the text file of its screen. A new text file is named `texts.ts`, or with a name that ends in `-texts.ts`.
2. Write the English text under the same name in the twin, with the terms of the [glossary](glossary.md) and British spelling. A new twin opens with one comment that names its Spanish file and says why it stands beside it; every other comment stays in the Spanish file.
3. Give each export of the twin the type `TwinOf<typeof Spanish.NAME>`, so that `tsc` refuses a parameter of another type.
4. Show in English every value that the Spanish text shows, in each of its forms. The check of step 6 reads the forms together, so it passes a plural that says only `photos` while the singular shows the number. Where only Spanish grammar needs a parameter, start its name in the twin with an underscore, as in `_feminine`.
5. In a component, write a date, a number or a list with `pageLocale('es-EC')` of `language.ts`, never with a fixed Spanish locale. An English page then writes with `en-GB`.
6. Run `npm --prefix window run texts:check`, which names each fault with its file and its line ([checks.md](checks.md#each-check-fails-on-one-kind-of-fault)).

A twin may import from its own Spanish file a value that has no language, such as a list of codes, and the check refuses a Spanish text that the twin takes from there. The check knows Spanish by its letters and by the words of `window/scripts/loose-texts.ts`. When it passes a Spanish text, add one of the text's words there.

The list `window/scripts/texts-waiting.json` excuses the texts that had no English when the check reached main. No task adds to that list, and the task that adds the switch of the language deletes it.

## The page of docs/ changes with the code

[D-1067](decisions.md#repository-release-and-documents) puts the important deliverables in `docs/`, extremely concise and clear, and the coding agents update them as they code. The following rules govern a page:

| Rule | Reason |
| --- | --- |
| Write Markdown in English, in channel 2 (C28 of [D-1070](decisions.md#repository-release-and-documents)). | `docs/` is the single source of truth from the first commit (C30 of [D-1070](decisions.md#repository-release-and-documents)). |
| Open the page with "Overview" and "Background": the overview says what the page holds and which decisions shape it, and the background gives each technical term a definition and an example ([D-1108](decisions.md#repository-release-and-documents)). | A reader who does not know a term finds it defined and illustrated ([D-1083](decisions.md#repository-release-and-documents)). |
| Draw diagrams in Mermaid or draw.io, with about a dozen boxes at most (C28 of [D-1070](decisions.md#repository-release-and-documents), [D-1069](decisions.md#repository-release-and-documents)). | [D-1069](decisions.md#repository-release-and-documents) keeps the diagrams of the history, drawn with Mermaid or draw.io. |
| Show how parts relate in the pair format ([D-1108](decisions.md#repository-release-and-documents)). | The pair view serves review ([D-1080](decisions.md#the-model-and-how-it-is-reviewed)). |
| Keep a use case to its actor, goal and numbered steps, with one line per variant, exception and rule. The detailed scenarios live in the Gherkin tests (C29 of [D-1070](decisions.md#repository-release-and-documents)). | The Gherkin tests of [D-1047](decisions.md#rules-of-the-code) hold the scenarios. |
| Cite a decision by its number together with its reason in words. | A bare number carries no meaning for the reader. |
| Put no real data, no name of the organisation, the university or any person, and no word of the project lead or line from a chat in `docs/`. Use roles and invented examples (C32 of [D-1070](decisions.md#repository-release-and-documents), [D-1069](decisions.md#repository-release-and-documents), [D-1082](decisions.md#repository-release-and-documents)). | [D-1069](decisions.md#repository-release-and-documents) anonymises the history that `docs/` keeps, and [D-1082](decisions.md#repository-release-and-documents) keeps every name out of the repository. |
| Write an ADR in `docs/adr/NNNN-title.md`, with the seven sections Title, Status, Context, Decision, Consequences, Governance and Notes, from the decision log, concise and anonymised ([D-1063](decisions.md#rules-of-the-code), [D-1069](decisions.md#repository-release-and-documents)). | The decision log stays private, so the repository keeps its own ADRs ([D-1063](decisions.md#rules-of-the-code)). |

CI checks the links, renders the diagrams, and runs Vale and markdownlint on `docs/` (C31 of [D-1070](decisions.md#repository-release-and-documents)). Before you commit a page, run markdownlint over it.

## What never enters the repository

The following table lists what stays out and the check that guards each item:

| Item | Check and reason |
| --- | --- |
| Secrets, keys and anything private | A secret scanner and a list of forbidden paths run before every commit and in CI (C22 of [D-1066](decisions.md#rules-of-the-code)). The repository has been public since 1 December 2026, so anyone can read its history, and GitHub's push protection refuses a push that holds a key ([ADR-0044](adr/0044-make-the-repository-public.md)). |
| Model weights and real media | C23 of [D-1066](decisions.md#rules-of-the-code) keeps them out; the tests that need real files follow [the rule for real data](testing.md#real-data-stays-outside-the-repository) ([D-1107](decisions.md#repository-release-and-documents)). |
| The name of the organisation or of the university | The software is agnostic of any organisation, so a names check compares hashed tokens and no forbidden name appears in the repository ([D-1082](decisions.md#repository-release-and-documents)). |
| The words of the project lead and anything from a chat | `docs/` holds history in a formal form, without them ([D-1069](decisions.md#repository-release-and-documents)). |

## Points C1 to C6 govern the code and its words

C1 to C26 number the points of the coding talk only ([D-1063](decisions.md#rules-of-the-code)). The following table gives the first six, from [D-1063](decisions.md#rules-of-the-code):

| Point | Rule | Reason or source |
| --- | --- | --- |
| C1 | Write code, names, comments and commit messages in English. Spanish stands only in the Spanish text files of the window, each with [its English twin](#each-screen-text-has-an-english-twin-beside-its-spanish-file). | [D-1063](decisions.md#rules-of-the-code) sets the rule, and [D-466](decisions.md#phase-2-requirements-september-to-november-2026) ships PACHA in both languages. |
| C2 | Take names from the conceptual model, under the rules of intent of Robust Python (Ch. 1, 3, 4, 8, 9 and 10). | [D-1053](decisions.md#the-model-and-how-it-is-reviewed) asks for clear attributes, so the model and the code communicate with their future maintainers. |
| C3 | Declare a type for every value, with mypy and Pydantic 2 in strict mode and immutable data classes inside the modules. | [D-1063](decisions.md#rules-of-the-code) |
| C4 | Write comments that say why and what must stay true, and a docstring in Google's format for every public module, class and function. | [D-1063](decisions.md#rules-of-the-code): a developer who reads only the code understands why it does what it does. |
| C5 | Format and check on every commit. | [D-1105](decisions.md#rules-of-the-code) lints and formats every file before it is committed. |
| C6 | Write Conventional Commits. | commitlint checks them ([D-1105](decisions.md#rules-of-the-code)). |

## Points C7 to C18 are the practices of Robust Python

[D-1105](decisions.md#rules-of-the-code) makes these practices mandatory. The following table gives each point from [D-1066](decisions.md#rules-of-the-code) and its chapter of Robust Python:

| Point | Rule | Chapter |
| --- | --- | --- |
| C7 | Give each kind of identifier a type of its own, and use an empty value only where none is a real case. | Ch. 4 |
| C8 | Use enumerations for fixed lists of values and immutable data classes for plain values. | Ch. 8 and 9 |
| C9 | Write a class only to protect a rule that must always hold, which its constructor checks. | Ch. 10 |
| C10 | Make interfaces easy to use correctly, use a `with` block for whatever must be closed or undone, and write each module's README before its code. | Ch. 11 |
| C11 | Prefer composition to inheritance; inherit only where the child can replace its parent everywhere. | Ch. 12 |
| C12 | Declare a protocol for each outside service a module uses, so that tests plug in fakes. | Ch. 13 |
| C13 | Extend by a new class and one line in a table, without editing working code. | Ch. 15 |
| C14 | Check the allowed directions between modules with import-linter, and force a required order through the structure of the code. | Ch. 16 |
| C15 | Keep retries, timing, logging and progress apart from the business rules. | Ch. 17 |
| C16 | Build the event bus of [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) as the book's simple events; the module that writes a record does not know who listens. | Ch. 18 |
| C17 | Use the Strategy pattern for what varies and the Template Method pattern for fixed sequences, and load no outside code at run time. | Ch. 19 |
| C18 | Write tests that arrange, act, assert and clean up. | Ch. 21 |

## Points C19 to C26 govern the repository

The following table gives the repository points of [D-1066](decisions.md#rules-of-the-code) and the decision that explains each:

| Point | Rule | Reason or source |
| --- | --- | --- |
| C19 | Keep one repository for the window, the core, the worker, the Rust code, the job kit, the documents and the ADRs. | [D-1066](decisions.md#rules-of-the-code) |
| C20 | Practise trunk-based development: short branches, merged by pull request when every check passes. | [D-1084](decisions.md#repository-release-and-documents) keeps each branch as history. |
| C21 | Push nothing directly to main, and make one Conventional Commit per pull request. | [D-1078](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) left the rule to a hook and the coordinating agent, because GitHub's free plan enforced nothing on the private repository. From 1 December 2026, a ruleset on main refuses a direct push for every account ([ADR-0044](adr/0044-make-the-repository-public.md)). |
| C22 | Let nothing private enter, with a secret scanner and a list of forbidden paths before every commit and in CI. | The repository has been public since 1 December 2026, so anyone can read its whole history ([ADR-0044](adr/0044-make-the-repository-public.md)). |
| C23 | Keep model weights and real media out of the repository. | [D-1066](decisions.md#rules-of-the-code) |
| C24 | Use Semantic Versioning, with a version tag that builds the installers and a release. | [D-1104](decisions.md#repository-release-and-documents) builds every installer on GitHub's machines. |
| C25 | Add the files of a serious open-source project before the repository goes public. | [D-1065](decisions.md#repository-release-and-documents) kept the repository private until the preprint, and the project lead made it public on 1 December 2026 ([ADR-0044](adr/0044-make-the-repository-public.md)). The code of conduct, the security policy and the templates of issues and pull requests meet the point ([who takes part](#only-collaborators-take-part-until-1-june-2027)). |
| C26 | Require two-factor sign-in for every account that can change the code, and keep keys only in GitHub's encrypted secrets. | [D-1066](decisions.md#rules-of-the-code) |
