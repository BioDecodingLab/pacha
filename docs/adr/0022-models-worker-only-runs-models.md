<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0022: Keep the data in the core and let the worker only run models

## Overview

This record splits Models and datasets in two: the Python core keeps its data and rules, and the models worker only runs the models from job sheets. [D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) amends [D-1050](../decisions.md#technology-of-the-modules) and takes the microkernel shape of Head First Software Architecture. The page gives the job's way in and out.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| microkernel | An architecture with a stable core that holds the domain, and plug-ins that each do one job behind one contract (Head First Software Architecture, Ch. 8). | The core holds the domain, and the worker is the plug-in that runs models. |
| models worker | The process that runs the models; it never opens a database ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The core starts it when a job arrives. |
| job sheet | A message that lists everything one model job needs, so the worker runs it without opening a database ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A training job sheet lists a dataset version's labels, the paths of its media and the settings. |
| pipe | A channel between two processes on one computer that carries a stream of messages. | The core sends job sheets over a pipe. |
| detection, tracking and filling | Three jobs of the worker: a detector finds animals and draws boxes, tracking joins the boxes of one animal into a track ([D-478](../decisions.md#phase-2-requirements-september-to-november-2026)), and filling draws boxes between two boxes of one animal (glossary, fill). | The worker detects the animals of a sequence a person opens. |
| job kit | The bundle that an ML practitioner copies to an HPC: an .sbatch script, the job sheet and a lock file of exact package versions ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The kit carries the same job sheet to the HPC. |
| signed record | A record that the core writes and signs; results become records only in the core (S10 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-265](../decisions.md#records-and-trust)). | A trained model's metrics become a signed record. |

## Status

Accepted. This decision amends [D-1050](../decisions.md#technology-of-the-modules).

## Context

[D-1050](../decisions.md#technology-of-the-modules) placed Models and datasets in the models worker, with its data and its rules.

## Decision

Models and datasets keeps its data and rules in the Python core, in its own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and the models worker only runs the models: detection, tracking, filling, inference, training and evaluation. Each job carries a job sheet that lists everything it needs, such as a dataset version's labels, the paths of its media and the settings. The worker reads the media files, never opens a database, and returns the model and its metrics, which the core turns into signed records. The job kit of an HPC carries the same job sheet ([D-477](../decisions.md#phase-2-requirements-september-to-november-2026), [D-479](../decisions.md#phase-2-requirements-september-to-november-2026)).

```mermaid
flowchart LR
    C["Python core: data and rules"] -->|"job sheet over a pipe"| W["Models worker"]
    W -->|"model and metrics"| C
    C --> R["Signed records"]
```

## Consequences

Head First Software Architecture, Ch. 8, calls this shape a microkernel. A stable core holds the domain, and each model runner is a plug-in behind one contract, on this computer or a remote one. The price is a slower call. Robust Python, Ch. 19, asks that the contract between the core and its plug-ins be fixed first. A job then has one way in and one way out, on a laptop and on the HPC. Annotation reads the current model of each job from the core while no worker runs. The rule that the Rust code never opens the database ([D-1046](../decisions.md#technology-of-the-modules)) now binds the worker too.

## Governance

The worker never opens a database, and the job sheet is its only way in ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The project lead made the decision from Claude's recommendation.

## Notes

S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) says the core starts the worker when a job arrives and stops it when none waits, and S10 says only the core turns results into signed records ([ADR-0025](0025-twelve-architecture-points-s1-to-s12.md)). [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) adds that Models and datasets sends the next job sheet itself when a heavy run ends.
