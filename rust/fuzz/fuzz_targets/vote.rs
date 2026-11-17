//! Feed random answers to the consensus vote, which must answer every input without a panic
//! and keep its totals exact (D-1044, D-1046, D-1119).

#![no_main]

use libfuzzer_sys::fuzz_target;
use pacha_loops::vote::{MillionthPointTotal, MillionthPoints, add_vote_points};

// Positions and option counts stay under 256, as a field offers a handful of options, so the
// target explores the points rather than huge allocations. The positions and the points come
// as two arrays, so the target also reaches arrays of different lengths.
fuzz_target!(|input: (Vec<u8>, Vec<MillionthPoints>, u8)| {
    let (options, points, option_count) = input;
    let options: Vec<usize> = options.into_iter().map(usize::from).collect();
    let option_count = usize::from(option_count);
    // A refusal is a verdict too, so the target accepts it. Otherwise the target fails on a
    // panic, a crash, or a result whose length, counts or sum differ from the input's: one total
    // per option, one count per answer and the exact sum of the points (D-1044).
    let Ok(totals) = add_vote_points(&options, &points, option_count) else {
        return;
    };
    assert_eq!(totals.len(), option_count);
    let answers: u64 = totals.iter().map(|total| total.answers).sum();
    assert_eq!(Ok(answers), u64::try_from(options.len()));
    let sum: MillionthPointTotal = totals.iter().map(|total| total.points).sum();
    let exact: MillionthPointTotal = points.iter().copied().map(MillionthPointTotal::from).sum();
    assert_eq!(sum, exact);
});
