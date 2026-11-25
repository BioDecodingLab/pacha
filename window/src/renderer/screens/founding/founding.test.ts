import fc from 'fast-check';
import { describe, expect, it } from 'vitest';

import {
  EMPTY_DETAILS,
  factLines,
  factsIntro,
  factsTitle,
  folderNameOf,
  FoundingStep,
  groupDigits,
  missingDetails,
  missingSummary,
  NUMBER_SPACE,
  publishedConfirmed,
  RequiredDetail,
  stageOf,
  type StorageFacts,
} from './founding.ts';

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
    expect(Object.values(FoundingStep).map(stageOf)).toEqual([0, 0, 0, 0, 1, 2, 2, 3]);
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
