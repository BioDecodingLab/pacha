/**
 * The invented organisation, people and codes of the sign-up stories and tests, with a fake
 * core that answers every operation of a successful sign-up (D-1082).
 */

import { FakeLocalApi } from '../../api/fake-local-api.ts';
import { CallOutcome } from '../../api/local-api.ts';

/**
 * A call that succeeded.
 *
 * @param answer - The operation's answer.
 * @returns The result.
 */
export function done<T>(answer: T): { outcome: typeof CallOutcome.Done; answer: T } {
  return { outcome: CallOutcome.Done, answer };
}

/**
 * A call that the core refused.
 *
 * @param status - The HTTP status.
 * @param exception - The contract's exception or the unavailable reason; none for a plain text.
 * @returns The result.
 */
export function refused(
  status: number,
  exception?: string,
): { outcome: typeof CallOutcome.Refused; refusal: { status: never; body: never } } {
  const body = exception === undefined ? 'Internal Server Error' : { exception };
  return {
    outcome: CallOutcome.Refused,
    refusal: { status: status as never, body: body as never },
  };
}

/** A Google client, as every client identifier of Google ends. */
export const GOOGLE_CLIENT = '1234-invented.apps.googleusercontent.com';

/** An Azure client, a plain identifier. */
export const AZURE_CLIENT = '5678-invented-azure';

/**
 * Writes a join code as the core does.
 *
 * @param clientId - The client the code carries.
 * @param fingerprint - The fingerprint of the founding record.
 * @returns The code.
 */
export function joinCode(clientId: string = GOOGLE_CLIENT, fingerprint = 'ab'.repeat(32)): string {
  const content = { client_id: clientId, secret: null, founding_fingerprint: fingerprint };
  const payload = btoa(JSON.stringify(content))
    .replaceAll('+', '-')
    .replaceAll('/', '_')
    .replace(/=+$/u, '');
  return `pacha-join-1.${payload}`;
}

export const PARAMO = {
  organisation: '00000000-0000-4000-8000-000000000001',
  name: 'Fundación Páramo Vivo',
  shared_by: 'Nora Salcedo',
};

export const NUBE = {
  organisation: '00000000-0000-4000-8000-000000000002',
  name: 'Grupo Nube',
  shared_by: 'Iván Lema',
};

export const ACCOUNT = 'sara.ortiz@example.org';

export const COMMITMENT = 'mantener en reserva a las personas que vea en sus fotos y videos.';

const PREFIX = '/synchronisation/';

/**
 * A core in which Sara, whom a coordinator recorded as an annotator, signs up.
 *
 * @returns The fake; a test or story replaces the answers of the path it walks.
 */
export function invitedApi(): FakeLocalApi {
  return (
    new FakeLocalApi()
      .answer(`${PREFIX}get_storage_account`, done(ACCOUNT))
      .answer(`${PREFIX}list_organisations_found`, done([PARAMO]))
      .answer(
        `${PREFIX}get_sign_up_prefill`,
        done({
          suggested_full_name: 'Sara Ortiz',
          recorded_by_coordinator: true,
          commitment_text: COMMITMENT,
        }),
      )
      .answer(`${PREFIX}sign_up`, done(undefined))
      .answer(`${PREFIX}register_computer_key`, done(undefined))
      .answer(
        `${PREFIX}get_sign_up_result`,
        done({
          organisation: PARAMO.name,
          roles: ['annotator'],
          account: ACCOUNT,
          computer_key: 'llave-inventada',
        }),
      )
      .answer(`${PREFIX}get_disk_lock_advice`, done(null))
      // The frame that follows a sign-up recovers the background work before its screens call.
      .answer('/desktop_shell/recover_background_work', {
        outcome: CallOutcome.Done,
        answer: undefined,
      })
  );
}
