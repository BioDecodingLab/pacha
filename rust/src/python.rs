//! The Python module `pacha_loops`, which maturin builds from this crate (D-1046).
//!
//! Each function converts Python's bytes and lists into the loop's types, runs the loop and
//! converts the result back. The loops hold the rules; this module only translates, so each
//! rule exists once. The doc comments of the functions become their Python docstrings, so
//! they follow Google's format for Python (C4 of D-1063).

// A docstring names Python's types and arguments as plain words, as Google's format does, and
// Python would print the backticks that clippy asks for.
#![allow(
    clippy::doc_markdown,
    reason = "the doc comments become Python docstrings in Google's format"
)]

use pyo3::exceptions::{PyNotImplementedError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyBytes;

use crate::NotImplemented;
use crate::digests;
use crate::record_file::{self, PublicKey};
use crate::vote::{self, MillionthPoints, VoteError};

impl From<NotImplemented> for PyErr {
    fn from(error: NotImplemented) -> Self {
        PyNotImplementedError::new_err(error.to_string())
    }
}

impl From<VoteError> for PyErr {
    fn from(error: VoteError) -> Self {
        PyValueError::new_err(error.to_string())
    }
}

/// Check one record file and return the fingerprint of each of its records.
///
/// Args:
///     content: The file's bytes, as read from the organisation's store.
///     public_key: The 32-byte Ed25519 public key of the computer that signed the file.
///
/// Returns:
///     The SHA-256 of each record's line as written, in file order (D-1092).
///
/// Raises:
///     ValueError: The public key does not hold 32 bytes.
///     NotImplementedError: The check has no body yet.
#[pyfunction]
fn check_record_file<'py>(
    py: Python<'py>,
    content: &[u8],
    public_key: &[u8],
) -> PyResult<Vec<Bound<'py, PyBytes>>> {
    let public_key = PublicKey::try_from(public_key)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    // The check reads a whole file, so it releases the interpreter lock and lets the core's
    // other threads run meanwhile.
    let fingerprints = py.detach(|| record_file::check_record_file(content, &public_key))?;
    Ok(fingerprints
        .iter()
        .map(|fingerprint| PyBytes::new(py, &fingerprint.0))
        .collect())
}

/// Add each answer's points to the option it chose, and count the answers of each option.
///
/// Args:
///     options: For each answer, the position of the option it chose, from 0.
///     points: For each answer, its points in millionths of a point (D-1044).
///     option_count: The number of options of the field.
///
/// Returns:
///     Twice option_count integers: each option's total in millionths of a point, in option
///     order, then each option's number of answers, in option order. The options [0, 1, 0]
///     with the points [1386294, 3476099, 1386294] and two options give
///     [2772588, 3476099, 2, 1].
///
/// Raises:
///     ValueError: The two lists differ in length, a position is not below option_count, or
///         the memory cannot hold option_count totals.
///     OverflowError: A position is negative or a points value exceeds 64 bits.
#[pyfunction]
#[allow(
    clippy::needless_pass_by_value,
    reason = "PyO3 converts a Python list only into an owned Vec, never into a borrowed slice"
)]
fn add_vote_points(
    options: Vec<usize>,
    points: Vec<MillionthPoints>,
    option_count: usize,
) -> PyResult<Vec<i128>> {
    let totals = vote::add_vote_points(&options, &points, option_count)?;
    // The loops return flat arrays of numbers (D-1046), so the totals and the counts travel as
    // one list of plain integers: the totals in millionths of a point first, then the counts of
    // answers, which are no millionths.
    Ok(totals
        .iter()
        .map(|total| total.points)
        .chain(totals.iter().map(|total| i128::from(total.answers)))
        .collect())
}

/// Compute the four digests of one media file's bytes.
///
/// Args:
///     content: The bytes of the media file.
///
/// Returns:
///     The SHA-256, SHA-1, MD5 and QuickXorHash digests, in that order, as 32, 20, 16 and 20
///     bytes.
///
/// Raises:
///     TypeError: content is not a bytes object.
#[pyfunction]
#[allow(
    clippy::type_complexity,
    reason = "Python receives the four digests as one plain tuple of bytes, as D-1046 asks"
)]
fn digest_media<'py>(
    py: Python<'py>,
    content: &[u8],
) -> (
    Bound<'py, PyBytes>,
    Bound<'py, PyBytes>,
    Bound<'py, PyBytes>,
    Bound<'py, PyBytes>,
) {
    // A clip can weigh gigabytes, so the digests release the interpreter lock while they read,
    // and the core's other threads digest other files meanwhile.
    let found = py.detach(|| digests::digest_media(content));
    (
        PyBytes::new(py, &found.sha256),
        PyBytes::new(py, &found.sha1),
        PyBytes::new(py, &found.md5),
        PyBytes::new(py, &found.quick_xor_hash),
    )
}

/// PACHA's three Rust loops: the record-file check, the consensus vote and the media digests.
#[pymodule]
fn pacha_loops(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(check_record_file, module)?)?;
    module.add_function(wrap_pyfunction!(add_vote_points, module)?)?;
    module.add_function(wrap_pyfunction!(digest_media, module)?)?;
    Ok(())
}
