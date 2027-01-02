# Models worker

This package holds the models worker, the process that runs models from job
sheets. The core starts it when a job arrives and stops it when none waits. The
worker reads its job sheets from its standard input and writes its results to
its standard output, one message of strict JSON per line. It reads media files
and weights, never opens a database, and leaves every record to the core. The
[design page of Models and datasets](../../docs/design/models-and-datasets.md#how-the-worker-runs-a-job-sheet)
gives the messages, the order of the jobs and the decisions behind them.

The following files make up the package:

- `__main__.py`: the entry point, `python -m pacha_worker`.
- `pipe.py`: reads the core's messages on a thread of its own and writes the
  results.
- `scheduler.py`: gives each step to the job whose turn it is, quick jobs
  first.
- `runners.py`: the runner of each kind of job that the worker runs.
- `detection.py`: the detector that ONNX Runtime runs, from a photo to its
  boxes.
- `clip_frames.py`: the frames of a clip that the detector reads, one for each
  step of the clip.
- `naming.py`: the classifiers of a sheet, which rank the categories of the
  detector's boxes.
- `pack.py`: the training pack, which alone gives the worker PyTorch.
- `training.py`: the training of a classifier in PyTorch, its rolling
  checkpoint and its ONNX export; the worker imports it only after the pack.
- `schedule.py`: the learning rate of each epoch and the count of early
  stopping.
- `crops.py`: the crops of a classifier, cut from their media when a job reads
  them.
- `scoring.py`: the scoring of an evaluation with ONNX Runtime, medium by
  medium.
- `figures.py`: the validation figures, and the ranked categories of a crop,
  five for an evaluation and 20 for a detector's box.
