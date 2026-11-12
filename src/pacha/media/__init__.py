"""Media (BC5): brings each card's photos and videos into the store.

Media fingerprints the photos and videos, groups them into sequences, keeps them safe
through verified backups and frees local space without losing a file. The module uses
active records with Peewee behind a service layer, and Rust adds the digests (ADR-0010,
ADR-0014, D-1046, D-1087).
"""
