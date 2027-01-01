# Publication and analysis (BC6)

This package holds Publication and analysis, the module that computes the survey
figures and publishes the datasets. The module imports the shared kernel and no
other module of the core, writes only its own SQLite file, and reads the other
modules through the kernel's read-only views. The [layout
page](../../../docs/repository-layout.md) gives these rules with their
decisions.

The following pages describe the module:

- [Design](../../../docs/design/publication-and-analysis.md): its classes,
  services, stores and operations.
- [Domain model](../../../docs/domain-model/publication-and-analysis.md): its
  concepts and rules.

The [code layout page](../../../docs/code-layout.md) names the six files of
this package: the service with the module's operations, the subscriber, the
domain classes, the ports, the exceptions and the tables of the module's own
SQLite file.
`records.py` adds the type and the body of each record that the module
writes, such as the licence record of `set_default_licences`.
`sources.py` reads what an export needs from the files of the Field register,
Media, Annotation and, at the level «models only», Models and datasets.
`scope.py` decides which deployments each package holds and how a period cuts
them, `levels.py` picks the values that each level of evidence lets a field
give, `observations.py` makes the observations from those values, and `rows.py`
holds the frozen rows that these four exchange.
`box_rows.py` makes the rows of the boxes in force, one deployment at a time.
`camtrap_dp.py`, `descriptor.py`, `metadata.py` and `cell_text.py` write one
Camtrap DP package from those rows. `standard.py` reads the copy of Camtrap DP
1.0.2 in `camtrap_dp_1_0_2/`, `checks.py` validates a package against it without
the network, and `staging.py` builds each package in a folder of the data folder
before anything reaches the destination.
A stopped export is retried through `resume.py`. `jobs.py` holds what an export
read before it built, `kept.py` keeps that and the finished files under the data
folder's lock, and `facts.py` tells whether something changed so that the retry
starts again.
`places.py` rounds each station's place and hides a protected station,
`package.py` decides which media files leave and copies them. `gps.py` cuts the
tags, the GPS block among them, out of a still, and `clips.py` copies a clip
without its tags and, where the rules say so, without its sound, with
`picture_notes.py` cutting the user data inside H.264 and H.265 pictures.
Together they keep out of a package each exact place, protected name, person and
recorded voice that the rules withhold.
