import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  audienceDetail,
  type AudienceOption,
  EMPTY_DETAILS,
  factLines,
  factsIntro,
  factsTitle,
  folderNameOf,
  FoundingStep,
  groupDigits,
  isDeclinedAccess,
  missingDetails,
  missingSummary,
  needsAudience,
  NUMBER_SPACE,
  pageThatMends,
  publishedConfirmed,
  refusedClientIn,
  RequiredDetail,
  secretParts,
  stageOf,
  type StorageFacts,
} from './founding.ts';
import { GOOGLE_GUIDE, MICROSOFT_GUIDE } from './founding.fixtures.ts';

const GOOGLE_PERSONAL: StorageFacts = {
  storage: 'GoogleDrive',
  account_kind: 'Personal',
  needs_client: true,
  needs_join_code: true,
  keeps_own_login: false,
  quota: 15_000_000_000,
  people_limit: 100,
  item_limit: 500_000,
  files_per_season: 390_000,
  alert_share: 0.8,
  required_account: null,
};

describe('stageOf', () => {
  it('numbers the brand panel’s four stages as the Figma frames do', () => {
    expect(Object.values(FoundingStep).map(stageOf)).toEqual([
      0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 2, 3, 3,
    ]);
  });
});

describe('missingDetails', () => {
  it('lists the organisation’s name and the full name when only those are empty (E10)', () => {
    const draft = { ...EMPTY_DETAILS, displayName: 'Valeria', contact: 'v@example.org' };

    expect(missingDetails(draft)).toEqual([
      RequiredDetail.OrganisationName,
      RequiredDetail.FullName,
    ]);
  });

  it('never asks for the contact, which P3 of found_organisation leaves free', () => {
    const draft = {
      organisationName: 'Fundación Páramo Vivo',
      fullName: 'Valeria Montes',
      displayName: 'Valeria',
      contact: '',
    };

    expect(missingDetails(draft)).toEqual([]);
  });

  it('treats a field of spaces as missing and any other text as given', () => {
    fc.assert(
      fc.property(fc.string(), fc.string(), fc.string(), (organisation, full, display) => {
        const missing = missingDetails({
          organisationName: organisation,
          fullName: full,
          displayName: display,
          contact: '',
        });

        expect(missing.includes(RequiredDetail.OrganisationName)).toBe(organisation.trim() === '');
        expect(missing.includes(RequiredDetail.FullName)).toBe(full.trim() === '');
        expect(missing.includes(RequiredDetail.DisplayName)).toBe(display.trim() === '');
      }),
    );
  });
});

describe('missingSummary', () => {
  it('says what is missing in one sentence, as the banner of E10 shows it', () => {
    expect(missingSummary([RequiredDetail.OrganisationName, RequiredDetail.FullName])).toBe(
      'Faltan el nombre de la organización y tu nombre completo.',
    );
    expect(missingSummary([RequiredDetail.DisplayName])).toBe('Falta tu nombre visible.');
    expect(missingSummary(Object.values(RequiredDetail))).toBe(
      'Faltan el nombre de la organización, tu nombre completo y tu nombre visible.',
    );
  });
});

describe('folderNameOf', () => {
  it('names the folder «PACHA · » and the trimmed name (D-779)', () => {
    expect(folderNameOf('  Fundación Páramo Vivo ')).toBe('PACHA · Fundación Páramo Vivo');
  });

  it('turns each slash and backslash into a hyphen, as the core does', () => {
    expect(folderNameOf('Fauna/Flora')).toBe('PACHA · Fauna-Flora');
    expect(folderNameOf('Aves\\Peces/Ríos')).toBe('PACHA · Aves-Peces-Ríos');
  });
});

describe('publishedConfirmed', () => {
  const publish = {
    page: 'https://console.cloud.google.com/apis/credentials/consent',
    instruction: 'GooglePublishClient',
    confirmed_by_founder: false,
  };
  const create = {
    page: 'https://console.cloud.google.com/projectcreate',
    instruction: 'GoogleCreateProject',
    confirmed_by_founder: false,
  };

  it('needs the founder’s word only when the guide holds the step that publishes', () => {
    expect(publishedConfirmed([create, publish], false)).toBe(false);
    expect(publishedConfirmed([create, publish], true)).toBe(true);
    expect(publishedConfirmed([create], false)).toBe(true);
  });
});

describe('secretParts', () => {
  // The cards empty the day when she changes her storage, so this test alone holds the rule that
  // no other storage carries one (D-899).
  it.each(['GoogleDrive', 'NetworkDrive'] as const)(
    'gives %s no day of expiry, even when a day is at hand',
    (storage) => {
      expect(secretParts(storage, 'secreto', '2027-05-31').secret_expiry).toBeNull();
    },
  );
});

describe('groupDigits', () => {
  it('groups thousands with a space that does not break, as Spanish texts write them', () => {
    expect(NUMBER_SPACE).toBe('\u00a0');
    expect(groupDigits(500_000)).toBe('500\u00a0000');
    expect(groupDigits(400_000.0000001)).toBe('400\u00a0000');
    expect(groupDigits(1_234_567)).toBe('1\u00a0234\u00a0567');
    expect(groupDigits(999)).toBe('999');
  });

  it('keeps every digit of any whole number and no space that breaks', () => {
    fc.assert(
      fc.property(fc.nat(), (value) => {
        const grouped = groupDigits(value);

        expect(grouped).not.toContain(' ');
        expect(grouped.replaceAll(NUMBER_SPACE, '')).toBe(String(value));
      }),
    );
  });
});

describe('factLines', () => {
  it('words the four facts of a personal Google account in the Figma’s order (D-781)', () => {
    const lines = factLines(GOOGLE_PERSONAL);

    expect(lines).toHaveLength(4);
    expect(lines[0]).toBe('Tu cuenta tiene 15 GB, compartidos con Gmail y Fotos.');
    expect(lines[2]).toContain('como máximo 100 personas');
    expect(lines[3]).toContain('500\u00a0000 elementos');
    expect(lines[3]).toContain('unos 390\u00a0000 archivos');
    expect(lines[3]).toContain('al llegar al 80\u00a0%: 400\u00a0000 elementos');
  });

  it('leaves out each fact that the core leaves empty, such as Microsoft’s room', () => {
    const lines = factLines({
      ...GOOGLE_PERSONAL,
      storage: 'OneDrive',
      quota: null,
      people_limit: null,
      item_limit: null,
      alert_share: null,
      required_account: 'AzureAccount',
    });

    expect(lines).toEqual([
      'Necesitas una cuenta de Azure, y el secreto del cliente vence: PACHA te avisa 60 días antes para que lo renueves.',
    ]);
  });
});

describe('factsTitle', () => {
  it('names the kind of account in the card’s title', () => {
    expect(factsTitle('GoogleDrive', 'Personal')).toBe(
      'Antes de fundar: tu cuenta personal de Google',
    );
    expect(factsTitle('GoogleDrive', 'Organisation')).toBe(
      'Antes de fundar: tu cuenta de Google Workspace',
    );
    expect(factsTitle('OneDrive', 'Personal')).toBe('Antes de fundar: tu cuenta de Microsoft');
  });
});

describe('factsIntro', () => {
  it('names the kind of account in the card’s intro, as frame 935:152744 does', () => {
    const lead = 'El cliente de la organización está listo. Esto es lo que significa fundar con';
    expect(factsIntro('GoogleDrive', 'Personal')).toBe(`${lead} una cuenta personal de Google:`);
    expect(factsIntro('GoogleDrive', 'Organisation')).toBe(
      `${lead} una cuenta de Google Workspace:`,
    );
    expect(factsIntro('OneDrive', 'Personal')).toBe(`${lead} una cuenta de Microsoft:`);
  });
});

const INTERNAL: AudienceOption = {
  audience: 'Internal',
  shows_warning: false,
  people_limit: null,
  admits: 'WorkspaceAccountsOnly',
};
const EXTERNAL: AudienceOption = {
  audience: 'External',
  shows_warning: true,
  people_limit: 100,
  admits: 'AnyGoogleAccount',
};

describe('needsAudience', () => {
  it('asks for an audience only for a Google account of an organisation (P1 of list_client_audiences)', () => {
    const asked = (['GoogleDrive', 'OneDrive', 'NetworkDrive'] as const).flatMap((storage) =>
      (['Personal', 'Organisation'] as const)
        .filter((kind) => needsAudience(storage, kind))
        .map((kind) => `${storage}/${kind}`),
    );

    expect(asked).toEqual(['GoogleDrive/Organisation']);
  });
});

describe('audienceDetail', () => {
  it('words the two clients of a Workspace account as frame 936:152695 does (V4.1)', () => {
    expect(audienceDetail(INTERNAL, [INTERNAL, EXTERNAL])).toBe(
      'No muestra la advertencia de Google y no tiene el límite de 100 personas, pero solo admite las cuentas de tu Workspace.',
    );
    expect(audienceDetail(EXTERNAL, [INTERNAL, EXTERNAL])).toBe(
      'Admite cualquier cuenta de Google, con la advertencia y el límite de 100 personas.',
    );
  });

  it('names only what the core gives, so a field the core changes changes the text', () => {
    expect(audienceDetail({ ...EXTERNAL, shows_warning: false }, [EXTERNAL])).toBe(
      'Admite cualquier cuenta de Google, con el límite de 100 personas.',
    );
    expect(audienceDetail({ ...EXTERNAL, people_limit: null }, [])).toBe(
      'Admite cualquier cuenta de Google, con la advertencia.',
    );
    expect(audienceDetail({ ...EXTERNAL, shows_warning: false, people_limit: null }, [])).toBe(
      'Admite cualquier cuenta de Google.',
    );
    expect(audienceDetail(INTERNAL, [INTERNAL])).toBe(
      'No muestra la advertencia de Google, pero solo admite las cuentas de tu Workspace.',
    );
    expect(audienceDetail({ ...INTERNAL, shows_warning: true }, [INTERNAL])).toBe(
      'Solo admite las cuentas de tu Workspace.',
    );
  });

  it('writes the limit of any size with its digits grouped', () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 10_000_000 }), (people) => {
        const limited = { ...EXTERNAL, people_limit: people };

        expect(audienceDetail(limited, [limited])).toContain(
          `el límite de ${groupDigits(people)} personas`,
        );
        expect(audienceDetail(INTERNAL, [INTERNAL, limited])).toContain(
          `no tiene el límite de ${groupDigits(people)} personas`,
        );
      }),
    );
  });
});

describe('refusedClientIn', () => {
  it.each(['ClientNotRecognised', 'ProgramInterfaceNotSwitchedOn'])(
    'reads %s as a problem of the client',
    (exception) => {
      expect(refusedClientIn({ status: 503, body: { exception } })).toBe(exception);
    },
  );

  it.each([
    { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    { status: 503, body: { exception: 'toString' } },
    { status: 409, body: { exception: 'ClientNotRecognised' } },
    { status: 500, body: 'Internal Server Error' },
    { status: 503, body: null },
  ])('reads another reason in $status $body', (refusal) => {
    expect(refusedClientIn(refusal)).toBeUndefined();
  });
});

describe('pageThatMends', () => {
  it.each([
    ['ClientNotRecognised', GOOGLE_GUIDE, 'https://console.developers.google.com/auth/clients'],
    [
      'ProgramInterfaceNotSwitchedOn',
      GOOGLE_GUIDE,
      'https://console.cloud.google.com/apis/library/drive.googleapis.com',
    ],
    [
      'ClientNotRecognised',
      MICROSOFT_GUIDE,
      'https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps',
    ],
  ] as const)('opens the page of the step that mends %s', (problem, guide, page) => {
    expect(pageThatMends(guide, problem)).toBe(page);
  });

  it('opens no page when the guide lacks the step', () => {
    expect(pageThatMends(MICROSOFT_GUIDE, 'ProgramInterfaceNotSwitchedOn')).toBeNull();
  });
});

describe('isDeclinedAccess', () => {
  it('reads the server’s plain-text 500 as the declined access of E9', () => {
    expect(isDeclinedAccess({ status: 500, body: 'Internal Server Error' })).toBe(true);
  });

  it.each([
    { status: 500, body: { exception: 'CoreFault' } },
    { status: 503, body: { exception: 'CloudStoreUnavailable' } },
    { status: 409, body: { exception: 'ComputerLoginInUse' } },
    { status: 501, body: 'not JSON' },
    { status: 500, body: null },
  ])('keeps $status with $body apart from a declined access', (refusal) => {
    expect(isDeclinedAccess(refusal)).toBe(false);
  });
});
