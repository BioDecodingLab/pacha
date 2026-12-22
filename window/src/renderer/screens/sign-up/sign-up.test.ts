/** The rules of the sign-up screens that need no drawing (UC-44). */

import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import { joinCode, refused } from './sign-up.fixtures.ts';
import {
  clientOfCode,
  folderAccessOf,
  missingOf,
  readActRefusal,
  readJoinCode,
  readRefusal,
  rolesText,
  storageOfClient,
} from './sign-up.ts';
import { SIGN_UP_TEXTS } from './texts.ts';

// The text that the core's `JoinCode.text` wrote for an invented client with the secret
// «clave-ñ», so the window reads the format that the core writes.
const FROM_THE_CORE =
  'pacha-join-1.eyJjbGllbnRfaWQiOiIxMjM0LWludmVudGVkLmFwcHMuZ29vZ2xldXNlcmNvbnRlbnQuY29tIiwic2VjcmV0IjoiY2xhdmUtw7EiLCJmb3VuZGluZ19maW5nZXJwcmludCI6ImFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWJhYmFiYWIifQ';

// A code of any content, unpadded as the core writes it.
function coded(json: string): string {
  return `pacha-join-1.${btoa(json).replace(/=+$/u, '')}`;
}

describe('the join code', () => {
  it('gives the client of a code that the core wrote, with spaces around it (main.1)', () => {
    expect(readJoinCode(`  ${FROM_THE_CORE}\n`)).toEqual({
      clientId: '1234-invented.apps.googleusercontent.com',
      secret: 'clave-ñ',
    });
  });

  it('refuses every code that a mail program cut (E11)', () => {
    fc.assert(
      fc.property(fc.integer({ min: 0, max: FROM_THE_CORE.length - 1 }), (end) => {
        expect(readJoinCode(FROM_THE_CORE.slice(0, end))).toBeUndefined();
      }),
    );
  });

  it('reads back the client of any code, whatever characters it carries', () => {
    fc.assert(
      fc.property(fc.stringMatching(/^[a-z0-9.-]{1,60}$/u), (clientId) => {
        expect(readJoinCode(joinCode(clientId))?.clientId).toBe(clientId);
      }),
    );
  });

  it.each([
    ['another prefix', joinCode().replace('pacha-join-1.', 'pacha-join-2.')],
    ['an empty client', joinCode('')],
    ['a short fingerprint', joinCode('client', 'ab')],
    [
      'a field more',
      coded(`{"client_id":"c","secret":null,"founding_fingerprint":"${'ab'.repeat(32)}","a":1}`),
    ],
    ['no object', coded('7')],
    [
      'a secret that is no text',
      coded(`{"client_id":"c","secret":7,"founding_fingerprint":"${'ab'.repeat(32)}"}`),
    ],
    ['the invented code of the Figma', 'K7Q4-M9X2-PL8R'],
  ])('refuses %s', (_, code) => {
    expect(readJoinCode(code)).toBeUndefined();
  });

  it('names the storage of the client by its form and hands the secret to the sign-in', () => {
    expect(storageOfClient('1.apps.googleusercontent.com')).toBe('GoogleDrive');
    expect(storageOfClient('5678-invented-azure')).toBe('OneDrive');
    expect(clientOfCode({ clientId: 'c', secret: 's' })).toMatchObject({
      client_id: 'c',
      secret: 's',
    });
  });
});

describe('what a refusal means', () => {
  it.each([
    [409, 'ComputerLoginInUse', 'login-in-use'],
    [409, 'DisplayNameInUse', 'name-in-use'],
    [404, 'UnknownIdentifier', 'no-record'],
  ])('reads %d %s as %s', (status, exception, kind) => {
    expect(readRefusal(refused(status, exception)).kind).toBe(kind);
  });

  it.each([
    [503, 'CloudStoreUnavailable', SIGN_UP_TEXTS.failure.noStore],
    [507, 'CloudNeeded', SIGN_UP_TEXTS.failure.noStore],
    [503, 'TrustedTimeUnknown', SIGN_UP_TEXTS.failure.noTime],
    [503, 'SecureStoreUnavailable', SIGN_UP_TEXTS.failure.noSecureStore],
    [503, 'CoreNotStarted', SIGN_UP_TEXTS.failure.noCore],
  ])('words %d %s', (status, exception, text) => {
    expect(readRefusal(refused(status, exception))).toEqual({ kind: 'message', text });
  });

  it.each([
    [501, 'OperationNotBuilt'],
    [500, 'CoreFault'],
    [500, undefined],
  ])('reads %d %s as a fault of PACHA', (status, exception) => {
    expect(readRefusal(refused(status, exception))).toEqual({ kind: 'fault' });
  });

  it('reads the silence of the core after an act that may have saved as a fault', () => {
    expect(readActRefusal({ outcome: 'core-unavailable' })).toEqual({ kind: 'fault' });
  });

  it.each([
    ['a query', readRefusal, 'core-unavailable'],
    ['an act that never left', readActRefusal, 'not-sent'],
  ] as const)('words the silence of the core after %s', (_, read, outcome) => {
    expect(read({ outcome })).toEqual({ kind: 'message', text: SIGN_UP_TEXTS.failure.noCore });
  });
});

describe('the form and the ready card', () => {
  it('counts a name of white space as missing, and each unmet condition (E6, V2)', () => {
    expect(
      missingOf({ fullName: '  ', displayName: '', commitment: false, computer: false }),
    ).toEqual({ fullName: true, displayName: true, commitment: true, computer: true });
  });

  it.each([
    [['coordinator', 'annotator'], 'coordinator'],
    [['expert'], 'restricted'],
    [['specialist'], 'restricted'],
    [['annotator', 'ML practitioner'], 'shared'],
    [[], 'shared'],
  ] as const)('opens for %j the folders of %s (main.4, V8, E2)', (roles, access) => {
    expect(folderAccessOf(roles)).toBe(access);
  });

  it('words the roles, or the wait for one', () => {
    expect(rolesText(['annotator', 'expert'])).toBe('anotador, experto');
    expect(rolesText([])).toBe('miembro esperando un rol');
  });
});
