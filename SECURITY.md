<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# Security policy

Report a vulnerability in PACHA privately, through the repository's **Security** tab and its button «Report a vulnerability». Never describe a vulnerability in an issue, a pull request or a comment, because anyone can read them.

## A report concerns the code on main

PACHA has no release and publishes no installer, as the [README](README.md#status) says, so no released version receives fixes. A report therefore concerns the code on the branch `main`, and its fix reaches `main` through a pull request.

## Report a vulnerability in three steps

GitHub's private vulnerability reporting is on. The following steps send a report:

1. Open the **Security** tab of the repository on GitHub.
2. Choose «Report a vulnerability».
3. Describe the fault: the part of PACHA that it touches, the steps that show it, and what an attacker gains.

GitHub keeps the report as a draft advisory, which only the reporter and the maintainers of the repository can read until the maintainers publish it. Use invented names, files and keys in the report and in its proof, never real media or a working key.

## GitHub and the project's checks already guard the code

GitHub runs the first three guards of the following table. `scripts/check.sh` runs the others on every pull request, which must pass them before it merges into `main` ([ADR-0044](docs/adr/0044-make-the-repository-public.md)):

| Guard | What it does |
| --- | --- |
| Secret scanning with push protection | GitHub refuses a push that holds a string shaped like a real service's key or token. |
| Dependabot's alerts | GitHub raises an alert when a package of a lock file has a published advisory. |
| CodeQL's code scanning | GitHub analyses the code on `main` and on every pull request for security faults, and raises an alert for each finding. |
| gitleaks and the forbidden paths | The two checks fail a change that holds a key or a private file, such as a module's database or a real photo. |
| Bandit | Bandit reads the Python code of the core and of the tools for security faults. |
| pip-audit, npm audit and cargo-deny | The three tools check the dependencies of the core, the window and the Rust loops for published flaws. The paragraph below this table says which flaws fail pip-audit and npm audit. |
| The abuser tests | These tests run the abuser scenarios that the threat model places in the pull-request checks, such as a call to the core without the launch key or outside a person's roles, and a record file signed with another computer's key. |

pip-audit fails on every published flaw, and npm audit on each one of high or critical severity. Such a flaw passes only while no update can fix it and a dated exception gives the reason, under the [conditions of each check](docs/repository-layout.md#scriptschecksh-runs-the-pull-request-checks-at-once-and-the-timed-ones-alone). The file `audit-exceptions.json` holds pip-audit's exceptions, and no signed version carries a flaw that it lists.

The [threat model](docs/security/threat-model.md) lists the threats to the local API and the record files, and gives each threat its test and the place where that test runs, or the risk that the project accepts. Several threats to the record files rest on the tamper suite of the release gate, which is not built yet. The [checks page](docs/checks.md) describes the checks of secrets, names and private files.
