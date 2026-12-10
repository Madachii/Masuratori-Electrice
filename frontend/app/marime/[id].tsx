import { Segmented } from '@/components/meter/measurement-list';
import { span } from '@/components/meter/power-card';
import { Pill, Reading, SectionHeading } from '@/components/meter/reading';
import { BandScale, LoadBar, PHASE_BG } from '@/components/meter/scales';
import { NoTrend, TrendChart } from '@/components/meter/trend-chart';
import { Screen } from '@/components/screen';
import { Card } from '@/components/ui/card';
import { Icon } from '@/components/ui/icon';
import { Text } from '@/components/ui/text';
import { useMeterContext } from '@/hooks/meter-context';
import { useBackendSeries, type SeriesRange } from '@/hooks/use-series';
import { MEASUREMENT_GROUPS } from '@/lib/dashboard';
import {
  ERROR_LABEL,
  LABEL,
  clock,
  dateTime,
  de,
  num,
  rawText,
  seriesScale,
  shortDate,
} from '@/lib/format';
import {
  CROSS_CHECKED,
  DEF_BY_ID,
  type Measurement,
  type MeasurementDef,
  type MeasurementId,
  type ValidationError,
} from '@/lib/measurements';
import { PHASE_CURRENTS, bandFor, bandSentence, inBand, phaseOf } from '@/lib/ranges';
import { cn } from '@/lib/utils';
import { router, useLocalSearchParams } from 'expo-router';
import { CheckIcon, ChevronLeftIcon, MinusIcon, XIcon } from 'lucide-react-native';
import * as React from 'react';
import { Pressable, ScrollView, View } from 'react-native';

export default function MeasurementDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  // Own keys only: "constructor" or "toString" in the address are not measurements.
  const def =
    id && Object.prototype.hasOwnProperty.call(DEF_BY_ID, id)
      ? DEF_BY_ID[id as MeasurementId]
      : null;

  return (
    <Screen>
      <Pressable
        onPress={() => (router.canGoBack() ? router.back() : router.navigate('/marimi'))}
        accessibilityRole="link"
        className="-ml-1 flex-row items-center gap-1 self-start py-1">
        <Icon as={ChevronLeftIcon} className="size-6 text-primary" />
        <Text className="text-lg font-sans-semibold text-primary">Mărimi</Text>
      </Pressable>
      {def ? (
        <Detail def={def} />
      ) : (
        <Text className="text-muted-foreground">Mărime necunoscută.</Text>
      )}
    </Screen>
  );
}

function Detail({ def }: { def: MeasurementDef }) {
  const { readings, loading, meter } = useMeterContext();
  const m = readings.snapshot[def.id];
  const phase = phaseOf(def.id);
  const group = MEASUREMENT_GROUPS.find((g) => g.ids.includes(def.id))?.title;

  return (
    <>
      <View className="gap-2">
        <View className="flex-row items-center gap-2">
          {phase ? <View className={cn('size-3.5 rounded-md', PHASE_BG[phase])} /> : null}
          <Text className="font-sans-semibold text-muted-foreground">
            {phase ? `Faza L${phase}` : group}
          </Text>
        </View>
        <Text role="heading" aria-level={1} variant="title">
          {LABEL[def.id]}
        </Text>
      </View>

      {!m && readings.error ? (
        // No value because the counter could not be read (or has no reading yet), not because
        // it does not send this measurement.
        <Card className="p-6">
          <Text className="text-muted-foreground">{readings.error}</Text>
        </Card>
      ) : !m && !loading ? (
        <Card className="p-6">
          <Text className="text-muted-foreground">Contorul nu trimite această mărime.</Text>
        </Card>
      ) : (
        <>
          <ValueCard def={def} m={m} ratedCurrent={meter.ratedCurrent} />
          <TrendCard def={def} />
          {m ? <Checks def={def} m={m} /> : null}
        </>
      )}
    </>
  );
}

function ValueCard({
  def,
  m,
  ratedCurrent,
}: {
  def: MeasurementDef;
  m?: Measurement;
  ratedCurrent: number;
}) {
  const band = bandFor(def.id);
  const value = m?.valid ? m.value : null;
  // A correct reading can still be outside the band: said apart from "Valid", never instead.
  const outside = !!band && value !== null && !inBand(band, value);
  const note = [
    band && value !== null ? bandSentence(band, value) : null,
    m ? `citit la ${clock(m.timestamp)}` : null,
  ]
    .filter(Boolean)
    .join(' · ');

  return (
    <Card className="gap-5 p-6">
      <View className="flex-row items-start justify-between gap-3">
        <Reading m={m} size="2xl" alarm={outside} className="flex-1" />
        {m ? (
          <View className="items-end gap-2">
            {m.valid ? (
              <Pill tone="ok" icon={<Icon as={CheckIcon} className="size-4 text-ok" />}>
                Valid
              </Pill>
            ) : (
              <Pill tone="bad">{ERROR_LABEL[m.error!]}</Pill>
            )}
            {outside ? <Pill tone="bad">În afara benzii</Pill> : null}
          </View>
        ) : null}
      </View>
      {m && !m.valid ? <Text className="text-muted-foreground">raw {rawText(m)}</Text> : null}
      {band ? <BandScale band={band} value={value} full /> : null}
      {PHASE_CURRENTS.includes(def.id) ? (
        <LoadBar value={value} rated={ratedCurrent} phase={phaseOf(def.id)!} />
      ) : null}
      {note ? (
        <Text className="text-muted-foreground">
          {note.charAt(0).toUpperCase() + note.slice(1)}
        </Text>
      ) : null}
    </Card>
  );
}

const RANGES: { value: SeriesRange; label: string }[] = [
  { value: 'month', label: '1 lună' },
  { value: 'quarter', label: '3 luni' },
  { value: 'all', label: 'Tot' },
];

/**
 * The measurement over time: from the history the backend keeps when there is one, otherwise
 * from the readings since the app opened.
 */
function TrendCard({ def }: { def: MeasurementDef }) {
  const { meter, readings } = useMeterContext();
  const [range, setRange] = React.useState<SeriesRange>('all');
  const [table, setTable] = React.useState(false);
  const backend = useBackendSeries(def, meter.id, range, readings.updatedAt);
  // Both carry when each value was read: the backend stores it, the app keeps it per reading.
  const points = backend ? backend.points : (readings.history[def.id] ?? []);
  const values = points.map((p) => p.v);
  const times = points.map((p) => p.at);

  const { factor, unit } = seriesScale(def.unit, values);
  const data = values.map((v) => v * factor);
  const decimals = factor === 1 ? def.decimals : 2;
  const band = bandFor(def.id);
  // Large counters (26 360,00 kWh) need a smaller size to stay on one line in a third of the card.
  const long = data.some((v) => num(v, decimals).length > 8);
  const stats =
    data.length > 0
      ? [
          { label: 'Minim', v: Math.min(...data) },
          { label: 'Medie', v: data.reduce((a, b) => a + b, 0) / data.length },
          { label: 'Maxim', v: Math.max(...data) },
        ]
      : [];

  // Dates under the chart; hours when every reading is from the same day.
  const sameDay = times.length > 0 && shortDate(times[0]) === shortDate(times[times.length - 1]);
  const when = (ms: number) => (sameDay ? clock(ms).slice(0, 5) : shortDate(ms));

  // Each reading's moment: the day and hour for the stored history, to the second for the
  // readings since the app opened.
  const at = (i: number) => (backend ? dateTime(times[i]) : clock(times[i]));
  const scaled = band && {
    lo: band.lo * factor,
    hi: band.hi * factor,
    nominal: band.nominal !== undefined ? band.nominal * factor : undefined,
  };
  const outsideCount = scaled ? data.filter((v) => v < scaled.lo || v > scaled.hi).length : 0;
  const summary =
    data.length > 1
      ? [
          `${LABEL[def.id]}, ${data.length} ${de(data.length)}citiri de la ${at(0)} până la ${at(data.length - 1)}`,
          `între ${num(Math.min(...data), decimals)} și ${num(Math.max(...data), decimals)} ${unit}`,
          `ultima ${num(data[data.length - 1], decimals)} ${unit}`,
          scaled
            ? outsideCount === 0
              ? 'toate în banda normală'
              : outsideCount === 1
                ? 'una în afara benzii normale'
                : `${outsideCount} ${de(outsideCount)}în afara benzii normale`
            : null,
        ]
          .filter(Boolean)
          .join(', ')
      : undefined;

  const empty = backend
    ? backend.loading
      ? 'Se încarcă istoricul…'
      : backend.error
        ? `Istoricul nu a putut fi citit: ${backend.error}`
        : 'Prea puține citiri în acest interval'
    : 'Graficul apare după câteva citiri';

  return (
    <Card className="gap-4 p-6">
      <View className="flex-row items-baseline justify-between gap-3">
        <Text variant="cardTitle">Evoluție</Text>
        {backend ? (
          data.length > 0 ? (
            <Text className="text-muted-foreground">
              {data.length === 1 ? 'o citire' : `${data.length} ${de(data.length)}citiri`}
            </Text>
          ) : null
        ) : data.length > 1 ? (
          <Text className="text-muted-foreground">
            ultimele {span(times[times.length - 1] - times[0])}
          </Text>
        ) : null}
      </View>
      {backend ? <Segmented value={range} onChange={setRange} options={RANGES} size="sm" /> : null}
      {data.length > 1 ? (
        <View className="gap-2">
          <TrendChart
            data={data}
            times={times}
            height={160}
            axis
            band={scaled}
            decimals={decimals}
            unit={unit}
            when={at}
            summary={summary}
            dim={!!backend?.loading}
          />
          {times ? (
            <View className="flex-row justify-between">
              <Text className="text-xs text-muted-foreground">{when(times[0])}</Text>
              <Text className="text-xs text-muted-foreground">{when(times[times.length - 1])}</Text>
            </View>
          ) : null}
        </View>
      ) : (
        <NoTrend height={120} text={empty} />
      )}
      {data.length > 1 && scaled ? (
        <View className="flex-row flex-wrap gap-x-4 gap-y-1">
          <View className="flex-row items-center gap-1.5">
            <View className="h-3 w-4 bg-band/25" />
            <Text className="text-sm text-muted-foreground">
              banda normală {num(scaled.lo, band!.decimals)}–{num(scaled.hi, band!.decimals)} {unit}
            </Text>
          </View>
          {outsideCount > 0 ? (
            <View className="flex-row items-center gap-1.5">
              <View className="size-2.5 rounded-full bg-destructive" />
              <Text className="text-sm text-muted-foreground">
                {outsideCount === 1
                  ? 'o citire în afara benzii'
                  : `${outsideCount} ${de(outsideCount)}citiri în afara benzii`}
              </Text>
            </View>
          ) : null}
        </View>
      ) : null}
      {data.length > 1 ? (
        <Pressable
          onPress={() => setTable((v) => !v)}
          accessibilityRole="button"
          aria-expanded={table}
          className="-my-1 self-start py-1">
          <Text className="font-sans-semibold text-primary">
            {table ? 'Ascunde valorile' : 'Arată valorile'}
          </Text>
        </Pressable>
      ) : null}
      {table && data.length > 1 ? (
        <ValueTable data={data} at={at} decimals={decimals} unit={unit} band={scaled} />
      ) : null}
      {backend && backend.dropped > 0 ? (
        <Text className="text-sm text-muted-foreground">
          {backend.dropped === 1
            ? 'O valoare invalidă nu apare în grafic.'
            : `${backend.dropped} ${de(backend.dropped)}valori invalide nu apar în grafic.`}
        </Text>
      ) : null}
      {stats.length ? (
        <View className="flex-row gap-4 border-t border-border pt-4">
          {stats.map((s) => (
            <View key={s.label} className="flex-1 gap-0.5">
              <Text className="text-sm text-muted-foreground">{s.label}</Text>
              <Text className={cn('font-display-bold', long ? 'text-base' : 'text-lg')}>
                {num(s.v, decimals)}
                <Text className="text-sm text-muted-foreground"> {unit}</Text>
              </Text>
            </View>
          ))}
        </View>
      ) : null}
    </Card>
  );
}

/** Every value of the chart, newest first: what the chart shows, readable without seeing it. */
function ValueTable({
  data,
  at,
  decimals,
  unit,
  band,
}: {
  data: number[];
  at: (i: number) => string;
  decimals: number;
  unit: string;
  band?: { lo: number; hi: number };
}) {
  const rows = data.map((v, i) => i).reverse();
  return (
    <ScrollView
      nestedScrollEnabled
      // Reachable with the keyboard, so the rows can be scrolled without a mouse.
      tabIndex={0}
      style={{ maxHeight: 264 }}
      className="rounded-lg border border-border"
      role="table"
      aria-label="Valorile din grafic">
      <View role="row" className="flex-row border-b border-border bg-muted px-3 py-1.5">
        <Text
          role="columnheader"
          className="flex-1 font-sans-semibold text-sm text-muted-foreground">
          Citit
        </Text>
        <Text role="columnheader" className="font-sans-semibold text-sm text-muted-foreground">
          Valoare
        </Text>
      </View>
      {rows.map((i) => {
        const off = !!band && (data[i] < band.lo || data[i] > band.hi);
        return (
          <View key={i} role="row" className="flex-row border-b border-border/50 px-3 py-1.5">
            <Text role="cell" className="flex-1 text-sm text-muted-foreground">
              {at(i)}
            </Text>
            <Text
              role="cell"
              className={cn('text-sm', off && 'font-sans-semibold text-destructive')}
              style={{ fontVariant: ['tabular-nums'] }}>
              {num(data[i], decimals)} {unit}
              {off ? ' · în afara benzii' : ''}
            </Text>
          </View>
        );
      })}
    </ScrollView>
  );
}

const CHECKS: { error: ValidationError; title: string; applies: (d: MeasurementDef) => boolean }[] =
  [
    { error: 'not_finite', title: 'Valoare finită', applies: () => true },
    { error: 'wrong_unit', title: 'Unitate corectă', applies: () => true },
    { error: 'out_of_range', title: 'În domeniul plauzibil', applies: () => true },
    { error: 'counter_decreased', title: 'Contorul nu scade', applies: (d) => !!d.monotonic },
    { error: 'implausible_jump', title: 'Creștere plauzibilă', applies: (d) => !!d.monotonic },
    {
      error: 'cross_check_failed',
      title: 'Consistentă cu celelalte mărimi',
      applies: (d) => CROSS_CHECKED.includes(d.id),
    },
  ];

/** The checks run in order and stop at the first failure; the ones after it didn't run. */
function Checks({ def, m }: { def: MeasurementDef; m: Measurement }) {
  const checks = CHECKS.filter((c) => c.applies(def));
  const failed = m.valid ? -1 : checks.findIndex((c) => c.error === m.error);

  return (
    <View className="gap-3">
      <SectionHeading title="Validare" />
      <Card className="gap-0 overflow-hidden p-0">
        {checks.map((c, i) => {
          const state = failed === -1 || i < failed ? 'pass' : i === failed ? 'fail' : 'skip';
          return (
            <View
              key={c.error}
              className={cn(
                'min-h-row flex-row items-center gap-4 px-5 py-3',
                i > 0 && 'border-t border-border'
              )}>
              <View
                className={cn(
                  'size-9 items-center justify-center rounded-full',
                  state === 'pass'
                    ? 'bg-ok-soft'
                    : state === 'fail'
                      ? 'bg-destructive-soft'
                      : 'bg-muted'
                )}>
                <Icon
                  as={state === 'pass' ? CheckIcon : state === 'fail' ? XIcon : MinusIcon}
                  className={cn(
                    'size-4',
                    state === 'pass'
                      ? 'text-ok'
                      : state === 'fail'
                        ? 'text-destructive'
                        : 'text-muted-foreground'
                  )}
                />
              </View>
              <Text className={cn('flex-1 text-lg', state === 'skip' && 'text-muted-foreground')}>
                {c.title}
              </Text>
              {state === 'skip' ? (
                <Text className="text-sm text-muted-foreground">neverificat</Text>
              ) : null}
            </View>
          );
        })}
      </Card>
    </View>
  );
}
