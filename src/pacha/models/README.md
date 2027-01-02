# Models and datasets (BC3)

This package holds Models and datasets, the module that makes the models that
propose what each sequence shows. The module imports the shared kernel and no
other module of the core, writes only its own SQLite file, and reads the other
modules through the kernel's read-only views. The [layout
page](../../../docs/repository-layout.md) gives these rules with their
decisions.

The following pages describe the module:

- [Design](../../../docs/design/models-and-datasets.md): its classes, services,
  stores and operations.
- [Domain model](../../../docs/domain-model/models-and-datasets.md): its
  concepts and rules.

The [code layout page](../../../docs/code-layout.md) names the six files of
this package: the service with the module's operations, the subscriber, the
domain classes, the ports, the exceptions and the tables of the module's own
SQLite file. Three files join them: `worker_messages.py` holds the job sheet
and the other messages to and from the models worker, `adapters.py` holds
`WorkerProcess`, which serves `WorkerPort` with the worker's process, and
`classification.py` runs the current detector, and the classifiers that name the
animals in its boxes, over a card's sequences right after its import
([D-833][d-833]). The same file holds the line that serves the runs of a person,
whose pure rules live in `runs.py`. Seven files serve that line:
`run_models.py` gives the models that a run holds, the classifiers of its sheet
and the proposals that it records, `run_fields.py` reads from Annotation the
fields whose models run and the values of animals and of sensitive species,
`line_runs.py` holds a run as the line keeps it in memory, `run_tasks.py` shows
each run in the list of background work, `waiting_sequences.py` reads the
sequences that wait for a run and their media, `stored_runs.py` saves the
records of runs and reads back the latest one of each, and `run_journal.py`
keeps the results of each run at work for a retry after a power cut.
`read_frames.py` holds the rule that says which frames of a clip a run reads,
which the worker and the plan of a run share.
`owed_work.py` serves the runs, the filled boxes and the reference photos: it
keeps a refused write from repeating a job or a signed record, and a missing
model or worker from repeating a line of the log.
Five more files store
the weights of each model ([S6 and S12 of D-1061][d-1061]): `model_source.py`
and `local_models.py` serve the source of models and the folders where each model
keeps its weights, and `downloads.py`, `model_reader.py` and `public_models.py`
bring the bytes, read a model's file and list the public models of a release.
Six more files answer the queries of the dataset screens: `previews.py` counts
the preview and the proposals of fixes, `version_reads.py` and
`version_reports.py` read and build the reports of versions, `result_reads.py`
and `results.py` read what the runs left for a card, and `scope_facts.py` holds
the facts that only the other modules' views count.
Four more files answer the queries of the screens of inference runs:
`run_reads.py` reads the runs, `report_rules.py` holds the pure rules,
`run_reports.py` builds the lists and `run_plans.py` plans a run.
Another four files serve the choices of UC-26: `setting_rules.py` gives the
comparison model in force and whether a model was ever current,
`setting_rows.py` derives the rows from the standing changes, `job_settings.py`
holds their records, and `timings.py` times the models as background work. In
the shared kernel, `setting_chains.py` decides which change of a setting stands,
and `seen_versions.py` keeps what each expert was last shown.
The worker itself lives in the package
[`pacha_worker`](../../pacha_worker/README.md).

[d-833]: ../../../docs/decisions.md#phase-2-requirements-september-to-november-2026
[d-1061]: ../../../docs/decisions.md#phase-4-architecture-and-tactical-design-10-november-2026
