/**
 * The English twin of `flow-texts.ts`: an English page shows these texts in place of the
 * Spanish ones, and the two files stand side by side so that a change of one shows the other
 * (D-466).
 */

import type { TwinOf } from '../../text/text-twin.ts';
import { countLabel } from '../import-card/format.ts';
import type * as Spanish from './flow-texts.ts';

const counted = (count: number, one: string, many: string): string =>
  `${countLabel(count)} ${count === 1 ? one : many}`;

export const BOX_TEXTS: TwinOf<typeof Spanish.BOX_TEXTS> = {
  title: 'Your boxes',
  hint: 'With ‘Draw box’ (N) you add a box, and with ‘Select’ (V) you move or adjust it. The boxes of the annotators do not change.',
  kindLabel: 'The new box shows',
  kinds: { animal: 'The animal', person: 'A person', vehicle: 'A vehicle' },
  pending: (count) =>
    `${counted(count, 'box of yours', 'boxes of yours')} not saved: PACHA saves ${count === 1 ? 'it' : 'them'} with your answer.`,
  discard: 'Remove my boxes',
  track: (kind, number) =>
    `${{ animal: 'Animal', person: 'Person', vehicle: 'Vehicle' }[kind]} ${countLabel(number)}`,
  newBox: (kind, number) =>
    `${{ animal: 'New animal', person: 'New person', vehicle: 'New vehicle' }[kind]} ${countLabel(number)}`,
};

export const FLOW_TEXTS: TwinOf<typeof Spanish.FLOW_TEXTS> = {
  unknownCounts: 'Your ‘I do not know’ counts as a vote.',
  unknownOpen: 'The field stays Open for another expert.',
  unknownFinal: 'The field became Final as unknown.',
  yourComment: (comment) => `Your comment: ‘${comment}’.`,
  commentLabel: 'Your comment (optional)',
  onlyExpert:
    'No other expert can answer it: the field waits under ‘needs another expert or a specialist’.',
  ranks: { genus: 'genus', family: 'family', order: 'order', class: 'class' },
  coarserCounts: (rank) => `Your answer counts at the ${rank} rank and at the ranks above it.`,
  coarserOpen: 'The field stays Open for another expert or a specialist.',
  doubtsTitle: 'Doubts of this sequence',
  ofTrack: { animal: 'of', person: 'of', vehicle: 'of' },
  doubtOfTrack: (field, of, track) => `${field} ${of} ${track}`,
  doubtAnswered: 'answered',
  doubtWaits: 'not answered',
  doubtReading: 'Reading the field…',
  peopleTitle: 'People and vehicles',
  people: (people, vehicles) =>
    `The tracks of this sequence show ${counted(people, 'person', 'people')} and ${counted(vehicles, 'vehicle', 'vehicles')}.`,
  notPublic: (count) =>
    count === 0
      ? 'No photo or video is marked as not public.'
      : `${counted(count, 'photo or video is not published', 'photos or videos are not published')}.`,
  peopleMethod:
    'PACHA counts people and vehicles by their tracks, and does not publish the photos or videos that show them.',
  peopleUnread: 'PACHA could not count the people and vehicles.',
  reopened: (field) => `${field} goes back to Open.`,
  reopenedLead: (value, gap, points, asked) =>
    `It was Final when you answered. With your answer, ‘${value}’ leads by ${gap} points (${points}), fewer than the ${asked} that the rule asks for.`,
  reopenedPlain: 'It was Final when you answered, and with your answer the rule is no longer met.',
  against: (first, second) => `${first} against ${second}`,
  reopenedTold:
    'It goes to the other experts. PACHA tells those who answered it and the coordinators.',
  reopenedAlone:
    'No other expert can answer it: it goes to the coordinators’ list, ‘needs another expert or a specialist’. PACHA tells those who answered it and the coordinators.',
  lockedIn: (field) =>
    `Your answer on ${field} is locked: you have seen the earlier answers, and a change could copy them.`,
  offerBoth:
    'You may add a comment to your answer or escalate the field to another expert or a specialist.',
  offerComment: 'You may add a comment to your answer.',
  addComment: 'Add a comment',
  escalateAgain: 'Escalate to another expert',
  lockUnread: 'PACHA could not read what you can do with your answer.',
  notBlind: 'not blind',
  shownAlone:
    'You saw the answers of this field as a coordinator, so you cannot answer it blind. You are the only active expert: answer it marked ‘not blind’. The calibration does not learn from your answer.',
  shownOther: 'Another expert answers this field. You saw its answers as a coordinator.',
};
