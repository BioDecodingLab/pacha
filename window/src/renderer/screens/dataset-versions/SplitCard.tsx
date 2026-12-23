/**
 * The card «Reparto por lugares» of the preview: which stations test, how PACHA drew them and what
 * each of the six checks tests (frames 712:97902 and 713:97639; D-627, D-628).
 */

import { type ReactNode, useState } from 'react';

import { Banner, BannerTone } from '../../components/Banner.tsx';
import { Button, ButtonVariant } from '../../components/Button.tsx';
import { CardHeader } from '../../components/CardHeader.tsx';
import { Glyph } from '../../components/icons.tsx';
import { TileTone } from '../../components/IconTile.tsx';
import { Modal } from './Modal.tsx';
import { counted, figure, listed, TEXTS } from './texts.ts';
import { checksOf, type Names, partsOf, type Preview, stationName } from './version-view.ts';

/**
 * Lists the stations by locality, each with its habitat and whether it tests.
 *
 * @param props - The preview and the names.
 * @returns One list for each locality.
 */
function Localities({
  preview,
  names,
}: {
  readonly preview: Preview;
  readonly names: Names;
}): ReactNode {
  const { split } = preview;
  const held = new Set(split.held_back_stations);
  const validation = new Set(
    split.groups.filter((group) => group.group === 2).flatMap((group) => group.stations),
  );
  const localities = [...new Set(split.station_places.map((place) => place.locality))];
  return (
    <>
      <h3>{TEXTS.stationsByPlace}</h3>
      {localities.map((locality) => {
        const places = split.station_places.filter((place) => place.locality === locality);
        const habitats = [...new Set(places.map((place) => place.habitat))];
        return (
          <section key={locality} className="versions-locality">
            <p className="versions-split__locality">
              <strong>{locality}</strong> · {listed(habitats)}
            </p>
            <ul className="versions-stations" aria-label={`Estaciones de ${locality}`}>
              {places.map((place) => {
                const part = held.has(place.station)
                  ? TEXTS.held
                  : validation.has(place.station)
                    ? TEXTS.validates
                    : TEXTS.trains;
                return (
                  <li
                    key={place.station}
                    className={held.has(place.station) ? 'versions-station--test' : undefined}
                  >
                    {stationName(place.station, split, names)}
                    <span>{part}</span>
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </>
  );
}

/**
 * Draws the card of the split.
 *
 * @param props - The preview and the names.
 * @returns The card; a scope without a fair split says so and draws nothing.
 */
export function SplitCard({
  preview,
  names,
}: {
  readonly preview: Preview;
  readonly names: Names;
}): ReactNode {
  const [shown, setShown] = useState(false);
  const { split } = preview;
  const parts = partsOf(split, names);
  const total = split.station_places.length;
  const header = (
    <CardHeader
      title={TEXTS.split}
      subtitle={TEXTS.splitNote}
      icon={<Glyph name="shuffle" />}
      iconTone={TileTone.Info}
    />
  );
  if (split.held_back_stations.length === 0) {
    return (
      <section className="versions-card" aria-label={TEXTS.split}>
        {header}
        <p>
          Ningún lugar se aparta: todos entrenan y la versión no tiene prueba en un lugar nuevo.
        </p>
      </section>
    );
  }
  return (
    <section className="versions-card versions-split" aria-label={TEXTS.split}>
      {header}
      <p>
        <strong>
          Prueba en {figure(parts.test.length)} de {counted(total, 'lugar', 'lugares')}
        </strong>
      </p>
      <ul className="versions-stations" aria-label={TEXTS.testPlaces}>
        {parts.test.map((code) => (
          <li key={code} className="versions-station--test">
            {code}
          </li>
        ))}
      </ul>
      {split.groups.length === 0 ? null : (
        <p>
          El grupo 2 ({counted(parts.validation.length, 'lugar', 'lugares')}) valida y entrenan los
          grupos 3 a 5 ({counted(parts.training.length, 'lugar', 'lugares')}). Un lugar de prueba
          nunca se ve al entrenar.
        </p>
      )}
      <ul className="versions-checks">
        {checksOf(preview, names).map((check) => (
          <li key={check.text}>
            <span className={check.passes ? 'versions-check--pass' : 'versions-check--fail'}>
              <Glyph name={check.passes ? 'check-circle' : 'warning'} />
              <span className="versions-hidden">{check.passes ? 'Pasa:' : 'No pasa:'}</span>
            </span>
            {check.text}
          </li>
        ))}
      </ul>
      <Banner tone={BannerTone.Info} icon={<Glyph name="info" />}>
        {TEXTS.localitiesNote}
      </Banner>
      <p className="versions-note">
        {preview.failed_checks.length === 0
          ? `Pasó el sorteo n.º ${figure(split.draws_made)}.`
          : // Every draw was made and none passed, so the number names no draw (UC-08 E7, D-642).
            `PACHA hizo ${figure(split.draws_made)} sorteos y ninguno pasa todas las ` +
            'comprobaciones. La tarjeta muestra uno que falla las marcadas.'}{' '}
        El alcance, los ajustes y el número de la línea fijan el orden al azar: pedirlo otra vez da
        el mismo reparto.
      </p>
      <Button
        variant={ButtonVariant.Text}
        icon={<Glyph name="question" />}
        onClick={() => {
          setShown(true);
        }}
      >
        {TEXTS.howDrawn}
      </Button>
      {shown ? (
        <Modal
          title={TEXTS.howTitle}
          description={TEXTS.howText}
          onClose={() => {
            setShown(false);
          }}
        >
          <h3>{TEXTS.order}</h3>
          <ol className="versions-stations">
            {split.random_order.map((station) => (
              <li
                key={station}
                className={
                  split.held_back_stations.includes(station) ? 'versions-station--test' : undefined
                }
              >
                {stationName(station, split, names)}
                {split.held_back_stations.includes(station) ? <span>{TEXTS.held}</span> : null}
              </li>
            ))}
          </ol>
          <Localities preview={preview} names={names} />
        </Modal>
      ) : null}
    </section>
  );
}
