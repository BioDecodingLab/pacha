"""Models and datasets (BC3): makes the models that propose what each sequence shows.

Models and datasets registers models, builds dataset versions, trains, evaluates and
accepts models, and sends job sheets to the models worker. The module is a domain model
behind ports and adapters; its data and rules stay in the core, and the worker only runs
models (ADR-0014, ADR-0022, D-1050, D-1058).
"""
