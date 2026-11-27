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

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyTuple};

use crate::digests;
use crate::record_file::{self, Fingerprint, PublicKey};
use crate::vote::{self, MillionthPoints, VoteError};

impl From<VoteError> for PyErr {
    fn from(error: VoteError) -> Self {
        PyValueError::new_err(error.to_string())
    }
}

/// Check one record file and give a verdict for the file and one for each of its records.
///
/// Args:
///     content: The file's bytes, as read from the organisation's store.
///     public_key: The 32-byte Ed25519 public key of the computer that signed the file.
///     previous: The 32-byte fingerprint of the file just before this one in the key's series
///         in this folder, or empty bytes when the caller holds none: for the first file of a
///         series, and for a file whose predecessor has not arrived. Check the file again when
///         the predecessor arrives.
///
/// Returns:
///     A list of entries: the file's first, then one for each record in file order. Each entry
///     starts with one byte, the verdict's code. A rejected file gives the one entry of its
///     code. An accepted file's entry and each record's entry go on with a 32-byte fingerprint.
///     The file's code is one of the following:
///         0: accepted; the fingerprint is the file's own, which the next file of the series
///            names as its previous file.
///         1: the form breaks D-581.
///         2: the format version is not 1.
///         3: the last line lists another number of fingerprints than the file has records.
///         4: the first line names another key than the public key's.
///         5: the signature fails.
///         6: the first line names another previous file than the one given.
///     A record's code is 0 when its line hashes to its fingerprint, which the signed list
///     gives, and 1 when it does not, as after a coordinator blanks an answer (D-953).
///
/// Raises:
///     ValueError: The public key does not hold 32 bytes, or previous holds neither 0 nor 32.
///     TypeError: content, public_key or previous is not a bytes object.
#[pyfunction]
fn check_record_file<'py>(
    py: Python<'py>,
    content: &[u8],
    public_key: &[u8],
    previous: &[u8],
) -> PyResult<Vec<Bound<'py, PyBytes>>> {
    let public_key = PublicKey::try_from(public_key)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let previous = match previous {
        [] => None,
        bytes => Some(
            Fingerprint::try_from(bytes)
                .map_err(|error| PyValueError::new_err(error.to_string()))?,
        ),
    };
    // The check reads a whole file, so it releases the interpreter lock and lets the core's
    // other threads run meanwhile.
    let entries = py.detach(|| {
        record_file::to_entries(&record_file::check_record_file(
            content,
            &public_key,
            previous.as_ref(),
        ))
    });
    Ok(entries
        .iter()
        .map(|entry| PyBytes::new(py, entry))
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

/// Compute the digests of one media file's bytes: the fingerprint alone, or all four.
///
/// Args:
///     content: The bytes of the media file.
///     count: 1 for the SHA-256 alone, the fingerprint that checks a copy; 4 for the SHA-256,
///         SHA-1, MD5 and QuickXorHash digests.
///
/// Returns:
///     A tuple of the digests in that order, as 32, 20, 16 and 20 bytes: one item for a count
///     of 1, four for a count of 4.
///
/// Raises:
///     TypeError: content is not a bytes object.
///     ValueError: count is neither 1 nor 4.
#[pyfunction]
#[pyo3(signature = (content, count = 4))]
fn digest_media<'py>(
    py: Python<'py>,
    content: &[u8],
    count: usize,
) -> PyResult<Bound<'py, PyTuple>> {
    // A clip can weigh gigabytes, so the digests release the interpreter lock while they read,
    // and the core's other threads digest other files meanwhile. The check of a copy needs the
    // fingerprint alone, which costs a fifth of the four digests.
    match count {
        1 => {
            let found = py.detach(|| digests::fingerprint_media(content));
            PyTuple::new(py, [PyBytes::new(py, &found)])
        }
        4 => {
            let found = py.detach(|| digests::digest_media(content));
            PyTuple::new(
                py,
                [
                    PyBytes::new(py, &found.sha256),
                    PyBytes::new(py, &found.sha1),
                    PyBytes::new(py, &found.md5),
                    PyBytes::new(py, &found.quick_xor_hash),
                ],
            )
        }
        _ => Err(PyValueError::new_err(format!(
            "count is 1 for the fingerprint or 4 for every digest, not {count}"
        ))),
    }
}

/// PACHA's three Rust loops: the record-file check, the consensus vote and the media digests.
#[pymodule]
fn pacha_loops(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(check_record_file, module)?)?;
    module.add_function(wrap_pyfunction!(add_vote_points, module)?)?;
    module.add_function(wrap_pyfunction!(digest_media, module)?)?;
    Ok(())
}
