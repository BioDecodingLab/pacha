//! PACHA's three Rust loops, which the Python core calls through `PyO3` (ADR-0010, D-1046).
//!
//! Each loop belongs to one module of the core:
//!
//! - [`record_file`]: the check of a record file, for Synchronisation and membership.
//! - [`vote`]: the consensus vote, for Annotation.
//! - [`digests`]: the digests of a media file, for Media.
//!
//! Each rule exists once, so the core keeps no Python copy of a loop. The loops never open a
//! database: they take bytes and arrays and return arrays (D-1046).

pub mod digests;
pub mod record_file;
pub mod vote;

// The binding needs Python to link, so cargo test and the fuzz targets build without it.
#[cfg(feature = "python")]
mod python;
