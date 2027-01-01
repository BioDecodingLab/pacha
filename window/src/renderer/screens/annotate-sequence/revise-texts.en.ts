/**
 * The English twin of `revise-texts.ts`: an English page shows these texts in place of the
 * Spanish ones, and the two files stand side by side so that a change of one shows the other
 * (D-466, ADR-0046).
 */

import type { TwinOf } from '../../text/text-twin.ts';
import { countLabel } from '../import-card/format.ts';
import type * as Spanish from './revise-texts.ts';

export const REVISE_TEXTS: TwinOf<typeof Spanish.REVISE_TEXTS> = {
  open: 'My answers',
  openLabel: 'See my answers in this batch',
  heading: 'Your current answer',
  blank: 'No animal',
  noAnswer: 'You have no current answer on this sequence.',
  answerAgain: 'Answer again',
  explanation:
    'If you answer again, your new answer becomes the current one; the earlier one stays in the history and no longer counts, and PACHA counts again with the new one. You can change it while your batch is open.',
  limits:
    "If you already opened the experts' reply, you cannot change your answers on this sequence. A field that you answered in another batch shows as “done” and you do not change it here.",
  elsewhere: (count: number) =>
    count === 1
      ? 'One field that this batch does not ask: done, you do not change it here.'
      : `${countLabel(count)} fields that this batch does not ask: done, you do not change them here.`,
  position: (number: number, total: number) =>
    `Answer ${countLabel(number)} of ${countLabel(total)}, from the latest to the oldest`,
  older: 'Earlier',
  newer: 'Later',
  back: 'Back to the batch',
  loading: 'Looking for your answer…',
  answering: 'You are answering this sequence again.',
  readOnly: 'To change the boxes, press “Answer again”.',
  savedReadOnly: 'You saved your answer. To change the boxes, open it from “My answers”.',
  cancel: 'Cancel',
  removal:
    'If you remove an animal, PACHA deletes your saved answer on it at once, even if you cancel afterwards.',
  inRepair: 'This sequence is in repair: you cannot answer it again for now.',
  saved: 'Your new answer is now the current one.',
  needsTitle: 'What is missing to become Final',
  final: (field: string) => `${field}: Final`,
  missing: (field: string, count: number) =>
    count === 1
      ? `${field}: needs 1 more matching answer to become Final`
      : `${field}: needs ${countLabel(count)} more matching answers to become Final`,
  notFinal: (field: string) => `${field}: not Final yet`,
  seeNeeds: 'See what is missing',
  carryOn: 'Carry on with the batch',
  notInBatch: 'You did not answer that sequence in this batch.',
  answerGone: 'You no longer have a current answer on that sequence.',
  answerGoneWhy:
    'If you removed its animal, PACHA deleted the answer that you had saved, and the sequence is again one to answer.',
  batchCrumb: 'My answers',
};
