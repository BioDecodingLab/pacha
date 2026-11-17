//! PACHA's three Rust loops, which the Python core calls through `PyO3` (ADR-0010, D-1046).
//!
//! Each loop belongs to one module of the core:
//!
//! - [`record_file`]: the check of a record file, for Synchronisation and membership.
//! - [`vote`]: the consensus vote, for Annotation.
//! - [`digests`]: the digests of a media file, for Media.
//!
//! Each rule exists once, so the core keeps no Python copy of a loop. The loops never open a
//! database: they take bytes and arrays and return arrays (D-1046). The scaffold declares
//! each loop's signature. The vote and the digests have their bodies, and the record-file check
//! returns [`NotImplemented`] until the task of Synchronisation and membership writes it.

pub mod digests;
pub mod record_file;
pub mod vote;

// The binding needs Python to link, so cargo test and the fuzz targets build without it.
#[cfg(feature = "python")]
mod python;

use std::error::Error;
use std::fmt;

/// The error of a loop whose body is not written yet.
///
/// The binding turns it into Python's `NotImplementedError`, the error that every skeleton of
/// the Python core raises (D-1114).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct NotImplemented {
    /// The loop's name as a sentence names it, such as «the record-file check».
    pub loop_name: &'static str,
}

impl fmt::Display for NotImplemented {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            formatter,
            "the crate holds no body yet for {}",
            self.loop_name
        )
    }
}

impl Error for NotImplemented {}

#[cfg(test)]
mod tests {
    use super::NotImplemented;

    #[test]
    fn the_message_names_the_loop() {
        let error = NotImplemented {
            loop_name: "the record-file check",
        };

        assert_eq!(
            error.to_string(),
            "the crate holds no body yet for the record-file check"
        );
    }
}
