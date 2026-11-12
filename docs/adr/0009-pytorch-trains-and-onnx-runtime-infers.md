<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0009: Train with PyTorch and run inference with ONNX Runtime

## Overview

This record splits the machine-learning runtimes: PyTorch trains and evaluates models, and ONNX Runtime runs inference on laptops. Ruling R6 of the context map took option 1 ([D-1045](../decisions.md#phase-3-domain-modelling-november-2026)). S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and [D-1096](../decisions.md#design-points-fixed-before-the-code) later fixed how PyTorch reaches a computer.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| inference | Running a trained model on new media to obtain its predictions. | A laptop runs the current model on a newly imported card. |
| PyTorch | The library that trains and evaluates the models ([D-1045](../decisions.md#phase-3-domain-modelling-november-2026)). | A training run uses PyTorch. |
| ONNX Runtime | The library that runs inference on laptops ([D-1045](../decisions.md#phase-3-domain-modelling-november-2026)). | The installer carries ONNX Runtime. |
| ONNX export | The conversion of each accepted model to the ONNX format, checked against the PyTorch result ([D-1045](../decisions.md#phase-3-domain-modelling-november-2026)). | An accepted model gives the same predictions through ONNX Runtime as through PyTorch. |
| uv | The tool that builds the environment of the job kit on an HPC ([D-1045](../decisions.md#phase-3-domain-modelling-november-2026)). | The job kit installs its packages with uv on the HPC. |
| ports and adapters | An architecture that keeps the domain model in the centre and puts storage and outside systems behind interfaces, the ports, each served by an adapter. | Models and datasets runs its models behind one port. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

Ruling R6 of the context map asked which runtime trains and which runs the models.

## Decision

PyTorch trains and evaluates the models, and ONNX Runtime runs inference on laptops. On the HPC, the job kit builds its environment with uv.

## Consequences

Models and datasets gains two runtime adapters and an export of every accepted model to ONNX, checked against the PyTorch result. A laptop that only annotates installs no PyTorch.

## Governance

The check of each ONNX export against the PyTorch result guards the equality of the two runtimes. The project lead may reopen the decision.

## Notes

S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) makes the rule concrete: the installer carries ONNX Runtime only, and PyTorch comes as a training pack checked by its signature ([ADR-0025](0025-twelve-architecture-points-s1-to-s12.md)). [D-1096](../decisions.md#design-points-fixed-before-the-code) queues a run that needs the pack until it arrives ([ADR-0035](0035-training-run-queues-until-the-pack-arrives.md)).
