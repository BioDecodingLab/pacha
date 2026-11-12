"""Synchronisation and membership (BC2): gives every computer the same records in the same order.

Synchronisation and membership signs, stamps, sends and receives record files through the
organisation's cloud folders, judges each act against its author's roles and key, and keeps
who belongs to the organisation. The module is an event-sourced domain model with
command-query responsibility segregation (CQRS), and Rust adds the check of a record file
(ADR-0010, ADR-0014, D-1046, D-1050).
"""
