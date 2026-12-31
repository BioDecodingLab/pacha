import type { Meta, StoryObj } from '@storybook/react-vite';
import { Tooltip } from 'radix-ui';
import type { ReactNode } from 'react';
import { expect, fn, within } from 'storybook/test';

import { Stage, StageRow } from '../../../.storybook/stage.tsx';
import '../../../.storybook/galleries.css';
import { AvatarTone } from './Avatar.tsx';
import { Breadcrumbs } from './Breadcrumbs.tsx';
import { PersonCard, PersonRailButton } from './PersonCard.tsx';
import { SearchBox } from './SearchBox.tsx';

// The four levels of the Figma component «Navegación/Migas» [395:690], with invented names.
function NavigationGallery(): ReactNode {
  const climb = fn();
  return (
    <Stage>
      <StageRow label="Migas, 1 nivel">
        <Breadcrumbs crumbs={[{ label: 'Inicio' }]} />
      </StageRow>
      <StageRow label="Migas, 2 niveles">
        <Breadcrumbs crumbs={[{ label: 'Anotar', onOpen: climb }, { label: 'Tomar un lote' }]} />
      </StageRow>
      <StageRow label="Migas, 3 niveles">
        <Breadcrumbs
          crumbs={[
            { label: 'Anotar', onOpen: climb },
            { label: 'Tomar un lote', onOpen: climb },
            { label: 'RIV03-0625' },
          ]}
        />
      </StageRow>
      <StageRow label="Migas, 4 niveles">
        <Breadcrumbs
          crumbs={[
            { label: 'Organización' },
            { label: 'Ajustes', onOpen: climb },
            { label: 'Campos de observación', onOpen: climb },
            { label: 'Especie' },
          ]}
        />
      </StageRow>
      <StageRow label="Buscar">
        <SearchBox onOpen={fn()} />
        <SearchBox onOpen={fn()} compact />
      </StageRow>
      <StageRow label="Persona">
        <div className="forest-gallery">
          <PersonCard
            name="Nora Salcedo"
            roles="Coordinadora · experta"
            tone={AvatarTone.Amber}
            pageName="Tu registro"
            onOpen={fn()}
          />
        </div>
        <div className="forest-gallery forest-gallery--rail">
          <Tooltip.Provider>
            <PersonRailButton
              name="Nora Salcedo"
              roles="Coordinadora · experta"
              tone={AvatarTone.Amber}
              pageName="Tu registro"
              onOpen={fn()}
            />
          </Tooltip.Provider>
        </div>
      </StageRow>
    </Stage>
  );
}

const meta = {
  title: 'Components/Navigation',
  component: NavigationGallery,
} satisfies Meta<typeof NavigationGallery>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The breadcrumbs of one to four levels, the two forms of the search and both forms of the person. */
export const All: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // Each trail ends on its current place, and only the levels with a screen are buttons.
    await expect(canvas.getAllByRole('navigation', { name: 'Migas de pan' })).toHaveLength(4);
    await expect(canvas.getAllByRole('button', { name: 'Anotar' })).toHaveLength(2);
    await expect(canvas.queryByRole('button', { name: 'Organización' })).toBeNull();
    await expect(canvas.getAllByRole('button', { name: 'Buscar en PACHA' })).toHaveLength(2);
  },
};
