"""Annotation (BC1): turns the media of a season into Final observation fields.

Annotation shares sequences out as batches and assignments, collects answers, runs review
and decides with the consensus rule when each field becomes Final. The module is an
event-sourced domain model with command-query responsibility segregation (CQRS), and Rust
adds the consensus vote (ADR-0010, ADR-0014, D-1046, D-1050).
"""
