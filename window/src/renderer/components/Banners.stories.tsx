import type { Meta, StoryObj } from '@storybook/react-vite';
import { type ReactNode, useEffect } from 'react';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';

import '../../../.storybook/galleries.css';
import { Stage } from '../../../.storybook/stage.tsx';
import { Banner, BannerTone } from './Banner.tsx';
import { type BriefNotice, BriefNoticeProvider, useBriefNotices } from './BriefNotices.tsx';
import { Glyph } from './icons.tsx';
import { Toast } from './Notice.tsx';

// The brief notices and bands of the Figma frame «Diálogos y avisos» [78:9970].
function Gallery(): ReactNode {
  return (
    <div className="notices-gallery">
      <Toast icon={<Glyph name="check-circle" />} action={{ label: 'Deshacer', onAction: fn() }}>
        Guardada. Va a la nube en la próxima sincronización.
      </Toast>
      <Toast
        icon={<Glyph name="wifi-slash" />}
        action={{ label: 'Ver la bandeja', onAction: fn() }}
      >
        Sin conexión. 2 respuestas esperan en la bandeja de salida.
      </Toast>
      <Banner tone={BannerTone.Warning} icon={<Glyph name="warning" />}>
        62 dudas esperan fuera de un lote de revisión; la más antigua tiene 4 días.
      </Banner>
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        Epicollect trae 3 entradas nuevas. Nada cambia hasta que confirmes.
      </Banner>
      <Banner tone={BannerTone.Error} icon={<Glyph name="warning-circle" />}>
        Falta la licencia de las fotos: un paquete necesita las dos licencias.
      </Banner>
      <Banner tone={BannerTone.Success} icon={<Glyph name="check-circle" />}>
        Tarjeta importada: 652 archivos copiados y verificados.
      </Banner>
    </div>
  );
}

// Shows the notices when the story opens, as a screen does after an act.
function ShowOnOpen({ notices }: { readonly notices: readonly BriefNotice[] }): ReactNode {
  const { show } = useBriefNotices();
  useEffect(() => {
    for (const notice of notices) {
      show(notice);
    }
  }, [notices, show]);
  return null;
}

const SAVED: readonly BriefNotice[] = [{ text: 'Cambios guardados.' }];

const meta = {
  title: 'Components/Brief notices and bands',
  component: Banner,
  args: { tone: BannerTone.Info, icon: <Glyph name="info" />, children: 'Un aviso.' },
  decorators: [
    (Story) => (
      <Stage surface="page">
        <Story />
      </Stage>
    ),
  ],
} satisfies Meta<typeof Banner>;

export default meta;

type Story = StoryObj<typeof meta>;

/** The two toasts with an action and the four bands. */
export const All: Story = {
  render: () => <Gallery />,
  play: async ({ canvasElement }) => {
    const heights = [...canvasElement.querySelectorAll('.banner')].map((band) =>
      Math.round(band.getBoundingClientRect().height),
    );
    // The Figma's bands are 44 px high.
    await expect(heights).toEqual([44, 44, 44, 44]);
  },
};

/** The same gallery in the dark mode. */
export const AllDark: Story = { render: () => <Gallery />, globals: { mode: 'oscuro' } };

/**
 * The brief notice of «Aviso breve · guardado» at the foot of the window. The story keeps it for
 * a minute, so the screenshots catch it.
 */
export const Saved: Story = {
  render: () => (
    <BriefNoticeProvider duration={60_000}>
      <ShowOnOpen notices={SAVED} />
    </BriefNoticeProvider>
  ),
  play: async () => {
    // Radix also writes the text in a hidden announcement, so the check reads the region.
    const region = within(document.body).getByRole('region', { name: /^Avisos breves/u });
    const notice = await within(region).findByText('Cambios guardados.');
    await waitFor(() => expect(notice).toBeVisible());
  },
};

const UNDO = fn();

/** A notice without an action leaves by itself; one with an action waits for the person. */
export const Timing: Story = {
  render: () => (
    <BriefNoticeProvider duration={300}>
      <ShowOnOpen
        notices={[
          { text: 'Cambios guardados.' },
          {
            text: 'Guardada. Va a la nube en la próxima sincronización.',
            action: { label: 'Deshacer', onAction: UNDO },
          },
        ]}
      />
    </BriefNoticeProvider>
  ),
  play: async () => {
    const region = within(within(document.body).getByRole('region', { name: /^Avisos breves/u }));
    await region.findByText('Cambios guardados.');
    await waitFor(() => expect(region.queryByText('Cambios guardados.')).toBeNull(), {
      timeout: 3000,
    });
    await userEvent.click(region.getByRole('button', { name: 'Deshacer' }));
    await expect(UNDO).toHaveBeenCalledOnce();
  },
};
