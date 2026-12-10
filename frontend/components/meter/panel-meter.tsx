import { num } from '@/lib/format';
import { bandRange, inBand, type Band } from '@/lib/ranges';
import { THEME } from '@/lib/theme';
import { useColorScheme } from 'nativewind';
import { View } from 'react-native';
import Svg, { Circle, G, Line, Path, Text as SvgText } from 'react-native-svg';

// The dial in its own units; the SVG scales it to the width it is given.
const W = 120;
const H = 76;
const PIVOT = { x: W / 2, y: 70 };
const SWEEP = 48; // degrees each side of upright, like a 96 × 96 mm panel meter
const R_SCALE = 52;
const R_BAND = 48.5;
const R_LABEL = 59; // outside the arc, where the needle never passes

/** Where on the dial a value sits, as an angle from upright (clamped to the ends of the scale). */
const angleOf = (v: number, min: number, max: number) =>
  -SWEEP + 2 * SWEEP * Math.min(1, Math.max(0, (v - min) / (max - min)));

const point = (deg: number, r: number) => {
  const a = (deg * Math.PI) / 180;
  return { x: PIVOT.x + r * Math.sin(a), y: PIVOT.y - r * Math.cos(a) };
};

const arc = (from: number, to: number, r: number) => {
  const a = point(from, r);
  const b = point(to, r);
  return `M ${a.x} ${a.y} A ${r} ${r} 0 0 1 ${b.x} ${b.y}`;
};

/** A step that gives about a dozen ticks across the scale: 1, 2 or 5 times a power of ten. */
function tickStep(span: number) {
  const raw = span / 12;
  const p = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((k) => k * p).find((s) => s >= raw)!;
}

/**
 * An analog panel meter: a scale with the acceptable band, ticks and a needle at the reading.
 * With no value the needle rests at the start of the scale, greyed, as a meter without supply.
 */
export function PanelMeter({
  band,
  value,
  compact,
}: {
  band: Band;
  value: number | null;
  /** Small dials (three across a phone) label only the nominal value, large enough to read. */
  compact?: boolean;
}) {
  const { colorScheme } = useColorScheme();
  const t = THEME[colorScheme ?? 'light'];
  const { min, max, lo, hi, nominal } = band;
  const step = tickStep(max - min);
  const ticks: number[] = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step / 1000; v += step) ticks.push(v);
  const middle = nominal ?? (min + max) / 2;
  const majors = [min, middle, max];
  const labelled = compact ? [middle] : majors;
  const needle = value === null ? -SWEEP : angleOf(value, min, max);
  const tip = point(needle, R_SCALE + 1);
  const ok = value !== null && inBand(band, value);

  return (
    <View
      role="img"
      aria-label={`Interval normal ${bandRange(band)}${
        value === null ? '' : ok ? ', valoarea e în interval' : ', valoarea e în afara intervalului'
      }`}
      style={{ width: '100%', maxWidth: 240, aspectRatio: W / H, alignSelf: 'center' }}>
      <Svg width="100%" height="100%" viewBox={`0 0 ${W} ${H}`}>
        <Path d={arc(-SWEEP, SWEEP, R_SCALE)} stroke={t.foreground} strokeWidth={0.8} fill="none" />
        <Path
          d={arc(angleOf(lo, min, max), angleOf(hi, min, max), R_BAND)}
          stroke={t.band}
          strokeWidth={5}
          fill="none"
        />
        {ticks.map((v) => {
          const major = majors.some((l) => Math.abs(l - v) < step / 1000);
          const deg = angleOf(v, min, max);
          const a = point(deg, R_SCALE);
          const b = point(deg, R_SCALE - (major ? 8 : 4));
          return (
            <Line
              key={v}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke={t.foreground}
              strokeWidth={major ? 1.2 : 0.7}
            />
          );
        })}
        {labelled.map((v) => {
          const p = point(angleOf(v, min, max), R_LABEL);
          return (
            <SvgText
              key={v}
              x={p.x}
              y={p.y + (compact ? 4 : 2)}
              fontSize={compact ? 13 : 8.5}
              fontFamily="BarlowCondensed_500Medium"
              fill={t.mutedForeground}
              textAnchor="middle">
              {num(v, band.decimals)}
            </SvgText>
          );
        })}
        <G opacity={value === null ? 0.35 : 1}>
          <Line
            x1={PIVOT.x}
            y1={PIVOT.y}
            x2={tip.x}
            y2={tip.y}
            stroke={ok || value === null ? t.foreground : t.destructive}
            strokeWidth={1.6}
            strokeLinecap="round"
          />
          <Circle cx={PIVOT.x} cy={PIVOT.y} r={3.6} fill={t.foreground} />
        </G>
      </Svg>
    </View>
  );
}
