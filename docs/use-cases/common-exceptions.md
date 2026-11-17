# Exceptions common to every use case

<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters -->
<!-- markdownlint-disable MD033 -- an HTML anchor opens each row of the exceptions table, since Markdown gives a table row no anchor of its own -->

## Overview

This page defines the eight exceptions that can happen in any use case,
[CE-1](#ce-1) to [CE-8](#ce-8), and what PACHA does in each. The page
condenses the section «Exceptions common to every use case» of the Phase 2
expanded use cases and keeps every rule, number and decision of that section. The exceptions are written once, before the
use cases, so that no flow repeats them ([D-322](../decisions.md#phase-2-requirements-september-to-november-2026)).
A use case writes one out only where it handles the exception differently or
where a reader needs it in place, and then cites its code, as
[UC-25](UC-25.md) E3 cites [CE-5](#ce-5) when another expert decided on the
same model first. [CE-6](#ce-6) applies the rule of
[D-354](../decisions.md#privacy-and-storage) that the configuration, which
every member can read, counts only when signed.

## Background

The following table defines the terms that the exceptions use:

| Term | Definition | Example |
|---|---|---|
| cloud store | The organisation's shared copy of every record and medium, in folders at its storage provider. | The folders that every member's computer synchronises with. |
| local store | The copy of the records and media that a person works on, kept on her computer. | The records and media on an annotator's laptop. |
| outbox | Where answers, flags and messages wait on the computer, in order, while the cloud store cannot take them. On screen it reads «por enviar». | Ten answers made during an outage of an afternoon. |
| urgent act | An act that PACHA sends at once instead of at the next exchange, such as a role change, an assignment, a cancelled batch or a configuration change. | A coordinator cancels a batch. |
| not counted | The mark of an act that stays in the history with its reason but takes no part in any result. A coordinator may count some such acts later. | An answer that arrived after its author's assignment closed. |
| interrupted | The state of a long task that stopped for a reason nobody chose, such as a crash or a power cut. «Reintentar» continues it from where it stopped. | An import stopped at file 1,200 of 3,000 continues at file 1,201. |
| checkpoint | The file that a training run keeps and overwrites after each epoch, from which a stopped run continues. | A run stopped in epoch 15 continues from the checkpoint of epoch 14. |
| signature | The proof of authorship that a record file carries, made with its author's computer key. Every computer ignores and reports a change without a valid one. | A rule change typed by hand into the shared folder has no valid signature. |
| consensus rule | The reliability-weighted vote that decides when a field of a sequence becomes Final. | For an ordinary species, two agreeing experts and one annotator overturn three annotators. |
| reference laptop | The laptop that PACHA's figures are stated against: four processor cores, 8 GB of memory and no graphics card of its own. | The 2 GB and 500 MB limits of [CE-3](#ce-3) stay provisional until measured on it. |
| system tray | The area beside the clock where a running program keeps its icon. | PACHA's icon stays there after its window closes. |

## The eight exceptions and what PACHA does in each

In the following table, «she» is the person whose work the exception
interrupts, and the decisions behind each rule stand beside it:

| Code | Event | What PACHA does |
|---|---|---|
| <a id="ce-1"></a>CE-1 | Her role or access ends while she works ([UC-36](UC-36.md)). | PACHA refuses the next step that needs the role or access and says why. What she sent before the change counts, and what arrives after it is checked on arrival ([CE-7](#ce-7)). |
| <a id="ce-2"></a>CE-2 | The session ends before she saves, by a crash, a power cut or a closed window. | PACHA saves nothing half-done, and what was saved stays. Closing the window stops no work: PACHA keeps working in the system tray, and «Salir de PACHA» there quits it after a warning about the work still running ([D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). When PACHA opens again after it was quit or the computer went off, it continues the transfers under way and runs the missed synchronisation by itself. Longer work waits marked interrupted, such as an import, a backup, an export, a training, an evaluation or a model run. «Reintentar» continues it from its last finished file or its last checkpoint ([UC-50](UC-50.md) V2, V3; [D-572](../decisions.md#phase-2-requirements-september-to-november-2026), [D-577](../decisions.md#records-and-trust), [D-815](../decisions.md#phase-2-requirements-september-to-november-2026), [D-828](../decisions.md#phase-2-requirements-september-to-november-2026)). A task she cancels is discarded whole, with two exceptions: a training run keeps its last checkpoint for seven days, and a photo transfer stays listed and stopped until its photos are in the cloud store ([D-570](../decisions.md#phase-2-requirements-september-to-november-2026), [D-575](../decisions.md#phase-2-requirements-september-to-november-2026), [D-816](../decisions.md#phase-2-requirements-september-to-november-2026), [D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| <a id="ce-3"></a>CE-3 | The local store runs low on room. | PACHA says how much room the step needs and how much is free, and saves nothing partial. Before she takes a batch or a review batch, PACHA checks that its media fit above the 2 GB it keeps free: with 5 GB free, a batch may bring at most 3 GB of media. Below 2 GB free, her computer receives no more media ([UC-10](UC-10.md) E7). Below 500 MB free, PACHA refuses new answers, labels and comments, says what takes the room and what can be freed, and resumes by itself once room is free again. Both limits stay provisional until measured on the reference laptop. |
| <a id="ce-4"></a>CE-4 | The cloud store is unreachable, or it refuses writes because it is full. | Her answers, flags and messages wait in the outbox. The outbox is kept on her computer, so a power cut or closing PACHA loses nothing. When the connection returns, everything waiting goes out in one send, in the order she made it, and PACHA does not retry while the connection is down. Every other act, urgent acts included, says it needs the cloud store and saves nothing. While the store is full, a security act still goes through, into a small reserve of room that PACHA keeps for it: removing a role, ending a person's access or revoking a key. Reading goes on ([UC-10](UC-10.md) E3, [UC-36](UC-36.md) E12). |
| <a id="ce-5"></a>CE-5 | Someone else changed the same record meanwhile. | PACHA shows the record as it is now and lets her redo her change. No answer is ever lost, because each answer is its own record. Two experts may judge the same evaluation, decide on the same model or choose the model of the same job. PACHA then tells whoever opens the item that another expert is working on it, with her name and since when, and blocks nothing. The first verdict or decision to reach the cloud store stays ([UC-24](UC-24.md) E3, [UC-25](UC-25.md) E3, [UC-26](UC-26.md) step 2; [D-832](../decisions.md#phase-2-requirements-september-to-november-2026), [D-841](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| <a id="ce-6"></a>CE-6 | Someone whose role does not allow it attempts a configuration change: the organisation's settings, the consensus rule, the observation fields, the threat categories or the sensitive species ([D-946](../decisions.md#phase-2-requirements-september-to-november-2026)). | PACHA refuses the attempt. A change made by editing files in the shared folder directly carries no valid signature, so every computer ignores it and tells the coordinators. |
| <a id="ce-7"></a>CE-7 | Her act arrives after a change that no longer allows it: her role removed, her access ended, her computer's key revoked, the batch cancelled, or her assignment closed because a coordinator replaced her or cancelled it. The same holds for a change of the rule, a calibration or a change of an observation field that replaced the same version as another that reached the cloud store first ([D-698](../decisions.md#phase-2-requirements-september-to-november-2026), [D-710](../decisions.md#phase-2-requirements-september-to-november-2026)), and for an expert's verdict on an evaluation or decision on a model that arrived after another expert's ([D-832](../decisions.md#phase-2-requirements-september-to-november-2026), [D-841](../decisions.md#phase-2-requirements-september-to-november-2026)). | The act stays in the history, marked not counted with its reason, and PACHA tells her. No coordinator can count a late verdict on an evaluation ([D-989](../decisions.md#phase-2-requirements-september-to-november-2026)). PACHA lists apart an act refused for a revoked key, a false signature or a missing permission to make it, and no coordinator can count such an act ([UC-10](UC-10.md) E18, E23). A coordinator sees the acts not counted grouped by batch and person, with the reason, and counts or leaves each group in one act. Before she does, PACHA shows her the fields that would become Final or stop being Final, as step 2 of [UC-37](UC-37.md) Configure the consensus rule does. PACHA never offers her an answer that arrived after a coordinator replaced its author ([UC-02](UC-02.md) E4). Answers that a coordinator discards are marked not counted in the same way: those of a batch she cancels, of a complete batch or of one person's assignment, for some of its fields or for all of them ([D-967](../decisions.md#phase-2-requirements-september-to-november-2026)). PACHA stops using them for the consensus rule, the coordinators see them grouped by batch and person, and any coordinator may count them later ([UC-06](UC-06.md) V6, V10; [UC-07](UC-07.md) V1, V2, V5). |
| <a id="ce-8"></a>CE-8 | Her computer's clock is more than two minutes off. | PACHA keeps correct times by itself, from the cloud store's time and its own stopwatch, and suggests turning on the computer's automatic clock synchronisation. |
