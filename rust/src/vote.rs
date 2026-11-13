//! The consensus vote, which Annotation runs whenever an answer, a rule version or a
//! calibration arrives (D-1046).
//!
//! The consensus rule weighs each answer by its author's reliability: the answer adds its
//! points, the log-odds of that reliability, to the option it chose (D-272). The rule version
//! or the calibration signs each answer's points as a whole number of millionths of a point,
//! so every computer adds the same integers and reaches the same totals (D-1044). For example,
//! each answer of an author with reliability 0.80 adds ln(0.80 / 0.20) points, or 1,386,294
//! millionths of a point. Three such answers for option 0 and one answer of 3,476,099
//! millionths for option 1 give the totals 4,158,882 and 3,476,099 millionths of a point. The
//! Python core then applies the rest of the rule to the totals.

use crate::NotImplemented;

/// Points of the consensus vote, counted in millionths of a point (D-1044).
///
/// A reliability under one half has negative log-odds, so the value may be negative.
pub type MillionthPoints = i64;

/// Add each answer's points to the option it chose and return each option's total.
///
/// `options[i]` is the position of the option that answer `i` chose, and `points[i]` holds
/// the millionths of a point that answer `i` adds. The result holds one total per option, in
/// option order and in millionths of a point.
///
/// # Errors
///
/// Returns [`NotImplemented`] until the task of Annotation writes the vote.
pub fn add_vote_points(
    options: &[usize],
    points: &[MillionthPoints],
    option_count: usize,
) -> Result<Vec<MillionthPoints>, NotImplemented> {
    // The scaffold fixes the signature only; the module's own task writes the vote.
    let _ = (options, points, option_count);
    Err(NotImplemented {
        loop_name: "the consensus vote",
    })
}

#[cfg(test)]
mod tests {
    use proptest::prelude::*;

    use super::add_vote_points;
    use crate::NotImplemented;

    proptest! {
        #[test]
        fn the_vote_has_no_body_yet(
            options in prop::collection::vec(0_usize..8, 0..32),
            points in prop::collection::vec(any::<i64>(), 0..32),
            option_count in 0_usize..8,
        ) {
            prop_assert_eq!(
                add_vote_points(&options, &points, option_count),
                Err(NotImplemented { loop_name: "the consensus vote" })
            );
        }
    }
}
