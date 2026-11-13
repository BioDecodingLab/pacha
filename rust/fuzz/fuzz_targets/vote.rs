//! Feed random answers to the consensus vote, which must answer every input without a panic
//! (D-1046, D-1119).

#![no_main]

use libfuzzer_sys::fuzz_target;
use pacha_loops::vote::{MillionthPoints, add_vote_points};

// Positions and option counts stay under 256, as a field offers a handful of options, so the
// target explores the points rather than huge allocations.
fuzz_target!(|input: (Vec<u8>, Vec<MillionthPoints>, u8)| {
    let (options, points, option_count) = input;
    let options: Vec<usize> = options.into_iter().map(usize::from).collect();
    // Any verdict passes; only a panic or a crash fails the target.
    let _ = add_vote_points(&options, &points, usize::from(option_count));
});
