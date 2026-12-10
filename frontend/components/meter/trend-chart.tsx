import { Text } from '@/components/ui/text';
import { num } from '@/lib/format';
import { THEME } from '@/lib/theme';
import { useColorScheme } from 'nativewind';
import * as React from 'react';
import { View, type GestureResponderEvent } from 'react-native';
import Svg, { Circle, Line, Path, Rect } from 'react-native-svg';

/** Rough width of one character of the axis labels (text-xs), to leave room for them. */
const CHAR_WIDTH = 7;
/** Room above and below the line, so the end dots are not cut off. */
const INSET = 6;

/** 1, 2, 2.5 or 5 times a power of ten: a step that gives round tick labels. */
function niceStep(raw: number) {
  const power = 10 ** Math.floor(Math.log10(raw));
  const f = raw / power;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * power;
}

/** Round tick values covering lo..hi, three to five of them. */
export function niceTicks(lo: number, hi: number) {
  const span = hi - lo || Math.abs(hi) * 0.02 || 1;
  const step = niceStep(span / 3);
  const first = Math.floor((lo - span * 0.05) / step) * step;
  const last = Math.ceil((hi + span * 0.05) / step) * step;
  const ticks: number[] = [];
  for (let v = first; v <= last + step / 2; v += step) ticks.push(Number(v.toFixed(6)));
  return ticks;
}

/**
 * As many decimals as the tick step has, so neighbouring ticks never print alike: a step of
 * 0.0025 needs four (49,9975), not the two the values themselves use.
 */
const decimalsOf = (step: number) => step.toFixed(10).replace(/0+$/, '').split('.')[1]?.length ?? 0;

/**
 * One measurement over time, as a 2px line that fills the width of its parent.
 * - `axis` adds round tick values on the left, with hairline gridlines.
 * - `band` shades the normal operating band, draws `nominal` as a reference line and marks the
 *   readings outside the band with a red dot.
 * - `times` (ms, same length as `data`) places values by when they were read, so gaps between
 *   readings show; otherwise they are evenly spaced.
 * - `when(i)` names the moment of reading i in the readout that follows the pointer or finger.
 * - `dim` holds the chart at reduced opacity while newer data loads, instead of hiding it.
 * There is no filled area: the value axis does not start at zero, so a filled area would show an
 * amount that is not there.
 */
export function TrendChart({
  data,
  times,
  height = 80,
  axis,
  band,
  decimals = 0,
  unit,
  when,
  summary,
  dim,
}: {
  data: number[];
  times?: number[];
  height?: number;
  axis?: boolean;
  band?: { lo: number; hi: number; nominal?: number };
  decimals?: number;
  unit?: string;
  when?: (i: number) => string;
  /** What the chart shows, in words, for screen readers. */
  summary?: string;
  dim?: boolean;
}) {
  const [width, setWidth] = React.useState(0);
  const [hovered, setActive] = React.useState<number | null>(null);
  // The data can get shorter under a resting pointer (another range, a refresh): a reading
  // that no longer exists is simply not shown.
  const active = hovered !== null && hovered < data.length ? hovered : null;
  const { colorScheme } = useColorScheme();
  const t = THEME[colorScheme ?? 'light'];

  const dataLo = Math.min(...data, ...(band?.nominal !== undefined ? [band.nominal] : []));
  const dataHi = Math.max(...data, ...(band?.nominal !== undefined ? [band.nominal] : []));
  const ticks = axis ? niceTicks(dataLo, dataHi) : [];
  const lo = axis ? ticks[0] : dataLo;
  const hi = axis ? ticks[ticks.length - 1] : dataHi;
  const span = hi - lo || 1;
  const tickDecimals = axis && ticks.length > 1 ? decimalsOf(ticks[1] - ticks[0]) : 0;
  const labels = ticks.map((g) => num(g, tickDecimals));
  const left = axis ? Math.max(...labels.map((l) => l.length)) * CHAR_WIDTH + 8 : 0;
  // Room on the right for the last dot.
  const plot = Math.max(0, width - left - INSET);
  const inset = axis ? 0 : INSET;
  const top = axis ? INSET + 2 : inset;
  const y = (v: number) =>
    top + (1 - (v - lo) / span) * (height - top - (axis ? INSET + 2 : inset));

  const t0 = times?.[0] ?? 0;
  const tSpan = times ? times[times.length - 1] - t0 || 1 : 1;
  const x = (i: number) =>
    left + (times ? (times[i] - t0) / tSpan : data.length > 1 ? i / (data.length - 1) : 1) * plot;
  const outside = (v: number) => !!band && (v < band.lo || v > band.hi);

  const nearest = (px: number) => {
    let best = 0;
    for (let i = 1; i < data.length; i++)
      if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i;
    return best;
  };
  const follow = (px: number | undefined) => {
    if (px === undefined || plot <= 0 || data.length < 2) return;
    setActive(nearest(px));
  };
  const fromTouch = (e: GestureResponderEvent) => follow(e.nativeEvent.locationX);

  let chart = null;
  if (plot > 0 && data.length > 1) {
    const pts = data.map((v, i) => [x(i), y(v)] as const);
    const line = pts
      .map(([px, py], i) => `${i ? 'L' : 'M'}${px.toFixed(1)},${py.toFixed(1)}`)
      .join(' ');
    const bandTop = band ? y(Math.min(band.hi, hi)) : 0;
    const bandBottom = band ? y(Math.max(band.lo, lo)) : 0;
    const last = pts[pts.length - 1];
    chart = (
      <Svg width={width} height={height}>
        {band && bandBottom > bandTop ? (
          <Rect
            x={left}
            y={bandTop}
            width={plot}
            height={bandBottom - bandTop}
            fill={t.band}
            fillOpacity={colorScheme === 'dark' ? 0.16 : 0.12}
          />
        ) : null}
        {ticks.map((g) => (
          <Line
            key={g}
            x1={left}
            x2={left + plot}
            y1={y(g)}
            y2={y(g)}
            stroke={t.border}
            strokeOpacity={0.6}
            strokeWidth={1}
          />
        ))}
        {band?.nominal !== undefined ? (
          <Line
            x1={left}
            x2={left + plot}
            y1={y(band.nominal)}
            y2={y(band.nominal)}
            stroke={t.band}
            strokeWidth={1}
          />
        ) : null}
        {active !== null ? (
          <Line
            x1={pts[active][0]}
            x2={pts[active][0]}
            y1={0}
            y2={height}
            stroke={t.mutedForeground}
            strokeWidth={1}
          />
        ) : null}
        <Path
          d={line}
          stroke={t.primary}
          strokeWidth={2}
          fill="none"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {/* Readings outside the band, red with a ring in the card color so they read on the line. */}
        {pts.map(([px, py], i) =>
          outside(data[i]) ? (
            <Circle
              key={i}
              cx={px}
              cy={py}
              r={4}
              fill={t.destructive}
              stroke={t.card}
              strokeWidth={2}
            />
          ) : null
        )}
        <Circle
          cx={last[0]}
          cy={last[1]}
          r={4}
          fill={outside(data[data.length - 1]) ? t.destructive : t.primary}
          stroke={t.card}
          strokeWidth={2}
        />
        {active !== null ? (
          <Circle
            cx={pts[active][0]}
            cy={pts[active][1]}
            r={5}
            fill={outside(data[active]) ? t.destructive : t.primary}
            stroke={t.card}
            strokeWidth={2}
          />
        ) : null}
      </Svg>
    );
  }

  // The readout sits inside the chart beside the crosshair (right of it, or left near the right
  // edge), in the half away from the reading, so it covers neither the point nor the card above.
  const READOUT_WIDTH = 132;
  const readout =
    active !== null
      ? {
          left:
            x(active) + 8 + READOUT_WIDTH <= width
              ? x(active) + 8
              : Math.max(0, x(active) - 8 - READOUT_WIDTH),
          ...(y(data[active]) > height / 2 ? { top: 0 } : { bottom: 0 }),
        }
      : null;

  return (
    <View
      role="img"
      aria-label={summary}
      style={{ height, opacity: dim ? 0.4 : 1 }}
      onLayout={(e) => setWidth(e.nativeEvent.layout.width)}>
      {chart}
      {chart
        ? ticks.map((g, i) => (
            <Text
              key={g}
              className="absolute left-0 text-xs text-muted-foreground"
              style={{ top: y(g) - 8, fontVariant: ['tabular-nums'] }}>
              {labels[i]}
            </Text>
          ))
        : null}
      {chart ? (
        // A layer over the whole plot: the pointer or finger only has to be near a reading in
        // time, never on the 2px line.
        <View
          className="absolute inset-0"
          onStartShouldSetResponder={() => true}
          onMoveShouldSetResponder={() => true}
          onResponderGrant={fromTouch}
          onResponderMove={fromTouch}
          onResponderRelease={() => setActive(null)}
          onResponderTerminate={() => setActive(null)}
          onPointerMove={(e) =>
            e.nativeEvent.pointerType === 'mouse' ? follow(e.nativeEvent.offsetX) : undefined
          }
          onPointerLeave={() => setActive(null)}
        />
      ) : null}
      {chart && active !== null && readout ? (
        <View
          pointerEvents="none"
          className="absolute rounded-md border border-border bg-card px-2 py-1"
          style={{ ...readout, width: READOUT_WIDTH }}>
          <Text className="font-sans-semibold text-sm" style={{ fontVariant: ['tabular-nums'] }}>
            {num(data[active], decimals)}
            {unit ? ` ${unit}` : ''}
          </Text>
          {when ? <Text className="text-xs text-muted-foreground">{when(active)}</Text> : null}
        </View>
      ) : null}
    </View>
  );
}

/** Shown in place of a chart while there aren't two values to draw yet. */
export function NoTrend({ height = 80, text }: { height?: number; text: string }) {
  return (
    <View
      style={{ height }}
      className="items-center justify-center rounded-lg border border-dashed border-border px-4">
      <Text className="text-center text-sm text-muted-foreground">{text}</Text>
    </View>
  );
}
