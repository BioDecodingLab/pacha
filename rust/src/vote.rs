//! The consensus vote, which Annotation runs whenever an answer, a rule version or a
//! calibration arrives (ADR-0010, D-1046).
//!
//! The consensus rule weighs each answer by its author's reliability: the answer adds its
//! points, the log-odds of that reliability, to the option it chose (D-272). The rule version
//! or the calibration signs each answer's points as a whole number of millionths of a point,
//! so every computer adds the same integers and reaches the same totals (ADR-0008, D-1044).
//! For example, each answer of an author with reliability 0.80 adds ln(0.80 / 0.20) points, or
//! 1,386,294 millionths of a point. Three such answers for option 0 and one answer of
//! 3,476,099 millionths for option 1 give option 0 a total of 4,158,882 from three answers,
//! and option 1 a total of 3,476,099 from one answer. The Python core then applies the rest
//! of the rule to these totals and counts, such as the lead of the first option and the
//! minimum of agreeing people.

use std::error::Error;
use std::fmt;

/// Points of one answer, counted in millionths of a point (ADR-0008, D-1044).
///
/// A reliability under one half has negative log-odds, so the value may be negative.
pub type MillionthPoints = i64;

/// The total points of one option, counted in millionths of a point.
///
/// One answer's points fit in 64 bits, and 128 bits hold the exact sum of any number of them,
/// because a slice never holds 2^63 answers. The vote therefore never rounds, wraps or refuses
/// a sum, and every computer reaches the same total (ADR-0008, D-1044).
pub type MillionthPointTotal = i128;

/// One option's share of the vote: its total points and the number of answers behind them.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct OptionTotal {
    /// The sum of the points of the answers that chose the option.
    pub points: MillionthPointTotal,
    /// How many answers chose the option.
    pub answers: u64,
}

/// Why the vote refused its input.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VoteError {
    /// The two arrays differ in length, so some answer lacks its option or its points.
    LengthMismatch {
        /// The number of option positions received.
        options: usize,
        /// The number of points values received.
        points: usize,
    },
    /// An answer chose a position at or beyond the field's number of options.
    UnknownOption {
        /// The answer's place in the arrays, from 0.
        answer: usize,
        /// The position that the answer chose.
        option: usize,
        /// The field's number of options.
        option_count: usize,
    },
    /// The memory cannot hold one total per option.
    TooManyOptions {
        /// The number of options requested.
        option_count: usize,
    },
}

impl fmt::Display for VoteError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::LengthMismatch { options, points } => write!(
                formatter,
                "the vote received {options} option positions and {points} points values, \
                 and each answer needs one of each"
            ),
            Self::UnknownOption {
                answer,
                option,
                option_count,
            } => write!(
                formatter,
                "answer {answer} chose option {option}, but the field has {option_count} \
                 options, numbered from 0"
            ),
            Self::TooManyOptions { option_count } => write!(
                formatter,
                "the memory cannot hold the totals of {option_count} options"
            ),
        }
    }
}

impl Error for VoteError {}

/// Add each answer's points to the option it chose, and count the answers of each option.
///
/// `options[i]` is the position of the option that answer `i` chose, and `points[i]` holds
/// the millionths of a point that answer `i` adds. The result holds one [`OptionTotal`] per
/// option, in option order; an option that no answer chose has zero points and zero answers.
/// The totals depend only on which answers the arrays hold, never on their order.
///
/// # Errors
///
/// Returns [`VoteError::LengthMismatch`] when the arrays differ in length,
/// [`VoteError::UnknownOption`] for the first answer whose position is not below
/// `option_count`, and [`VoteError::TooManyOptions`] when the memory cannot hold
/// `option_count` totals.
pub fn add_vote_points(
    options: &[usize],
    points: &[MillionthPoints],
    option_count: usize,
) -> Result<Vec<OptionTotal>, VoteError> {
    if options.len() != points.len() {
        return Err(VoteError::LengthMismatch {
            options: options.len(),
            points: points.len(),
        });
    }
    let mut totals = Vec::new();
    // Python may pass any 64-bit option count, and a plain allocation that fails aborts the
    // whole core, so the vote asks for the memory first and refuses what it cannot get.
    totals
        .try_reserve_exact(option_count)
        .map_err(|_| VoteError::TooManyOptions { option_count })?;
    totals.resize(option_count, OptionTotal::default());
    for (answer, (&option, &answer_points)) in options.iter().zip(points).enumerate() {
        let total = totals.get_mut(option).ok_or(VoteError::UnknownOption {
            answer,
            option,
            option_count,
        })?;
        total.points += MillionthPointTotal::from(answer_points);
        total.answers += 1;
    }
    Ok(totals)
}

#[cfg(test)]
mod tests {
    use proptest::prelude::*;

    use super::{MillionthPointTotal, MillionthPoints, OptionTotal, VoteError, add_vote_points};

    /// The points that an author of reliability 0.80 adds, ln(0.80 / 0.20) in millionths.
    const ANNOTATOR_POINTS: MillionthPoints = 1_386_294;
    /// The points that an author of reliability 0.97 adds, ln(0.97 / 0.03) in millionths.
    const EXPERT_POINTS: MillionthPoints = 3_476_099;

    /// The answers on one field: for each, the position of its option and its points.
    type Answers = Vec<(usize, MillionthPoints)>;

    /// A field of one to eight options and up to 64 answers, each with its option and any
    /// 64-bit points, so the sums reach far beyond 64 bits.
    fn field() -> impl Strategy<Value = (usize, Answers)> {
        (1_usize..=8).prop_flat_map(|option_count| {
            (
                Just(option_count),
                prop::collection::vec((0..option_count, any::<MillionthPoints>()), 0..64),
            )
        })
    }

    /// The same field twice, the second time with its answers in a random order.
    fn field_and_shuffle() -> impl Strategy<Value = (usize, Answers, Answers)> {
        field().prop_flat_map(|(option_count, answers)| {
            let shuffled = Just(answers.clone()).prop_shuffle();
            (Just(option_count), Just(answers), shuffled)
        })
    }

    /// Run the vote on answers given as pairs, as a field holds them.
    fn vote(
        answers: &[(usize, MillionthPoints)],
        option_count: usize,
    ) -> Result<Vec<OptionTotal>, VoteError> {
        let (options, points): (Vec<usize>, Vec<MillionthPoints>) = answers.iter().copied().unzip();
        add_vote_points(&options, &points, option_count)
    }

    proptest! {
        #[test]
        fn the_order_of_the_answers_never_changes_a_total(
            (option_count, answers, shuffled) in field_and_shuffle(),
        ) {
            prop_assert_eq!(vote(&answers, option_count), vote(&shuffled, option_count));
        }

        #[test]
        fn each_total_is_the_exact_sum_of_the_points_of_its_answers(
            (option_count, answers) in field(),
        ) {
            let totals = vote(&answers, option_count).expect("every position is valid");

            for (option, total) in totals.iter().enumerate() {
                let exact: MillionthPointTotal = answers
                    .iter()
                    .filter(|(chosen, _)| *chosen == option)
                    .map(|(_, points)| MillionthPointTotal::from(*points))
                    .sum();
                prop_assert_eq!(total.points, exact);
            }
        }

        #[test]
        fn each_count_is_the_number_of_answers_that_chose_the_option(
            (option_count, answers) in field(),
        ) {
            let totals = vote(&answers, option_count).expect("every position is valid");

            prop_assert_eq!(totals.len(), option_count);
            for (option, total) in totals.iter().enumerate() {
                let chose = answers.iter().filter(|(chosen, _)| *chosen == option).count();
                prop_assert_eq!(total.answers, u64::try_from(chose).expect("a small count"));
            }
        }

        #[test]
        fn equal_points_add_up_to_their_product(
            points in any::<MillionthPoints>(),
            answers in 0_u64..300,
        ) {
            let count = usize::try_from(answers).expect("a small count");

            let totals = add_vote_points(&vec![0; count], &vec![points; count], 1)
                .expect("every position is valid");

            prop_assert_eq!(
                totals,
                vec![OptionTotal {
                    points: MillionthPointTotal::from(points) * MillionthPointTotal::from(answers),
                    answers,
                }]
            );
        }

        #[test]
        fn the_first_answer_beyond_the_options_is_refused(
            (option_count, answers) in field(),
            beyond in 0_usize..4,
            later in prop::collection::vec(0_usize..16, 0..4),
        ) {
            let mut options: Vec<usize> = answers.iter().map(|(option, _)| *option).collect();
            options.push(option_count + beyond);
            options.extend(later);
            let points = vec![ANNOTATOR_POINTS; options.len()];

            prop_assert_eq!(
                add_vote_points(&options, &points, option_count),
                Err(VoteError::UnknownOption {
                    answer: answers.len(),
                    option: option_count + beyond,
                    option_count,
                })
            );
        }

        #[test]
        fn arrays_of_different_lengths_are_refused(
            options in prop::collection::vec(0_usize..2, 0..16),
            points in prop::collection::vec(any::<MillionthPoints>(), 0..16),
        ) {
            prop_assume!(options.len() != points.len());

            prop_assert_eq!(
                add_vote_points(&options, &points, 2),
                Err(VoteError::LengthMismatch {
                    options: options.len(),
                    points: points.len(),
                })
            );
        }
    }

    #[test]
    fn three_annotators_and_one_expert_give_the_totals_of_the_module_example() {
        let options = [0, 1, 0, 0];
        let points = [
            ANNOTATOR_POINTS,
            EXPERT_POINTS,
            ANNOTATOR_POINTS,
            ANNOTATOR_POINTS,
        ];

        let totals = add_vote_points(&options, &points, 2);

        assert_eq!(
            totals,
            Ok(vec![
                OptionTotal {
                    points: 4_158_882,
                    answers: 3,
                },
                OptionTotal {
                    points: 3_476_099,
                    answers: 1,
                },
            ])
        );
    }

    #[test]
    fn a_reliability_under_one_half_subtracts_its_points() {
        // An author of reliability 0.20 adds ln(0.20 / 0.80) points, minus 1,386,294.
        let totals = add_vote_points(&[0, 0], &[EXPERT_POINTS, -ANNOTATOR_POINTS], 1);

        assert_eq!(
            totals,
            Ok(vec![OptionTotal {
                points: 2_089_805,
                answers: 2,
            }])
        );
    }

    #[test]
    fn a_field_without_answers_has_a_zero_total_per_option() {
        let totals = add_vote_points(&[], &[], 3);

        assert_eq!(totals, Ok(vec![OptionTotal::default(); 3]));
    }

    #[test]
    fn a_field_without_options_or_answers_has_no_totals() {
        assert_eq!(add_vote_points(&[], &[], 0), Ok(vec![]));
    }

    #[test]
    fn sums_beyond_64_bits_stay_exact_in_both_directions() {
        let options = [0, 0, 0, 1, 1, 1];
        let points = [
            MillionthPoints::MAX,
            MillionthPoints::MAX,
            MillionthPoints::MAX,
            MillionthPoints::MIN,
            MillionthPoints::MIN,
            MillionthPoints::MIN,
        ];

        let totals = add_vote_points(&options, &points, 2).expect("every position is valid");

        assert_eq!(
            totals.iter().map(|total| total.points).collect::<Vec<_>>(),
            vec![
                3 * MillionthPointTotal::from(MillionthPoints::MAX),
                3 * MillionthPointTotal::from(MillionthPoints::MIN),
            ]
        );
    }

    #[test]
    fn the_last_option_is_accepted_and_the_next_position_refused() {
        let accepted = add_vote_points(&[2], &[ANNOTATOR_POINTS], 3);
        let refused = add_vote_points(&[3], &[ANNOTATOR_POINTS], 3);

        assert_eq!(
            accepted.map(|totals| totals[2]),
            Ok(OptionTotal {
                points: MillionthPointTotal::from(ANNOTATOR_POINTS),
                answers: 1,
            })
        );
        assert_eq!(
            refused,
            Err(VoteError::UnknownOption {
                answer: 0,
                option: 3,
                option_count: 3,
            })
        );
    }

    #[test]
    fn an_option_count_beyond_the_memory_is_refused() {
        let totals = add_vote_points(&[], &[], usize::MAX);

        assert_eq!(
            totals,
            Err(VoteError::TooManyOptions {
                option_count: usize::MAX,
            })
        );
    }

    #[test]
    fn each_refusal_names_its_numbers() {
        let messages = [
            VoteError::LengthMismatch {
                options: 3,
                points: 2,
            },
            VoteError::UnknownOption {
                answer: 4,
                option: 5,
                option_count: 2,
            },
            VoteError::TooManyOptions { option_count: 7 },
        ]
        .map(|error| error.to_string());

        assert_eq!(
            messages,
            [
                "the vote received 3 option positions and 2 points values, and each answer \
                 needs one of each",
                "answer 4 chose option 5, but the field has 2 options, numbered from 0",
                "the memory cannot hold the totals of 7 options",
            ]
        );
    }
}
